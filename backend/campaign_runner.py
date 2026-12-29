"""
Moteur d'envoi : une file d'attente enregistrée en base, traitée par un seul thread.

Une campagne avance ainsi : scheduled -> queued -> running -> (paused -> queued)* -> completed.
Tout l'état utile est en base : fermer l'application ne perd ni ne double aucun envoi.
"""
import json
import threading
import uuid
from datetime import datetime
from email.utils import make_msgid
from typing import Optional
from urllib.parse import quote

from backend import campaign_store as store
from backend import blacklist, clock, composer, config_store, log_manager, relay, smtp_manager, tracker
from backend.sender_store import get_sender_with_password

MAX_ATTEMPTS = 6
_lock = threading.RLock()
_wake = threading.Event()
_quit = threading.Event()
_stop_ids: set = set()
_thread: Optional[threading.Thread] = None
_state = {"running": False, "campaign_id": None, "status": None, "name": "", "current_recipient": "",
          "log": [], "error": None, "rotation_senders": []}
on_finished = []        # fonctions appelées avec l'identifiant de la campagne terminée


# ─── État affiché ─────────────────────────────────────
def get_state() -> dict:
    with _lock:
        out = {**_state, "log": list(_state["log"])}
    cid = out["campaign_id"]
    c = store.get(cid) if cid else None
    n = store.counts(cid) if c else {}
    skipped = n.get("duplicate", 0) + n.get("blocked", 0) + n.get("empty", 0)
    out.update(success=n.get("sent", 0), failed=n.get("failed_total", 0), blocked=n.get("blocked", 0),
               duplicates=n.get("duplicate", 0), pending=n.get("pending", 0),
               total=(c["total"] - skipped) if c else 0,
               resume_at=clock.iso(c["resume_at"]) if c and c["status"] == "paused" else None,
               note=c["note"] if c else None, status=c["status"] if c else None)
    out["current"] = out["success"] + out["failed"]
    return out


def _log(kind: str, message: str):
    with _lock:
        _state["log"] = (_state["log"] + [{"type": kind, "message": message,
                                           "time": datetime.now().strftime("%H:%M:%S")}])[-200:]


def is_running() -> bool:
    with _lock:
        return _state["running"]


def _inject_tracking(html: str, msg_id: str, base_url: str) -> str:
    """Ancien format de suivi (serveur local). Les campagnes passent par le relais."""
    if not html or not base_url:
        return html
    return composer.add_tracking(
        html, lambda u: f"{base_url}/api/track/click/{msg_id}?url={quote(u, safe=':/')}",
        f"{base_url}/api/track/open/{msg_id}")


# ─── Commandes ────────────────────────────────────────
def start_campaign(sender_id: str, rows: list, email_col: str, payload: dict, campaign_name: str = "",
                   sender_ids: list = None, resume_campaign_id: str = None, run_at: float = None,
                   csv_path: str = "", csv_name: str = "") -> dict:
    """Met une campagne en file (envoi immédiat, ou à run_at)."""
    if resume_campaign_id:
        old = store.get(resume_campaign_id)
        if old and old["payload"]:
            return resume(resume_campaign_id)
    ids = sender_ids if sender_ids and len(sender_ids) > 1 else [sender_id]
    senders = [s for s in (get_sender_with_password(i) for i in ids) if s]
    if not senders:
        return {"ok": False, "message": "Aucun expéditeur valide trouvé."}
    if not rows:
        return {"ok": False, "message": "La liste de contacts est vide."}
    if payload.get("tracking") and not relay.enabled():
        return {"ok": False, "message": "Le suivi demande le relais en ligne : configurez-le dans Paramètres, ou désactivez le suivi."}
    name = campaign_name or f"Campagne {datetime.now().strftime('%d/%m/%Y %H:%M')}"
    payload = dict(payload, sender_ids=[s["id"] for s in senders])
    busy = is_running() or bool(store.by_status("queued", "running"))
    cid = store.create(payload, rows, email_col, name, senders[0], "scheduled" if run_at else "queued",
                       run_at, csv_path, csv_name, campaign_id=resume_campaign_id)
    n = store.counts(cid)
    message = f"{n.get('pending', 0)} email(s) à envoyer."
    if n.get("duplicate"):
        message += f" {n['duplicate']} doublon(s) ignoré(s)."
    if n.get("blocked"):
        message += f" {n['blocked']} en liste noire ignorée(s)."
    if run_at:
        message = "Campagne planifiée : " + message
    else:
        message = ("Campagne en attente de la fin de l'envoi en cours : " if busy else "Campagne lancée : ") + message
        if not busy:
            _show(cid, name, senders)
    _wake.set()
    return {"ok": True, "campaign_id": cid, "message": message}


