"""
Pli Volant — Application principale Flask.
Lance le serveur local et ouvre le navigateur automatiquement.
"""
import atexit
import csv
import io
import os
import re
import shutil
import sys
import threading
import webbrowser
from datetime import datetime
from pathlib import Path
from functools import wraps
from urllib.parse import quote, urlsplit

from flask import (
    Flask, render_template, request, jsonify,
    Response, session, redirect, url_for, send_from_directory
)

# ─────────────────────────────────────────
# Évite le double-import quand app.py est lancé en __main__
# (business_routes.py fait "from app import app")
# ─────────────────────────────────────────
sys.modules.setdefault("app", sys.modules[__name__])

# ─────────────────────────────────────────
# Chemin de base (compatible PyInstaller / Nuitka)
# ─────────────────────────────────────────
if getattr(sys, 'frozen', False):
    # Mode exe : PyInstaller extrait les --add-data dans _MEIPASS
    _BASE = Path(sys._MEIPASS)
else:
    _BASE = Path(__file__).resolve().parent

# ─────────────────────────────────────────
# App Flask
# ─────────────────────────────────────────
app = Flask(
    __name__,
    template_folder=str(_BASE / "frontend" / "templates"),
    static_folder=str(_BASE / "frontend" / "static"),
)

# Clé secrète Flask persistante — dans le dossier de l'exe (pas _MEIPASS)
from backend import DATA_DIR, VERSION, acquire_lock
_sk_file = DATA_DIR / "flask.key"
_sk_file.parent.mkdir(parents=True, exist_ok=True)
if _sk_file.exists():
    app.secret_key = _sk_file.read_bytes()
else:
    _sk = os.urandom(24)
    _sk_file.write_bytes(_sk)
    app.secret_key = _sk

# Pièces jointes volumineuses autorisées (vidéos, archives…) : 1 Go par requête
app.config["MAX_CONTENT_LENGTH"] = 1024 * 1024 * 1024

# ─────────────────────────────────────────
# Imports backend
# ─────────────────────────────────────────
from backend import (
    sender_store, csv_parser, campaign_runner,
    log_manager, blacklist, config_store, draft_store,
    tracker, templates_store, deliverability,
    email_verifier, campaign_store, clock, composer, csv_cleaner, relay, report, returns, signature_store
)
from backend import scheduler as sched
from backend.smtp_manager import test_connection
from backend import template_engine

# ─────────────────────────────────────────
# Phase 2 : Routes B2B (business_routes.py)
# ─────────────────────────────────────────
try:
    import business_routes  # noqa: F401  — auto-enregistre les routes /business/*
except Exception:
    pass  # Si le module n'est pas dispo, on continue sans

# Initialisation base de données et scheduler
log_manager.init_db()
tracker.init_db()

# Dossier de stockage des pièces jointes uploadées
ATTACH_DIR = DATA_DIR / "attachments"
ATTACH_DIR.mkdir(parents=True, exist_ok=True)

# Session CSV en mémoire
_csv_session = {"columns": [], "rows": [], "email_col": "", "filename": "", "path": ""}
LISTS_DIR = DATA_DIR / "listes"


def _after_campaign(campaign_id):
    """En fin de campagne : retire du CSV les adresses invalides, et de la liste chargée."""
    if returns.clean_csv(campaign_id)["removed"] and _csv_session["path"]:
        path = Path(_csv_session["path"])
        if path.is_file():
            _csv_session["rows"] = csv_parser.parse_csv(path.read_bytes())["rows"]


campaign_runner.on_finished.append(_after_campaign)
ALREADY_OPEN = not acquire_lock()
if not ALREADY_OPEN:
    sched.start_scheduler()


# ─────────────────────────────────────────
# Accès réservé à cet ordinateur
# ─────────────────────────────────────────
_LOCAL_HOSTS = {"127.0.0.1", "localhost"}


@app.before_request
def only_this_computer():
    """Refuse les requêtes provoquées par un autre site ouvert dans un navigateur."""
    if (urlsplit(f"//{request.host}").hostname or "") not in _LOCAL_HOSTS:
        return "Accès refusé", 403
    origin = request.headers.get("Origin")
    if origin and origin.lower() != f"http://{request.host}".lower():
        return "Accès refusé", 403
    if request.path.startswith("/api/") and request.headers.get("Sec-Fetch-Site") in ("cross-site", "same-site"):
        return "Accès refusé", 403


# ─────────────────────────────────────────
# Authentification
# ─────────────────────────────────────────

def login_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        cfg = config_store.load()
        if cfg.get("auth_enabled") and not session.get("authenticated"):
            if request.path.startswith("/api/"):
                return jsonify({"ok": False, "message": "Non authentifié.", "auth_required": True}), 401
            return redirect(url_for("login_page"))
        return f(*args, **kwargs)
    return decorated


@app.before_request
def protect_business():
    """Les pages de recherche B2B suivent le même mot de passe que le reste."""
    if request.path.startswith(("/business", "/api/business")) and \
            config_store.load().get("auth_enabled") and not session.get("authenticated"):
        if request.path.startswith("/api/"):
            return jsonify({"ok": False, "message": "Non authentifié.", "auth_required": True}), 401
        return redirect(url_for("login_page"))


@app.route("/login")
def login_page():
    cfg = config_store.load()
    if not cfg.get("auth_enabled"):
        return redirect(url_for("index"))
    if session.get("authenticated"):
        return redirect(url_for("index"))
    return render_template("login.html", app_name=cfg.get("app_name", "Pli Volant"))


