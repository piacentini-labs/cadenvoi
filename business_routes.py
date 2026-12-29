#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
================================================================================
  business_routes.py - Extension Flask pour la recherche B2B (Phase 2)
--------------------------------------------------------------------------------
  Enregistre des routes /business/... sans toucher a app.py.

  Usage : ajoute UNE ligne dans launcher.py (deja fait dans la version
  livree) OU dans app.py apres la creation de `app` :

      import business_routes  # auto-enregistre les routes

  Nouvelles routes exposees :
      GET  /business                  -> page HTML formulaire
      GET  /api/business/sectors      -> liste des secteurs supportes
      POST /api/business/search       -> lance une recherche (background thread)
      GET  /api/business/state        -> etat courant (progression, resultats)
      POST /api/business/stop         -> stoppe la recherche
      GET  /api/business/export/csv   -> exporte les derniers resultats en CSV
================================================================================
"""
from __future__ import annotations
import csv
import io
import threading
from pathlib import Path
from flask import request, jsonify, render_template, Response

# On importe app depuis app.py (le module existant deja charge)
from app import app  # noqa: E402
from backend import business_search  # notre nouveau moteur


# =============================================================================
#  Etat global de la recherche (thread arriere-plan)
# =============================================================================
_state = {
    "running":  False,
    "progress": 0,
    "total":    100,
    "message":  "En attente.",
    "results":  [],
    "params":   None,
}
_lock = threading.Lock()
_stop_event = threading.Event()


def _set(**kw):
    with _lock:
        _state.update(kw)


def _on_progress(cur, tot, msg):
    if _stop_event.is_set():
        raise RuntimeError("Arrêt demandé par l'utilisateur")
    _set(progress=cur, total=tot, message=msg)


def _run_search(sector: str, city: str, country: str, max_results: int,
                enrich: bool, postal_code: str = "", province: str = ""):
    try:
        results = business_search.search_businesses(
            sector=sector, city=city, country=country,
            max_results=max_results, enrich_emails=enrich,
            postal_code=postal_code, province=province,
            progress_callback=_on_progress,
        )
        _set(running=False, results=results,
             message=f"Terminé : {len(results)} entreprises.",
             progress=100)
    except Exception as e:
        _set(running=False,
             message=f"Erreur : {type(e).__name__} - {e}",
             progress=0)


# =============================================================================
#  Routes
# =============================================================================
@app.route("/business")
def business_page():
    return render_template("business.html")


@app.route("/api/business/sectors", methods=["GET"])
def api_business_sectors():
    return jsonify({"sectors": business_search.list_supported_sectors()})


@app.route("/api/business/search", methods=["POST"])
def api_business_search():
    global _stop_event
    if _state["running"]:
        return jsonify({"error": "Une recherche est déjà en cours."}), 409
    data = request.get_json(silent=True) or {}
    sector  = (data.get("sector") or "").strip()
    city    = (data.get("city")   or "").strip()
    country = (data.get("country") or "Belgium").strip()
    postal_code = (data.get("postal_code") or "").strip()
    province    = (data.get("province") or "").strip()
    max_results = int(data.get("max_results", 50))
    enrich = bool(data.get("enrich_emails", True))

    if not sector:
        return jsonify({"error": "Secteur / métier obligatoire."}), 400
    if not city and not province and not postal_code:
        return jsonify({"error": "Ville, province ou code postal obligatoire."}), 400

    _stop_event = threading.Event()
    _set(running=True, progress=0, total=100, message="Démarrage...",
         results=[], params={"sector": sector, "city": city,
                             "country": country, "postal_code": postal_code,
                             "province": province, "max_results": max_results})
    threading.Thread(target=_run_search,
                     args=(sector, city, country, max_results, enrich,
                           postal_code, province),
                     daemon=True, name="BusinessSearch").start()
    return jsonify({"ok": True, "started": True})


@app.route("/api/business/stop", methods=["POST"])
def api_business_stop():
    _stop_event.set()
    _set(running=False, message="Arrêt demandé.")
    return jsonify({"ok": True})


@app.route("/api/business/state", methods=["GET"])
def api_business_state():
    with _lock:
        return jsonify(dict(_state))


@app.route("/api/business/export/csv", methods=["GET"])
def api_business_export_csv():
    if not _state["results"]:
        return jsonify({"error": "Aucun résultat à exporter."}), 400
    buf = io.StringIO()
    fields = ["name", "address", "postal_code", "city", "country",
              "phone", "website", "emails", "source", "osm_id"]
    writer = csv.DictWriter(buf, fieldnames=fields, delimiter=";",
                            extrasaction="ignore")
    writer.writeheader()
    for r in _state["results"]:
        row = dict(r)
        row["emails"] = ", ".join(r.get("emails", []))
        writer.writerow(row)
    csv_data = "﻿" + buf.getvalue()  # BOM UTF-8 pour Excel
    return Response(csv_data, mimetype="text/csv; charset=utf-8",
                    headers={"Content-Disposition":
                             'attachment; filename="leads_b2b.csv"'})