def stop_campaign(campaign_id: str = None) -> bool:
    """Arrête la campagne indiquée (par défaut, celle affichée). Elle pourra être reprise."""
    with _lock:
        cid = campaign_id or _state["campaign_id"]
        if not cid:
            return False
        if _state["running"] and _state["campaign_id"] == cid:
            _stop_ids.add(cid)
            _wake.set()
            return True
        c = store.get(cid)
        if c and c["status"] in ("queued", "paused", "running"):
            store.set_status(cid, "stopped", resume_at=None, note="Arrêtée par l'utilisateur")
            return True
    return False


def resume(campaign_id: str) -> dict:
    c = store.get(campaign_id)
    if not c or not c["payload"]:
        return {"ok": False, "message": "Cette campagne ne peut pas être reprise ici."}
    if c["status"] not in ("stopped", "paused", "error"):
        return {"ok": False, "message": "Cette campagne n'est pas arrêtée."}
    with log_manager._get_conn() as db:
        db.execute("UPDATE queue SET status='pending', attempts=0, next_try=0 WHERE campaign_id=? AND status='failed'", (campaign_id,))
        db.execute("UPDATE queue SET next_try=0 WHERE campaign_id=? AND status='pending'", (campaign_id,))
    _stop_ids.discard(campaign_id)
    store.set_status(campaign_id, "queued", resume_at=None, note=None, queued_at=clock.now())
    _wake.set()
    return {"ok": True, "campaign_id": campaign_id,
            "message": f"Campagne reprise : {store.counts(campaign_id).get('pending', 0)} email(s) restant(s)."}


# ─── Traitement ───────────────────────────────────────
def _show(cid: str, name: str, senders: list):
    with _lock:
        if _state["campaign_id"] != cid:
            _state["log"] = []
        _state.update(campaign_id=cid, name=name, error=None, current_recipient="",
                      rotation_senders=[f"{s['name']} <{s['email']}>" for s in senders] if len(senders) > 1 else [])


def _pause_between(cid: str, seconds: float) -> None:
    end = clock.now() + seconds
    while clock.now() < end and cid not in _stop_ids and not _quit.is_set():
        clock.sleep(min(1.0, max(0.01, end - clock.now())))


def _end(cid: str, status: str, note: str = None, resume_at: float = None):
    done = status == "completed"
    store.set_status(cid, status, note=note, resume_at=resume_at, finished_at=clock.now() if done else None)
    store.refresh_counters(cid)
    if done:
        for hook in on_finished:
            try:
                hook(cid)
            except Exception as e:
                _log("error", f"Traitement de fin de campagne : {e}")


def process(cid: str) -> None:
    """Envoie une campagne jusqu'à sa fin, une pause ou un arrêt."""
    c = store.get(cid)
    p = c["payload"]
    senders = [s for s in (get_sender_with_password(i) for i in p["sender_ids"]) if s]
    if not senders:
        return _end(cid, "error", "L'expéditeur de cette campagne n'existe plus.")
    with _lock:
        _show(cid, c["name"], senders)
        _state["running"] = True
    store.set_status(cid, "running", resume_at=None, note=None)
    attachments = store.attachment_paths(c)
    interval = 3600.0 / p["rate_limit"] if p.get("rate_limit") else float(p.get("delay") or 0)
    turn = store.counts(cid).get("sent", 0)
    try:
        while True:
            if _quit.is_set():
                return store.set_status(cid, "queued")
            if cid in _stop_ids:
                _stop_ids.discard(cid)
                _log("info", "Campagne arrêtée.")
                return _end(cid, "stopped", "Arrêtée par l'utilisateur")
            item = store.next_pending(cid)
            if not item:
                n = store.refresh_counters(cid)
                _log("info", f"Campagne terminée : {n.get('sent', 0)} succès, {n['failed_total']} échec(s).")
                return _end(cid, "completed")
            if item["next_try"] > clock.now():
                _log("info", "En pause : nouvel essai des messages refusés temporairement.")
                return _end(cid, "paused", "Refus temporaire : nouvel essai automatique", item["next_try"])

            limit = int(config_store.get("daily_limit") or 100)
            slots = [(store.available_at(s["email"], limit), s) for s in senders]
            free = [s for (at, _), s in slots if at <= clock.now()]
            if not free:
                (at, reason), _ = min(slots, key=lambda x: x[0][0])
                _log("warning", f"En pause : {reason}. Reprise automatique.")
                return _end(cid, "paused", reason, at)
            sender = next(s for s in senders[turn % len(senders):] + senders if s in free)
            turn += 1

            if blacklist.is_blocked(item["recipient"]):      # désinscrit depuis le lancement
                store.update_item(item["id"], status="blocked")
                continue
            sent = _send_one(cid, p, item, sender, attachments)
            if sent == "stop":
                return
            if sent and store.next_pending(cid):
                _pause_between(cid, interval)
    finally:
        with _lock:
            _state.update(running=False, current_recipient="")