@app.route("/api/auth/login", methods=["POST"])
def api_login():
    data = request.get_json(force=True)
    password = data.get("password", "")
    if config_store.check_password(password):
        session["authenticated"] = True
        return jsonify({"ok": True})
    return jsonify({"ok": False, "message": "Mot de passe incorrect."}), 401


@app.route("/api/auth/logout", methods=["POST"])
def api_logout():
    session.pop("authenticated", None)
    return jsonify({"ok": True})


@app.route("/api/auth/status", methods=["GET"])
def api_auth_status():
    cfg = config_store.load()
    return jsonify({
        "auth_enabled": cfg.get("auth_enabled", False),
        "authenticated": bool(session.get("authenticated")),
    })


# ─────────────────────────────────────────
# FRONTEND
# ─────────────────────────────────────────

@app.route("/")
@login_required
def index():
    resp = app.make_response(render_template("index.html", version=VERSION))
    resp.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
    resp.headers["Pragma"] = "no-cache"
    resp.headers["Expires"] = "0"
    return resp


@app.after_request
def add_no_cache_headers(response):
    # Empêche le cache sur toutes les pages HTML et réponses API
    if response.content_type and (
        "text/html" in response.content_type or
        "application/json" in response.content_type
    ):
        response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
        response.headers["Pragma"] = "no-cache"
        response.headers["Expires"] = "0"
    return response


@app.route("/manifest.json")
def manifest():
    return send_from_directory("frontend/static", "manifest.json")


@app.route("/sw.js")
def service_worker():
    return send_from_directory("frontend/static", "sw.js")


# ─────────────────────────────────────────
# API — PARAMÈTRES / CONFIG
# ─────────────────────────────────────────

@app.route("/api/settings", methods=["GET"])
@login_required
def api_get_settings():
    cfg = config_store.load()
    # Ne jamais exposer les hashes de mot de passe
    safe = {k: v for k, v in cfg.items() if k not in ("password_hash", "password_salt", "relay_secret")}
    safe["relay_enabled"] = relay.enabled()
    return jsonify(safe)


@app.route("/api/settings", methods=["PUT"])
@login_required
def api_update_settings():
    data = request.get_json(force=True)
    cfg = config_store.load()

    # Champs modifiables
    for key in ("app_name", "default_delay", "rate_limit_per_hour", "verify_before_send", "unsubscribe_enabled"):
        if key in data:
            cfg[key] = data[key]
    if "daily_limit" in data:
        cfg["daily_limit"] = max(1, int(data["daily_limit"] or 100))
    if "relay_url" in data:
        url = str(data["relay_url"] or "").strip()
        if url and not relay.valid_url(url):
            return jsonify({"ok": False, "message": "L'adresse du relais doit commencer par https://"}), 400
        cfg["relay_url"] = url

    # Gestion du mot de passe
    if "new_password" in data and data["new_password"]:
        config_store.set_password(data["new_password"])
        return jsonify({"ok": True, "message": "Paramètres et mot de passe enregistrés."})

    if "disable_auth" in data and data["disable_auth"]:
        config_store.disable_auth()
        cfg["auth_enabled"] = False

    config_store.save(cfg)
    return jsonify({"ok": True, "message": "Paramètres enregistrés."})


# ─────────────────────────────────────────
# API — EXPÉDITEURS
# ─────────────────────────────────────────

@app.route("/api/senders", methods=["GET"])
@login_required
def api_list_senders():
    return jsonify(sender_store.list_senders_public())


@app.route("/api/senders", methods=["POST"])
@login_required
def api_add_sender():
    data = request.get_json(force=True)
    sender = sender_store.add_sender(data)
    return jsonify({"ok": True, "sender": sender}), 201


@app.route("/api/senders/<sender_id>", methods=["GET"])
@login_required
def api_get_sender(sender_id):
    sender = sender_store.get_sender(sender_id)
    if not sender:
        return jsonify({"ok": False, "message": "Expéditeur introuvable."}), 404
    return jsonify(sender_store.to_public(sender))


@app.route("/api/senders/<sender_id>", methods=["PUT"])
@login_required
def api_update_sender(sender_id):
    data = request.get_json(force=True)
    sender = sender_store.update_sender(sender_id, data)
    if not sender:
        return jsonify({"ok": False, "message": "Expéditeur introuvable."}), 404
    return jsonify({"ok": True, "sender": sender})


@app.route("/api/senders/<sender_id>", methods=["DELETE"])
@login_required
def api_delete_sender(sender_id):
    ok = sender_store.delete_sender(sender_id)
    if not ok:
        return jsonify({"ok": False, "message": "Expéditeur introuvable."}), 404
    return jsonify({"ok": True})


@app.route("/api/senders/<sender_id>/test", methods=["POST"])
@login_required
def api_test_sender(sender_id):
    data = request.get_json(force=True) or {}
    sender = sender_store.get_sender_with_password(sender_id)
    if not sender:
        return jsonify({"ok": False, "message": "Expéditeur introuvable."}), 404
    if data.get("password"):
        sender["password"] = data["password"]
    result = test_connection(sender)
    return jsonify(result)


# ─────────────────────────────────────────
# API — CSV
# ─────────────────────────────────────────

