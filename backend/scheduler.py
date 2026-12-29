"""Tâches de fond : moteur d'envoi, relais de suivi et retours d'erreur."""
import json
import threading

from backend import DATA_DIR, campaign_runner, campaign_store, clock

OLD_FILE = DATA_DIR / "scheduled.json"
_stop = threading.Event()
_thread = None


def _migrate():
    """Reprend les planifications de l'ancienne version. Celles déjà dépassées ne partent pas seules."""
    if not OLD_FILE.exists():
        return
    try:
        items = json.loads(OLD_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return
    for item in items:
        if item.get("status") != "pending":
            continue
        d = item["campaign_data"]
        run_at = clock.parse(item["run_at"])
        r = campaign_runner.start_campaign(
            sender_id=d.get("sender_id", ""), rows=d.get("rows", []), email_col=d.get("email_col", "email"),
            payload={k: d.get(k) for k in ("subject", "body_text", "body_html", "delay", "rate_limit", "attachments")},
            campaign_name=d.get("campaign_name") or "Planifiée", run_at=run_at)
        if r["ok"] and run_at < clock.now():
            campaign_store.set_status(r["campaign_id"], "stopped", note="Date dépassée avant la mise à jour : à relancer")
    OLD_FILE.replace(OLD_FILE.with_suffix(".json.migre"))


def sync(force: bool = False) -> list:
    """Relève le relais et les boîtes mail, puis nettoie les CSV. Retourne les messages à afficher."""
    from backend import returns
    return returns.sync(force)


def _loop():
    while not _stop.wait(300):
        try:
            sync()
        except Exception:
            pass        # nouvel essai au tour suivant ; le détail s'affiche au rafraîchissement manuel


def start_scheduler():
    global _thread
    if _thread and _thread.is_alive():
        return
    _stop.clear()
    _migrate()
    campaign_runner.start_worker()
    _thread = threading.Thread(target=_loop, daemon=True, name="releves")
    _thread.start()


def stop_scheduler():
    _stop.set()
    campaign_runner.stop_worker()