def _send_one(cid: str, p: dict, item: dict, sender: dict, attachments: list):
    """Retourne True si le serveur a été sollicité, False sinon, 'stop' si la campagne doit s'arrêter."""
    to = item["recipient"]
    with _lock:
        _state["current_recipient"] = to
    msg_id = item["msg_id"] or str(uuid.uuid4())
    message_id = make_msgid(domain=sender["email"].split("@")[-1])
    m = composer.compose(p, json.loads(item["row"]), sender["email"], msg_id)
    store.update_item(item["id"], status="sending", msg_id=msg_id, message_id=message_id, sender_email=sender["email"])
    r = smtp_manager.send_email(sender, to, m["subject"], m["text"], m["html"] or None,
                                attachments=attachments, headers=m["headers"], message_id=message_id)
    retry = r.get("retry")
    if r["ok"]:
        store.count_send(sender["email"])
        store.release(sender["email"])
        if p.get("tracking"):
            tracker.register_message(msg_id, cid, to, m["subject"])
        store.update_item(item["id"], status="sent", sent_at=clock.now(), message=None)
        _log("success", f"✓ {to}")
    elif r["status"] == "auth_error" or retry == "stop":
        store.update_item(item["id"], status="pending")
        _log("error", r["message"])
        _end(cid, "error", r["message"])
        return "stop"
    elif retry == "sender":
        limited = "Refus" in r["message"]
        store.update_item(item["id"], status="pending", message=r["message"])
        store.hold(sender["email"], 3600 if limited else 600,
                   "Limite d'envoi signalée par le serveur" if limited else "Serveur d'envoi injoignable")
        _log("warning", f"{to} remis en attente. {r['message']}")
        return False
    elif retry == "message" and item["attempts"] + 1 < MAX_ATTEMPTS:
        store.update_item(item["id"], status="pending", attempts=item["attempts"] + 1,
                          next_try=clock.now() + 900 * 2 ** item["attempts"], message=r["message"])
        _log("warning", f"{to} : refus temporaire, nouvel essai plus tard.")
        return True
    else:
        status = {"invalid_email": "invalid", "rejected": "rejected"}.get(r["status"], "failed")
        if retry == "uncertain":
            status = "uncertain"
            store.count_send(sender["email"])
        store.update_item(item["id"], status=status, message=r["message"], bad_address=r.get("bad_address"))
        _log("error", f"✗ {to} : {r['message']}")
    log_manager.log_send(cid, to, m["subject"], sender["email"], "success" if r["ok"] else r["status"],
                         None if r["ok"] else r["message"])
    store.refresh_counters(cid)
    return r["status"] != "invalid_email"


def step() -> bool:
    """Un tour du moteur : réveille ce qui est dû, puis traite une campagne. False s'il n'y a rien à faire."""
    now = clock.now()
    for c in store.by_status("scheduled", "paused"):
        due = c["run_at"] if c["status"] == "scheduled" else c["resume_at"]
        if due is not None and due <= now:
            store.set_status(c["id"], "queued")
    ready = store.by_status("queued")
    if not ready:
        return False
    process(ready[0]["id"])
    return True


def _loop():
    while not _quit.is_set():
        try:
            if step():
                continue
        except Exception as e:
            with _lock:
                _state["error"] = str(e)
                cid = _state["campaign_id"]
            _log("error", f"Erreur interne : {e}")
            if cid and (store.get(cid) or {}).get("status") in ("running", "queued"):
                store.set_status(cid, "error", note=f"Erreur interne : {e}")
        _wake.wait(2)
        _wake.clear()


def start_worker():
    global _thread
    if _thread and _thread.is_alive():
        return
    _quit.clear()
    store.recover()
    _thread = threading.Thread(target=_loop, daemon=True, name="envois")
    _thread.start()


def stop_worker():
    """Fermeture de l'application : l'envoi en cours se termine, la suite reprendra au prochain lancement."""
    _quit.set()
    _wake.set()
    if _thread and _thread.is_alive():
        _thread.join(20)


# ─── Test et aperçu ───────────────────────────────────
def send_test_email(sender_id: str, test_address: str, payload: dict, sample_row: dict = None) -> dict:
    """Envoie un email de test identique au futur envoi. Il compte dans la limite des 24 h."""
    sender = get_sender_with_password(sender_id)
    if sender is None:
        return {"ok": False, "message": "Expéditeur introuvable."}
    limit = int(config_store.get("daily_limit") or 100)
    at, reason = store.available_at(sender["email"], limit)
    if at > clock.now():
        return {"ok": False, "message": f"{reason}. Disponible le {datetime.fromtimestamp(at).strftime('%d/%m à %H:%M')}."}
    m = composer.compose(dict(payload, tracking=False), sample_row or {}, sender["email"], str(uuid.uuid4()))
    r = smtp_manager.send_email(sender, test_address, m["subject"], m["text"], m["html"] or None,
                                attachments=payload.get("attachments"), headers=m["headers"])
    if r["ok"]:
        store.count_send(sender["email"])
    return r