@app.route("/api/csv/upload", methods=["POST"])
@login_required
def api_csv_upload():
    if "file" not in request.files:
        return jsonify({"ok": False, "message": "Aucun fichier fourni."}), 400
    f = request.files["file"]
    if not f.filename.lower().endswith(".csv"):
        return jsonify({"ok": False, "message": "Le fichier doit être au format CSV."}), 400

    # Le navigateur ne donne pas l'emplacement du fichier : on travaille sur une copie conservée
    raw = f.read()
    LISTS_DIR.mkdir(parents=True, exist_ok=True)
    name = Path(_safe_attachment_name(f.filename))
    copy = LISTS_DIR / f"{name.stem}-{datetime.now().strftime('%Y%m%d-%H%M%S-%f')}{name.suffix}"
    result = load_csv(raw, f.filename, str(copy))
    if result["ok"]:
        copy.write_bytes(raw)
    return jsonify({**result, "original": False}), (200 if result["ok"] else 400)


def load_csv_file(path: str) -> dict:
    """Ouvre un CSV choisi dans la fenêtre native : le nettoyage agira sur ce fichier même."""
    p = Path(path)
    try:
        return {**load_csv(p.read_bytes(), p.name, str(p)), "original": True}
    except OSError as e:
        return {"ok": False, "message": f"Fichier illisible : {e}"}


def load_csv(raw: bytes, filename: str, path: str) -> dict:
    parsed = csv_parser.parse_csv(raw)
    if parsed["errors"]:
        return {"ok": False, "message": parsed["errors"][0]}
    if not parsed["columns"]:
        return {"ok": False, "message": "Le fichier CSV ne contient aucune colonne."}
    email_col = csv_parser.get_email_column(parsed["columns"]) or ""
    _csv_session.update(columns=parsed["columns"], rows=parsed["rows"], email_col=email_col,
                        filename=filename, path=path)
    return {
        "ok": True,
        "columns": parsed["columns"],
        "count": parsed["count"],
        "email_col": email_col,
        "filename": filename,
        "encoding": parsed["encoding"],
        "separator": parsed["separator"],
        "preview": parsed["rows"][:3] if parsed["rows"] else [],
    }


@app.route("/api/csv/info", methods=["GET"])
@login_required
def api_csv_info():
    return jsonify({
        "loaded": bool(_csv_session["columns"]),
        "columns": _csv_session["columns"],
        "count": len(_csv_session["rows"]),
        "email_col": _csv_session["email_col"],
        "filename": _csv_session["filename"],
    })


@app.route("/api/csv/download", methods=["GET"])
@login_required
def api_csv_download():
    """Télécharge la liste chargée, à jour des adresses retirées."""
    p = Path(_csv_session["path"] or "-")
    if not p.is_file():
        return jsonify({"ok": False, "message": "Aucune liste chargée."}), 404
    return Response(p.read_bytes(), mimetype="text/csv",
                    headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(_csv_session['filename'])}"})


# ─────────────────────────────────────────
# API — PIÈCES JOINTES
# ─────────────────────────────────────────

_BAD_FILENAME_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


def _safe_attachment_name(raw: str) -> str:
    """Nettoie un nom de fichier (conserve les accents) et empêche toute sortie du dossier."""
    name = os.path.basename((raw or "").replace("\\", "/")).strip().strip(".")
    name = _BAD_FILENAME_CHARS.sub("_", name)
    return name or "fichier"


def _resolve_attachments(items):
    """
    Convertit une liste de noms (ou anciens chemins) en chemins absolus
    strictement situés dans ATTACH_DIR. Retourne (chemins, noms_introuvables).
    """
    paths, missing = [], []
    for item in items or []:
        name = os.path.basename(str(item).replace("\\", "/"))
        target = ATTACH_DIR / name
        if name and target.is_file():
            p = str(target)
            if p not in paths:
                paths.append(p)
        else:
            missing.append(name or str(item))
    return paths, missing


@app.route("/api/attachments", methods=["GET"])
@login_required
def api_list_attachments():
    files = [
        {"name": p.name, "size": p.stat().st_size}
        for p in sorted(ATTACH_DIR.iterdir(), key=lambda x: x.stat().st_mtime, reverse=True)
        if p.is_file()
    ]
    return jsonify(files)


@app.route("/api/attachments/upload", methods=["POST"])
@login_required
def api_upload_attachment():
    if "file" not in request.files:
        return jsonify({"ok": False, "message": "Aucun fichier fourni."}), 400
    f = request.files["file"]
    if not f.filename:
        return jsonify({"ok": False, "message": "Nom de fichier invalide."}), 400

    dest = ATTACH_DIR / _safe_attachment_name(f.filename)
    # Éviter les écrasements silencieux
    if dest.exists():
        stem = dest.stem
        suffix = dest.suffix
        i = 1
        while dest.exists():
            dest = ATTACH_DIR / f"{stem}_{i}{suffix}"
            i += 1

    f.save(str(dest))
    return jsonify({"ok": True, "name": dest.name, "size": dest.stat().st_size}), 201


@app.route("/api/attachments/<path:filename>", methods=["DELETE"])
@login_required
def api_delete_attachment(filename):
    target = ATTACH_DIR / os.path.basename(filename)
    if not target.exists() or not target.is_file():
        return jsonify({"ok": False, "message": "Fichier introuvable."}), 404
    target.unlink()
    return jsonify({"ok": True})

# ─────────────────────────────────────────
# API — PRÉVISUALISATION
# ─────────────────────────────────────────

@app.route("/api/check-variables", methods=["POST"])
@login_required
def api_check_variables():
    """Vérifie que toutes les variables du template sont reconnues avant envoi."""
    data = request.get_json(force=True)
    subject = data.get("subject", "")
    body_text = data.get("body_text", "")
    body_html = data.get("body_html", "")

    # Combiner tous les templates pour vérification
    combined = f"{subject}\n{body_text}\n{body_html}"
    columns = _csv_session.get("columns", [])
    result = template_engine.check_variables(combined, columns)
    return jsonify(result)


