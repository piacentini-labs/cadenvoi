"""Chiffres du tableau de bord d'une campagne."""
from collections import Counter
from datetime import datetime

from backend import campaign_store as store, clock, tracker
from backend.log_manager import _get_conn as conn, get_campaign_stats


def build(campaign_id: str) -> dict | None:
    c = store.get(campaign_id)
    if not c:
        return None
    base = {"id": c["id"], "name": c["name"], "status": c["status"], "note": c["note"], "csv_note": c["csv_note"],
            "sender": c["sender_name"], "created_at": c["created_at"], "run_at": clock.iso(c["run_at"]),
            "resume_at": clock.iso(c["resume_at"]) if c["status"] == "paused" else None,
            "finished_at": clock.iso(c["finished_at"]), "csv_name": c["csv_name"], "complete": bool(c["payload"])}
    track = tracker.get_campaign_tracking(campaign_id)
    if not c["payload"]:                    # campagne d'une ancienne version : journal seul
        s = get_campaign_stats(campaign_id)
        return {**base, "planned": c["total"], "accepted": s["success"], "failed": s["failed"], "timeline": [],
                "removed": [], "failures": [], "tracking": None}
    with conn() as db:
        items = [dict(r) for r in db.execute("SELECT * FROM queue WHERE campaign_id=? ORDER BY id", (campaign_id,))]
    n = Counter(i["status"] for i in items)
    accepted = n["sent"]
    bounced = sum(1 for i in items if i["bounced_at"] and i["status"] == "sent")
    # Évolution par heure si la campagne tient en deux jours, sinon par jour
    times = [i["sent_at"] for i in items if i["sent_at"]]
    short = not times or max(times) - min(times) <= 48 * 3600
    fmt = "%Y-%m-%d %H:00" if short else "%Y-%m-%d"
    slots = Counter(datetime.fromtimestamp(t).strftime(fmt) for t in times)
    p = c["payload"]
    return {
        **base, "planned": len(items), "accepted": accepted, "rejected": n["rejected"], "invalid": n["invalid"],
        "failed": n["failed"], "uncertain": n["uncertain"], "pending": n["pending"] + n["sending"],
        "duplicate": n["duplicate"], "blocked": n["blocked"], "empty": n["empty"],
        "attempted": accepted + n["rejected"] + n["failed"] + n["uncertain"],
        "bounced": bounced, "delivered": accepted - bounced,
        "unsubscribed": sum(1 for i in items if i["unsubscribed_at"]),
        "timeline": [{"slot": k, "count": v} for k, v in sorted(slots.items())],
        "tracking": {k: track[k] for k in ("unique_opens", "total_opens", "unique_clicks", "total_clicks", "top_urls")}
        if p.get("tracking") else None,
        "removed": [{"email": i["recipient"], "reason": i["bad_address"]} for i in items if i["csv_removed_at"]],
        "failures": [{"email": i["recipient"], "status": "bounced" if i["bounced_at"] else i["status"],
                      "message": i["bounce_message"] or i["message"] or ""}
                     for i in items if i["status"] in store.FINAL_FAIL or i["bounced_at"]],
        "message": {k: p.get(k) for k in ("subject", "body_html", "body_text", "attachments")},
        "signature": (p.get("signature") or {}).get("name"),
    }


def to_rows(r: dict) -> list:
    """Synthèse à plat pour l'export CSV."""
    out = [("Campagne", r["name"]), ("Statut", r["status"]), ("Créée le", r["created_at"]), ("Prévus", r["planned"]),
           ("Acceptés par le serveur", r["accepted"])]
    if r["complete"]:
        out += [("Délivrés (estimation)", r["delivered"]), ("Rejetés", r["rejected"]), ("Retours d'erreur", r["bounced"]),
                ("Adresses au format invalide", r["invalid"]), ("Échecs", r["failed"]), ("Arrivée incertaine", r["uncertain"]),
                ("En attente", r["pending"]), ("Doublons ignorés", r["duplicate"]), ("Liste noire", r["blocked"]),
                ("Désinscriptions", r["unsubscribed"]), ("Adresses retirées du CSV", len(r["removed"]))]
    if r["tracking"]:
        t = r["tracking"]
        out += [("Ouvertures uniques", t["unique_opens"]), ("Clics uniques", t["unique_clicks"])]
        out += [(f"Clics : {u['url']}", u["cnt"]) for u in t["top_urls"]]
    out += [(f"Retirée : {x['email']}", x["reason"]) for x in r["removed"]]
    return out
