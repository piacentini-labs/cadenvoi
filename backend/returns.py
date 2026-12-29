"""Retours après envoi : relais de suivi, messages d'erreur reçus et nettoyage du CSV."""
import email
import imaplib
import re
import threading
from datetime import datetime, timedelta
from email import policy
from email.utils import parseaddr
from pathlib import Path

from backend import blacklist, campaign_store as store, clock, csv_cleaner, relay, sender_store
from backend.log_manager import _get_conn as conn
from backend.smtp_manager import nonexistent_address

_lock = threading.Lock()
_last = {"relay": 0.0, "imap": 0.0}
WATCH_DAYS = 14
_UUID = re.compile(r"[a-f0-9]{8}-[a-f0-9-]{27}", re.I)


# ─── Désinscription ───────────────────────────────────
def unsubscribe(msg_id: str) -> bool:
    """Ajoute à la liste noire le destinataire du message."""
    with conn() as c:
        r = c.execute("SELECT id, recipient, unsubscribed_at FROM queue WHERE msg_id=?", (msg_id.lower(),)).fetchone()
        if not r:
            return False
        if not r["unsubscribed_at"]:
            c.execute("UPDATE queue SET unsubscribed_at=? WHERE id=?", (clock.now(), r["id"]))
    blacklist.add(r["recipient"])
    return True


# ─── Messages d'erreur (bounces) ──────────────────────
def parse_bounce(raw: bytes) -> dict | None:
    """Analyse un avis de non-remise standard. Retourne {message_id, code, text, permanent}."""
    msg = email.message_from_bytes(raw, policy=policy.compat32)
    status = text = action = original = ""
    for part in msg.walk():
        kind = part.get_content_type()
        if kind == "message/delivery-status":
            for block in part.get_payload() if isinstance(part.get_payload(), list) else []:
                status = str(block.get("Status") or status).strip()
                action = str(block.get("Action") or action).strip().lower()
                text = " ".join(str(block.get("Diagnostic-Code") or text).split())
        elif kind == "message/rfc822" and isinstance(part.get_payload(), list):
            original = str(part.get_payload()[0].get("Message-ID") or original).strip()
        elif kind == "text/rfc822-headers":
            body = (part.get_payload(decode=True) or b"").decode("utf-8", "replace")
            original = str(email.message_from_string(body).get("Message-ID") or original).strip()
    if not original or not (status or text):
        return None
    found = re.search(r"\b([45]\d\d)\b", text)
    code = int(found.group(1)) if found else (500 if status.startswith("5") else 400)
    return {"message_id": original, "code": code, "text": f"{status} {text}".strip(),
            "permanent": status.startswith("5") and action in ("failed", "")}


def record_bounce(b: dict) -> bool:
    """Rattache l'erreur au message d'origine grâce à son identifiant exact."""
    if not b or not b["permanent"]:
        return False
    bad = f"Adresse inexistante ({b['text'][:120]})" if nonexistent_address(b["code"], b["text"]) else None
    with conn() as c:
        return c.execute("""UPDATE queue SET bounced_at=?, bounce_message=?, bad_address=COALESCE(bad_address, ?)
                            WHERE message_id=? AND bounced_at IS NULL""",
                         (clock.now(), b["text"][:500], bad, b["message_id"])).rowcount > 0


def imap_settings(sender: dict) -> tuple[str, int]:
    host = sender.get("imap_host") or re.sub(r"^smtp", "imap", sender.get("smtp_host", ""))
    return host, int(sender.get("imap_port") or 993)