@app.route("/api/preview", methods=["POST"])
@login_required
def api_preview():
    data = request.get_json(force=True)
    sample = _csv_session["rows"][0] if _csv_session["rows"] else {}
    sender = sender_store.get_sender(data.get("sender_id", "")) or {}
    m = composer.compose(dict(_payload(data), tracking=False), sample,
                         sender.get("email", "expediteur@exemple.fr"), "apercu")
    return jsonify({"ok": True, "subject": m["subject"], "body_text": m["text"],
                    "body_html": m["html"], "sample_row": sample})


def _payload(data: dict, attachments: list = None) -> dict:
    """Contenu d'une campagne à partir du formulaire."""
    return {
        "subject": data.get("subject", ""), "body_text": data.get("body_text", ""),
        "body_html": data.get("body_html", ""), "attachments": attachments or [],
        "signature_id": data.get("signature_id", ""),
        "signature": signature_store.snapshot(data.get("signature_id") or ""),
        "unsubscribe": bool(config_store.get("unsubscribe_enabled")),
        "delay": float(data.get("delay") or 0),
        "rate_limit": int(data.get("rate_limit") or 0),
        "tracking": bool(data.get("tracking_enabled")),
    }


# ─────────────────────────────────────────
# API — CAMPAGNE
# ─────────────────────────────────────────

def _launch(data: dict, run_at: float = None):
    """Contrôles communs à l'envoi immédiat et à la planification."""
    def refuse(message, **extra):
        return jsonify({"ok": False, "message": message, **extra}), 400

    resume_id = data.get("resume_campaign_id")
    old = campaign_store.get(resume_id) if resume_id else None
    if old and old["payload"]:
        result = campaign_runner.resume(resume_id)
        return jsonify(result), 200 if result["ok"] else 400

    if not _csv_session["rows"]:
        return refuse("Aucun fichier CSV chargé.")
    email_col = data.get("email_col") or _csv_session["email_col"]
    paths, missing = _resolve_attachments(data.get("attachments", []))
    if missing:
        return refuse("Pièce(s) jointe(s) introuvable(s) : " + ", ".join(missing))
    if not data.get("sender_id"):
        return refuse("Veuillez sélectionner un expéditeur.")
    if email_col not in _csv_session["columns"]:
        return refuse("Veuillez indiquer la colonne email.")
    if not data.get("subject", "").strip():
        return refuse("L'objet du message est vide.")
    if not (data.get("body_text", "").strip() or data.get("body_html", "").strip()):
        return refuse("Le message est vide.")
    if not data.get("skip_verify") and config_store.get("verify_before_send") and not email_verifier.is_list_verified():
        return refuse("La liste d'emails n'a pas été vérifiée. Lancez la vérification avant l'envoi, "
                      "ou désactivez l'option dans les paramètres.", need_verify=True)

    if data.get("rate_limit") is None:
        data["rate_limit"] = config_store.get("rate_limit_per_hour") or 0
    if data.get("delay") in (None, ""):
        data["delay"] = config_store.get("default_delay")
    result = campaign_runner.start_campaign(
        sender_id=data["sender_id"], rows=_csv_session["rows"], email_col=email_col,
        payload=_payload(data, paths), campaign_name=data.get("campaign_name", "").strip(),
        sender_ids=data.get("sender_ids"), resume_campaign_id=resume_id, run_at=run_at,
        csv_path=_csv_session["path"], csv_name=_csv_session["filename"])
    return jsonify(result), (201 if run_at else 200) if result["ok"] else 400


@app.route("/api/campaign/start", methods=["POST"])
@login_required
def api_campaign_start():
    return _launch(request.get_json(force=True))


@app.route("/api/campaign/stop", methods=["POST"])
@login_required
def api_campaign_stop():
    campaign_runner.stop_campaign()
    return jsonify({"ok": True, "message": "Arrêt demandé."})


@app.route("/api/campaign/status", methods=["GET"])
@login_required
def api_campaign_status():
    return jsonify(campaign_runner.get_state())


@app.route("/api/campaign/test", methods=["POST"])
@login_required
def api_campaign_test():
    data = request.get_json(force=True)
    paths, missing = _resolve_attachments(data.get("attachments", []))
    if missing:
        return jsonify({"ok": False, "message": "Pièce(s) jointe(s) introuvable(s) : " + ", ".join(missing)}), 400
    if not data.get("sender_id"):
        return jsonify({"ok": False, "message": "Veuillez sélectionner un expéditeur."}), 400
    if not data.get("test_address"):
        return jsonify({"ok": False, "message": "Veuillez saisir une adresse de test."}), 400
    sample = _csv_session["rows"][0] if _csv_session["rows"] else {}
    return jsonify(campaign_runner.send_test_email(data["sender_id"], data["test_address"], _payload(data, paths), sample))


# ─────────────────────────────────────────
# API — PLANIFICATEUR
# ─────────────────────────────────────────

def _run_at(data: dict) -> float:
    """Date demandée, en secondes UTC. Lève ValueError si elle est absente ou passée."""
    if not data.get("run_at"):
        raise ValueError("Date/heure d'envoi requise.")
    try:
        at = clock.parse(data["run_at"])
    except ValueError:
        raise ValueError("Date/heure d'envoi illisible.")
    if at < clock.now() - 60:
        raise ValueError("Cette date est déjà passée.")
    return at


