"""Campagnes conservées : contenu, liste, pièces jointes, file d'attente et quota."""
import json
import shutil
import uuid
from pathlib import Path

from backend import DATA_DIR, blacklist, clock
from backend.log_manager import _get_conn as conn
from backend.log_manager import create_campaign, get_already_sent

CAMPAIGNS_DIR = DATA_DIR / "campaigns"
DAY = 86400
FINAL_FAIL = ("rejected", "invalid", "failed", "uncertain")


# ─── Création et lecture ──────────────────────────────
def folder(campaign_id: str) -> Path:
    return CAMPAIGNS_DIR / Path(campaign_id).name


def create(payload: dict, rows: list, email_col: str, name: str, sender: dict, status: str,
           run_at: float = None, csv_path: str = "", csv_name: str = "", campaign_id: str = None) -> str:
    """Enregistre la campagne complète et sa file d'attente (doublons et liste noire écartés)."""
    existing = campaign_id is not None
    cid = campaign_id or str(uuid.uuid4())
    payload = dict(payload, email_col=email_col, columns=list(rows[0].keys()) if rows else [])

    # Copie des pièces jointes : la campagne reste complète si l'original est supprimé
    copies = []
    for src in payload.get("attachments") or []:
        dest = folder(cid) / "pieces-jointes" / Path(src).name
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dest)
        copies.append(dest.name)
    payload["attachments"] = copies

    sent_before = {e.lower() for e in get_already_sent(cid)} if existing else set()
    blocked = set(blacklist.list_all())
    seen, items = set(), []
    for row in rows:
        address = (row.get(email_col) or "").strip()
        key = address.lower()
        if not address:
            state = "empty"
        elif key in sent_before:
            state = "sent"
        elif key in seen:
            state = "duplicate"
        elif key in blocked:
            state = "blocked"
        else:
            state = "pending"
        seen.add(key)
        items.append((cid, address, json.dumps(row, ensure_ascii=False), state))

    if not existing:
        create_campaign(cid, name, sender.get("id", ""), sender.get("name", ""), len(rows))
    with conn() as c:
        c.executemany("INSERT INTO queue (campaign_id, recipient, row, status) VALUES (?,?,?,?)", items)
        c.execute("""UPDATE campaigns SET payload=?, status=?, run_at=?, queued_at=?, csv_path=?, csv_name=?,
                     total=?, note=NULL WHERE id=?""",
                  (json.dumps(payload, ensure_ascii=False), status, run_at, run_at or clock.now(),
                   csv_path, csv_name, len(rows), cid))
    return cid


def get(campaign_id: str) -> dict | None:
    with conn() as c:
        r = c.execute("SELECT * FROM campaigns WHERE id=?", (campaign_id,)).fetchone()
    if not r:
        return None
    d = dict(r)
    d["payload"] = json.loads(d["payload"]) if d.get("payload") else None
    return d


def rows_of(campaign_id: str) -> list:
    """Liste de contacts d'origine, sans les adresses retirées du CSV."""
    with conn() as c:
        return [json.loads(r["row"]) for r in c.execute(
            "SELECT row FROM queue WHERE campaign_id=? AND csv_removed_at IS NULL ORDER BY id", (campaign_id,))]


def attachment_paths(campaign: dict) -> list:
    base = folder(campaign["id"]) / "pieces-jointes"
    return [str(base / Path(n).name) for n in (campaign["payload"] or {}).get("attachments", [])]


def set_status(campaign_id: str, status: str, **fields) -> None:
    fields = {"status": status, **fields}
    with conn() as c:
        c.execute(f"UPDATE campaigns SET {', '.join(k + '=?' for k in fields)} WHERE id=?",
                  (*fields.values(), campaign_id))


def set_csv_note(campaign_id: str, note: str) -> None:
    with conn() as c:
        c.execute("UPDATE campaigns SET csv_note=? WHERE id=?", (note, campaign_id))


def by_status(*statuses) -> list:
    with conn() as c:
        return [dict(r) for r in c.execute(
            f"SELECT id, name, status, run_at, resume_at, queued_at, created_at, note, total FROM campaigns "
            f"WHERE payload IS NOT NULL AND status IN ({','.join('?' * len(statuses))}) "
            f"ORDER BY COALESCE(queued_at, 0), created_at", statuses)]