def read_mailbox(sender: dict, since: datetime) -> dict:
    """Lit (sans rien modifier) les erreurs et demandes de désinscription reçues par l'expéditeur."""
    host, port = imap_settings(sender)
    bounces = unsubs = 0
    box = imaplib.IMAP4_SSL(host, port, timeout=20)
    try:
        box.login(sender.get("username") or sender["email"], sender.get("password", ""))
        box.select("INBOX", readonly=True)
        day = since.strftime("%d-") + ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov",
                                       "Dec"][since.month - 1] + since.strftime("-%Y")
        ids = {}
        for kind, query in (("b", 'FROM "mailer-daemon"'), ("b", 'FROM "postmaster"'),
                            ("b", 'SUBJECT "undelivered"'), ("u", 'SUBJECT "DESINSCRIPTION"')):
            ok, data = box.search(None, f"(SINCE {day} {query})")
            for i in (data[0] or b"").split() if ok == "OK" else []:
                ids.setdefault(i, kind)
        for i, kind in ids.items():
            ok, data = box.fetch(i, "(BODY.PEEK[HEADER])" if kind == "u" else "(BODY.PEEK[])")
            if ok != "OK" or not data or not isinstance(data[0], tuple):
                continue
            if kind == "b":
                bounces += record_bounce(parse_bounce(data[0][1]))
            else:
                h = email.message_from_bytes(data[0][1], policy=policy.default)
                found = _UUID.search(str(h["Subject"] or ""))
                if found and unsubscribe(found.group(0)):
                    unsubs += 1
                elif not found and parseaddr(str(h["From"]))[1]:
                    blacklist.add(parseaddr(str(h["From"]))[1])
    finally:
        try:
            box.logout()
        except Exception:
            pass
    return {"bounces": bounces, "unsubscribes": unsubs}


# ─── Nettoyage du CSV ─────────────────────────────────
def clean_csv(campaign_id: str) -> dict:
    """Retire du CSV d'origine les adresses au format impossible ou déclarées inexistantes."""
    c = store.get(campaign_id)
    if not c or not c["payload"]:
        return {"removed": 0, "message": ""}
    with conn() as db:
        rows = [dict(r) for r in db.execute(
            """SELECT id, recipient, status, bad_address FROM queue
               WHERE campaign_id=? AND csv_removed_at IS NULL AND (status='invalid' OR bad_address IS NOT NULL)""",
            (campaign_id,))]
    targets = []
    for r in rows:
        reason = r["bad_address"] or ("Format d'adresse invalide" if csv_cleaner.clearly_invalid(r["recipient"]) else None)
        if reason:
            targets.append((r["id"], r["recipient"], reason))
    if not targets:
        return {"removed": 0, "message": ""}
    note = None
    try:
        if not c["csv_path"] or not Path(c["csv_path"]).is_file():
            raise FileNotFoundError
        result = csv_cleaner.remove(c["csv_path"], c["payload"]["email_col"], {t[1] for t in targets})
    except FileNotFoundError:
        note = "Fichier CSV introuvable : adresses invalides non retirées."
    except PermissionError:
        note = "Fichier CSV ouvert dans un autre programme (Excel ?) : fermez-le puis actualisez."
    except (OSError, ValueError) as e:
        note = f"CSV non modifié : {e}"
    if note:
        store.set_csv_note(campaign_id, note)
        return {"removed": 0, "message": note}
    with conn() as db:
        db.executemany("UPDATE queue SET csv_removed_at=?, bad_address=? WHERE id=?",
                       [(clock.now(), reason, i) for i, _, reason in targets])
    note = f"{len(result['removed'])} ligne(s) retirée(s) de {c['csv_name'] or Path(c['csv_path']).name}. Copie d'origine : {result['backup']}" \
        if result["removed"] else "Adresses invalides déjà absentes du fichier."
    store.set_csv_note(campaign_id, note)
    return {"removed": len(result["removed"]), "message": note}


# ─── Relevé complet ───────────────────────────────────
def sync(force: bool = False) -> list:
    messages = []
    with _lock:
        now = clock.now()
        since = now - WATCH_DAYS * 86400
        with conn() as c:
            used = {r[0].lower() for r in c.execute(
                "SELECT DISTINCT sender_email FROM queue WHERE sent_at > ? AND sender_email IS NOT NULL", (since,))}
            recent = [r[0] for r in c.execute("SELECT DISTINCT campaign_id FROM queue WHERE sent_at > ?", (since,))]
        if relay.enabled():
            r = relay.fetch()
            for m in r["unsubscribed"]:
                unsubscribe(m)
            if not r["ok"]:
                messages.append(r["message"])
        if used and (force or now - _last["imap"] > 600):
            _last["imap"] = now
            for s in sender_store.load_senders():
                if s["email"].lower() not in used or not s.get("auth"):
                    continue
                try:
                    read_mailbox(sender_store.get_sender_with_password(s["id"]), datetime.fromtimestamp(since) - timedelta(days=1))
                except (imaplib.IMAP4.error, OSError) as e:
                    messages.append(f"Boîte {s['email']} illisible (IMAP) : {e}")
        for cid in recent:
            r = clean_csv(cid)
            if r["removed"]:
                messages.append(r["message"])
    return messages