@app.route("/api/scheduled", methods=["GET"])
@login_required
def api_list_scheduled():
    return jsonify([{"id": c["id"], "name": c["name"], "run_at": clock.iso(c["run_at"]), "status": "pending",
                     "total": c["total"]} for c in sorted(campaign_store.by_status("scheduled"), key=lambda c: c["run_at"])])


@app.route("/api/scheduled", methods=["POST"])
@login_required
def api_schedule_campaign():
    data = request.get_json(force=True)
    try:
        return _launch(data, _run_at(data))
    except ValueError as e:
        return jsonify({"ok": False, "message": str(e)}), 400


@app.route("/api/scheduled/<schedule_id>", methods=["PUT"])
@login_required
def api_move_scheduled(schedule_id):
    c = campaign_store.get(schedule_id)
    if not c or c["status"] != "scheduled":
        return jsonify({"ok": False, "message": "Cette campagne n'est plus en attente."}), 404
    try:
        at = _run_at(request.get_json(force=True))
    except ValueError as e:
        return jsonify({"ok": False, "message": str(e)}), 400
    campaign_store.set_status(schedule_id, "scheduled", run_at=at, queued_at=at)
    return jsonify({"ok": True, "message": "Nouvelle date enregistrée."})


@app.route("/api/scheduled/<schedule_id>", methods=["DELETE"])
@login_required
def api_cancel_scheduled(schedule_id):
    c = campaign_store.get(schedule_id)
    if not c or c["status"] != "scheduled":
        return jsonify({"ok": False, "message": "Cette campagne n'est plus en attente."}), 404
    campaign_store.set_status(schedule_id, "cancelled")
    return jsonify({"ok": True})


# ─────────────────────────────────────────
# API — SIGNATURES
# ─────────────────────────────────────────

@app.route("/api/signatures", methods=["GET"])
@login_required
def api_signatures():
    return jsonify({"signatures": signature_store.load(), "templates": signature_store.TEMPLATES})


@app.route("/api/signatures/preview", methods=["POST"])
@login_required
def api_signature_preview():
    try:
        return jsonify({"ok": True, **signature_store.render(signature_store.clean(request.get_json(force=True)))})
    except ValueError as e:
        return jsonify({"ok": False, "message": str(e)}), 400


@app.route("/api/signatures", methods=["POST"])
@app.route("/api/signatures/<sig_id>", methods=["PUT"])
@login_required
def api_save_signature(sig_id=None):
    try:
        return jsonify({"ok": True, "signature": signature_store.save(request.get_json(force=True), sig_id)})
    except ValueError as e:
        return jsonify({"ok": False, "message": str(e)}), 400
    except KeyError:
        return jsonify({"ok": False, "message": "Signature introuvable."}), 404


@app.route("/api/signatures/<sig_id>", methods=["DELETE"])
@login_required
def api_delete_signature(sig_id):
    return jsonify({"ok": signature_store.delete(sig_id)})


# ─────────────────────────────────────────
# API — RELAIS DE SUIVI
# ─────────────────────────────────────────

@app.route("/api/relay/zip", methods=["GET"])
@login_required
def api_relay_zip():
    return Response(relay.build_zip(), mimetype="application/zip",
                    headers={"Content-Disposition": "attachment; filename=relais-suivi.zip"})


@app.route("/api/relay/test", methods=["POST"])
@login_required
def api_relay_test():
    r = relay.fetch()
    for m in r["unsubscribed"]:
        returns.unsubscribe(m)
    return jsonify({"ok": r["ok"], "message": r["message"]})


# ─────────────────────────────────────────
# API — BROUILLONS
# ─────────────────────────────────────────

@app.route("/api/drafts", methods=["GET"])
@login_required
def api_list_drafts():
    return jsonify(draft_store.list_drafts())


@app.route("/api/drafts", methods=["POST"])
@login_required
def api_save_draft():
    data = request.get_json(force=True)
    draft_id = data.get("id")
    saved = draft_store.save_draft(data, draft_id=draft_id)
    return jsonify({"ok": True, "draft": saved}), 201


@app.route("/api/drafts/<draft_id>", methods=["GET"])
@login_required
def api_get_draft(draft_id):
    draft = draft_store.get_draft(draft_id)
    if not draft:
        return jsonify({"ok": False, "message": "Brouillon introuvable."}), 404
    return jsonify(draft)


@app.route("/api/drafts/<draft_id>", methods=["DELETE"])
@login_required
def api_delete_draft(draft_id):
    ok = draft_store.delete_draft(draft_id)
    if not ok:
        return jsonify({"ok": False, "message": "Brouillon introuvable."}), 404
    return jsonify({"ok": True})


# ─────────────────────────────────────────
# API — LISTE NOIRE
# ─────────────────────────────────────────

@app.route("/api/blacklist", methods=["GET"])
@login_required
def api_list_blacklist():
    return jsonify({"emails": blacklist.list_all(), "count": blacklist.count()})


@app.route("/api/blacklist", methods=["POST"])
@login_required
def api_add_blacklist():
    data = request.get_json(force=True)
    email = data.get("email", "").strip()
    if not email:
        return jsonify({"ok": False, "message": "Adresse email requise."}), 400
    blacklist.add(email)
    return jsonify({"ok": True, "count": blacklist.count()})