def delete_files(campaign_id: str) -> None:
    d = folder(campaign_id)
    if campaign_id and d.parent == CAMPAIGNS_DIR and d.is_dir():
        shutil.rmtree(d, ignore_errors=True)


# ─── File d'attente ───────────────────────────────────
def counts(campaign_id: str) -> dict:
    with conn() as c:
        out = {r["status"]: r["n"] for r in c.execute(
            "SELECT status, COUNT(*) n FROM queue WHERE campaign_id=? GROUP BY status", (campaign_id,))}
    out["failed_total"] = sum(out.get(k, 0) for k in FINAL_FAIL)
    return out


def next_pending(campaign_id: str) -> dict | None:
    with conn() as c:
        r = c.execute("""SELECT * FROM queue WHERE campaign_id=? AND status='pending'
                         ORDER BY next_try > ?, CASE WHEN next_try > ? THEN next_try ELSE 0 END, id LIMIT 1""",
                      (campaign_id, clock.now(), clock.now())).fetchone()
    return dict(r) if r else None


def update_item(item_id: int, **fields) -> None:
    with conn() as c:
        c.execute(f"UPDATE queue SET {', '.join(k + '=?' for k in fields)} WHERE id=?", (*fields.values(), item_id))


def refresh_counters(campaign_id: str) -> dict:
    n = counts(campaign_id)
    with conn() as c:
        c.execute("UPDATE campaigns SET sent=?, failed=? WHERE id=?", (n.get("sent", 0), n["failed_total"], campaign_id))
    return n


def recover() -> None:
    """Au démarrage : reprendre ce qui était en cours, sans jamais risquer un double envoi."""
    with conn() as c:
        c.execute("""UPDATE queue SET status='uncertain',
                     message='Application fermée pendant cet envoi : arrivée incertaine, non renvoyé.' WHERE status='sending'""")
        c.execute("UPDATE campaigns SET status='queued' WHERE status='running' AND payload IS NOT NULL")
        c.execute("UPDATE campaigns SET status='stopped' WHERE status='running' AND payload IS NULL")


# ─── Quota : 24 h glissantes par expéditeur ───────────
def count_send(sender_email: str) -> None:
    now = clock.now()
    with conn() as c:
        c.execute("INSERT INTO quota VALUES (?,?)", (sender_email.lower(), now))
        c.execute("DELETE FROM quota WHERE at < ?", (now - 2 * DAY,))


def used(sender_email: str) -> int:
    with conn() as c:
        return c.execute("SELECT COUNT(*) FROM quota WHERE sender_email=? AND at > ?",
                         (sender_email.lower(), clock.now() - DAY)).fetchone()[0]


def hold(sender_email: str, seconds: float, reason: str) -> None:
    with conn() as c:
        c.execute("INSERT OR REPLACE INTO sender_hold VALUES (?,?,?)",
                  (sender_email.lower(), clock.now() + seconds, reason))


def release(sender_email: str) -> None:
    with conn() as c:
        c.execute("DELETE FROM sender_hold WHERE sender_email=?", (sender_email.lower(),))


def available_at(sender_email: str, limit: int) -> tuple[float, str]:
    """(moment où cet expéditeur peut envoyer, motif d'attente). Moment <= maintenant : disponible."""
    key, now = sender_email.lower(), clock.now()
    with conn() as c:
        h = c.execute("SELECT until, reason FROM sender_hold WHERE sender_email=?", (key,)).fetchone()
        r = c.execute("SELECT at FROM quota WHERE sender_email=? AND at > ? ORDER BY at DESC LIMIT 1 OFFSET ?",
                      (key, now - DAY, max(1, limit) - 1)).fetchone()
    waits = [(0.0, "")]
    if h and h["until"] > now:
        waits.append((h["until"], h["reason"]))
    if r:
        waits.append((r["at"] + DAY, f"Limite de {limit} emails par 24 h atteinte"))
    return max(waits)