@app.route("/api/blacklist/bulk", methods=["POST"])
@login_required
def api_blacklist_bulk():
    data = request.get_json(force=True)
    emails = data.get("emails", [])
    if not isinstance(emails, list):
        return jsonify({"ok": False, "message": "Format invalide : liste attendue."}), 400
    added = blacklist.add_bulk(emails)
    return jsonify({"ok": True, "added": added, "total": blacklist.count()})


@app.route("/api/blacklist/import", methods=["POST"])
@login_required
def api_blacklist_import():
    """Import depuis un fichier CSV ou TXT (une adresse par ligne ou colonne email)."""
    if "file" not in request.files:
        return jsonify({"ok": False, "message": "Aucun fichier fourni."}), 400
    f = request.files["file"]
    raw = f.read()
    try:
        text = raw.decode("utf-8-sig")
    except Exception:
        text = raw.decode("latin-1", errors="replace")

    emails = []
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        # Si ligne CSV, prendre la première colonne ou chercher @
        parts = line.split(",") + line.split(";")
        for p in parts:
            p = p.strip().strip('"').strip("'")
            if "@" in p:
                emails.append(p)
                break

    added = blacklist.add_bulk(emails)
    return jsonify({"ok": True, "added": added, "total": blacklist.count()})


@app.route("/api/blacklist/<email>", methods=["DELETE"])
@login_required
def api_remove_blacklist(email):
    ok = blacklist.remove(email)
    if not ok:
        return jsonify({"ok": False, "message": "Adresse non trouvée dans la liste."}), 404
    return jsonify({"ok": True, "count": blacklist.count()})


# ─────────────────────────────────────────
# API — HISTORIQUE & LOGS
# ─────────────────────────────────────────

@app.route("/api/campaigns", methods=["GET"])
@login_required
def api_get_campaigns():
    return jsonify(log_manager.get_campaigns())


@app.route("/api/campaigns/<campaign_id>", methods=["DELETE"])
@login_required
def api_delete_campaign(campaign_id):
    c = campaign_store.get(campaign_id)
    if c and c["status"] in ("running", "queued"):
        return jsonify({"ok": False, "message": "Arrêtez la campagne avant de la supprimer."}), 409
    ok = log_manager.delete_campaign(campaign_id)
    campaign_store.delete_files(campaign_id)
    if not ok:
        return jsonify({"ok": False, "message": "Campagne introuvable."}), 404
    return jsonify({"ok": True})


@app.route("/api/campaigns/<campaign_id>/stop", methods=["POST"])
@login_required
def api_stop_one(campaign_id):
    return jsonify({"ok": campaign_runner.stop_campaign(campaign_id)})


@app.route("/api/campaigns/<campaign_id>/resume", methods=["POST"])
@login_required
def api_resume_one(campaign_id):
    return jsonify(campaign_runner.resume(campaign_id))


@app.route("/api/campaigns/<campaign_id>/duplicate", methods=["POST"])
@login_required
def api_duplicate_campaign(campaign_id):
    """Recharge message, réglages, liste et pièces jointes dans le formulaire."""
    c = campaign_store.get(campaign_id)
    if not c or not c["payload"]:
        return jsonify({"ok": False, "message": "Le contenu de cette ancienne campagne n'avait pas été conservé."}), 404
    p = c["payload"]
    names = []
    for src in map(Path, campaign_store.attachment_paths(c)):
        dest = ATTACH_DIR / src.name
        if src.is_file() and (not dest.exists() or dest.read_bytes() != src.read_bytes()):
            i = 1
            while dest.exists():
                dest = ATTACH_DIR / f"{src.stem}_{i}{src.suffix}"
                i += 1
            shutil.copy2(src, dest)
        if dest.exists():
            names.append(dest.name)
    rows = campaign_store.rows_of(campaign_id)
    _csv_session.update(columns=p["columns"], rows=rows, email_col=p["email_col"],
                        filename=c["csv_name"] or "liste.csv", path=c["csv_path"] or "")
    return jsonify({"ok": True, "name": f"{c['name']} (copie)", "attachments": names,
                    "sender_ids": p["sender_ids"], "tracking_enabled": bool(p.get("tracking")),
                    **{k: p.get(k) for k in ("subject", "body_text", "body_html", "delay", "rate_limit", "signature_id")},
                    "csv": {"loaded": True, "columns": p["columns"], "count": len(rows), "email_col": p["email_col"],
                            "filename": _csv_session["filename"]}})


@app.route("/api/campaigns/<campaign_id>/report", methods=["GET"])
@login_required
def api_campaign_report(campaign_id):
    r = report.build(campaign_id)
    return jsonify({"ok": True, **r}) if r else (jsonify({"ok": False, "message": "Campagne introuvable."}), 404)


@app.route("/api/campaigns/<campaign_id>/report.csv", methods=["GET"])
@login_required
def api_campaign_report_csv(campaign_id):
    r = report.build(campaign_id)
    if not r:
        return jsonify({"ok": False, "message": "Campagne introuvable."}), 404
    buf = io.StringIO()
    # Une cellule commençant par = + - @ serait exécutée par Excel
    safe = lambda v: "'" + v if isinstance(v, str) and v[:1] in "=+-@" else v
    csv.writer(buf, delimiter=";").writerows([[safe(x) for x in row] for row in report.to_rows(r)])
    return Response("\ufeff" + buf.getvalue(), mimetype="text/csv; charset=utf-8",
                    headers={"Content-Disposition": "attachment; filename=bilan-campagne.csv"})


@app.route("/api/sync", methods=["POST"])
@login_required
def api_sync():
    """Relève immédiate : clics, ouvertures, désinscriptions, erreurs, puis nettoyage des CSV."""
    return jsonify({"ok": True, "messages": sched.sync(force=True)})


@app.route("/api/logs", methods=["GET"])
@login_required
def api_get_logs():
    campaign_id = request.args.get("campaign_id")
    status = request.args.get("status")
    limit = int(request.args.get("limit", 500))
    return jsonify(log_manager.get_logs(campaign_id=campaign_id, status=status, limit=limit))


@app.route("/api/logs/export", methods=["GET"])
@login_required
def api_export_logs():
    campaign_id = request.args.get("campaign_id")
    csv_content = log_manager.export_logs_csv(campaign_id=campaign_id)
    filename = f"rapport_{campaign_id or 'complet'}.csv"
    return Response(
        csv_content,
        mimetype="text/csv",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )


@app.route("/api/stats", methods=["GET"])
@login_required
def api_stats():
    return jsonify(log_manager.get_global_stats())


# ─────────────────────────────────────────
# API — TRACKING OUVERTURES & CLICS
# ─────────────────────────────────────────

@app.route("/api/track/open/<msg_id>", methods=["GET"])
def api_track_open(msg_id):
    """Pixel de tracking d'ouverture — pas d'authentification requise."""
    ip = request.headers.get("X-Forwarded-For", request.remote_addr or "")
    ua = request.user_agent.string or ""
    tracker.record_open(msg_id, ip=ip, user_agent=ua)
    # Retourner un GIF 1×1 transparent
    return Response(
        tracker.TRANSPARENT_PIXEL,
        mimetype="image/gif",
        headers={
            "Cache-Control": "no-store, no-cache, must-revalidate, max-age=0",
            "Pragma": "no-cache",
        }
    )


@app.route("/api/track/click/<msg_id>", methods=["GET"])
def api_track_click(msg_id):
    """Redirection avec tracking de clic — pas d'authentification requise."""
    url = request.args.get("url", "")
    ip = request.headers.get("X-Forwarded-For", request.remote_addr or "")
    ua = request.user_agent.string or ""
    if url and not re.match(r"^https?://", url, re.IGNORECASE):
        return "URL invalide", 400   # évite la redirection ouverte vers javascript:/data:
    if url:
        tracker.record_click(msg_id, url=url, ip=ip, user_agent=ua)
        return redirect(url)
    return "URL manquante", 400


@app.route("/api/tracking/<campaign_id>", methods=["GET"])
@login_required
def api_campaign_tracking(campaign_id):
    """Stats de tracking pour une campagne."""
    return jsonify(tracker.get_campaign_tracking(campaign_id))


@app.route("/api/tracking/global", methods=["GET"])
@login_required
def api_global_tracking():
    """Stats de tracking globales."""
    return jsonify(tracker.get_global_tracking_stats())


# ─────────────────────────────────────────
# API — MODÈLES D'EMAILS SECTORIELS
# ─────────────────────────────────────────

@app.route("/api/templates", methods=["GET"])
@login_required
def api_list_templates():
    return jsonify({
        "templates": templates_store.get_all(),
        "categories": templates_store.get_categories(),
    })


@app.route("/api/templates/<template_id>", methods=["GET"])
@login_required
def api_get_template(template_id):
    tpl = templates_store.get_by_id(template_id)
    if not tpl:
        return jsonify({"ok": False, "message": "Modèle introuvable."}), 404
    return jsonify(tpl)


# ─────────────────────────────────────────
# API — SCORE DE DÉLIVRABILITÉ
# ─────────────────────────────────────────

@app.route("/api/deliverability", methods=["POST"])
@login_required
def api_deliverability():
    data = request.get_json(force=True)
    result = deliverability.analyze(
        subject=data.get("subject", ""),
        body_text=data.get("body_text", ""),
        body_html=data.get("body_html", ""),
        sender_email=data.get("sender_email", ""),
    )
    return jsonify(result)


# ─────────────────────────────────────────
# Arrêt propre
# ─────────────────────────────────────────

def _on_shutdown():
    sched.stop_scheduler()

atexit.register(_on_shutdown)


# ─────────────────────────────────────────
# MODULE EXTRACTION
# ─────────────────────────────────────────
from backend import extractor as _extractor
from backend import extraction_store as _extraction_store

_extraction_store.init_db()


@app.route("/api/extraction/deps", methods=["GET"])
@login_required
def api_extraction_deps():
    missing = _extractor.get_missing_deps()
    return jsonify({"ok": True, "missing": missing, "all_ok": len(missing) == 0})


@app.route("/api/extraction/install", methods=["POST"])
@login_required
def api_extraction_install():
    """Installe les dépendances manquantes via pip."""
    import subprocess, sys
    missing = _extractor.get_missing_deps()
    if not missing:
        return jsonify({"ok": True, "message": "Toutes les dépendances sont déjà installées."})
    try:
        result = subprocess.run(
            [sys.executable, "-m", "pip", "install"] + missing,
            capture_output=True, text=True, timeout=120
        )
        if result.returncode == 0:
            return jsonify({"ok": True, "message": f"Installation réussie : {', '.join(missing)}"})
        else:
            return jsonify({"ok": False, "message": result.stderr[-500:]})
    except Exception as e:
        return jsonify({"ok": False, "message": str(e)})


@app.route("/api/extraction/start", methods=["POST"])
@login_required
def api_extraction_start():
    data = request.get_json(force=True)
    urls_raw = data.get("urls", "")
    urls = [u.strip() for u in re.split(r"[\n,;]+", urls_raw) if u.strip()]
    if not urls:
        return jsonify({"ok": False, "message": "Aucune URL fournie."})
    result = _extractor.start_extraction(
        urls=urls,
        profile=data.get("profile", "normal"),
        min_confidence=int(data.get("min_confidence", 40)),
        crawl=bool(data.get("crawl", False)),
        max_pages_per_site=int(data.get("max_pages", 10)),
        verify_mx=bool(data.get("verify_mx", False)),
        session_name=data.get("name", ""),
    )
    return jsonify(result)


@app.route("/api/extraction/stop", methods=["POST"])
@login_required
def api_extraction_stop():
    _extractor.stop_extraction()
    return jsonify({"ok": True})


@app.route("/api/extraction/state", methods=["GET"])
@login_required
def api_extraction_state():
    return jsonify(_extractor.get_state())


@app.route("/api/extraction/results/<session_id>", methods=["GET"])
@login_required
def api_extraction_results(session_id):
    min_conf = int(request.args.get("min_confidence", 0))
    emails = _extraction_store.get_emails(session_id, min_conf)
    session_info = _extraction_store.get_session(session_id)
    return jsonify({"ok": True, "session": session_info, "emails": emails, "count": len(emails)})


@app.route("/api/extraction/export/<session_id>", methods=["GET"])
@login_required
def api_extraction_export(session_id):
    min_conf = int(request.args.get("min_confidence", 0))
    csv_content = _extraction_store.export_csv(session_id, min_conf)
    session_info = _extraction_store.get_session(session_id)
    filename = f"extraction_{session_info.get('name','emails').replace(' ','_')}.csv"
    return Response(
        csv_content,
        mimetype="text/csv",
        headers={"Content-Disposition": f"attachment; filename=\"{filename}\""}
    )


@app.route("/api/extraction/sessions", methods=["GET"])
@login_required
def api_extraction_sessions():
    sessions = _extraction_store.list_sessions()
    return jsonify({"ok": True, "sessions": sessions})


@app.route("/api/extraction/session/<session_id>", methods=["DELETE"])
@login_required
def api_extraction_delete_session(session_id):
    ok = _extraction_store.delete_session(session_id)
    return jsonify({"ok": ok})


# ─────────────────────────────────────────
# MODULE VÉRIFICATION D'EMAILS
# ─────────────────────────────────────────
@app.route("/api/verify/start", methods=["POST"])
@login_required
def api_verify_start():
    """Lance la vérification des emails du CSV chargé."""
    data = request.get_json(force=True)

    if not _csv_session["rows"]:
        return jsonify({"ok": False, "message": "Aucun fichier CSV chargé."}), 400

    email_col = data.get("email_col") or _csv_session["email_col"]
    if not email_col:
        return jsonify({"ok": False, "message": "Colonne email non définie."}), 400

    do_smtp = bool(data.get("smtp_check", False))

    # Extraire les emails de la session CSV
    emails = []
    for row in _csv_session["rows"]:
        em = row.get(email_col, "").strip()
        if em:
            emails.append(em)

    if not emails:
        return jsonify({"ok": False, "message": "Aucun email trouvé dans la colonne sélectionnée."}), 400

    result = email_verifier.start_verification(
        emails=emails,
        do_smtp=do_smtp,
        original_rows=_csv_session["rows"],
        email_col=email_col,
    )
    status = 200 if result["ok"] else 400
    return jsonify(result), status


@app.route("/api/verify/stop", methods=["POST"])
@login_required
def api_verify_stop():
    email_verifier.stop_verification()
    return jsonify({"ok": True, "message": "Arrêt demandé."})


@app.route("/api/verify/state", methods=["GET"])
@login_required
def api_verify_state():
    return jsonify(email_verifier.get_verify_state())


@app.route("/api/verify/export", methods=["GET"])
@login_required
def api_verify_export():
    """Exporte le CSV vérifié. ?filter=valide,risquee pour filtrer."""
    filt = request.args.get("filter", "")
    status_filter = [s.strip() for s in filt.split(",") if s.strip()] or None
    csv_content = email_verifier.export_verified_csv(status_filter)
    return Response(
        csv_content,
        mimetype="text/csv",
        headers={"Content-Disposition": 'attachment; filename="emails_verifies.csv"'}
    )


@app.route("/api/verify/clean-emails", methods=["GET"])
@login_required
def api_verify_clean_emails():
    """Retourne les emails propres (valides + optionnellement risqués)."""
    include_risky = request.args.get("include_risky", "false").lower() == "true"
    clean = email_verifier.get_clean_emails(include_risky=include_risky)
    return jsonify({"ok": True, "emails": clean, "count": len(clean)})


@app.route("/api/verify/is-verified", methods=["GET"])
@login_required
def api_verify_is_verified():
    return jsonify({"verified": email_verifier.is_list_verified()})


# ─────────────────────────────────────────
# LANCEMENT
# ─────────────────────────────────────────

if __name__ == "__main__":
    if ALREADY_OPEN:
        sys.exit("Pli Volant est déjà ouvert avec ces données.")
    # Ne PAS ouvrir le navigateur : le launcher.py gère la fenêtre native.
    # Si l'utilisateur lance app.py directement, il accède via l'URL affichée.
    print("=" * 55)
    print("  Pli Volant — Serveur démarré")
    print("  Adresse : http://localhost:5000")
    print("  Ctrl+C pour arrêter")
    print("=" * 55)
    app.run(host="127.0.0.1", port=5000, debug=False, use_reloader=False)



