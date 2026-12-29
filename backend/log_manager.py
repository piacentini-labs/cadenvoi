"""
Gestion du journal des envois via SQLite.
"""
import sqlite3
from contextlib import contextmanager
import csv
import io
from typing import Optional
from datetime import datetime
from backend import DATA_DIR
DB_FILE = DATA_DIR / "logs.db"


@contextmanager
def _get_conn():
    """Connexion validée (ou annulée en cas d'erreur) puis fermée à la sortie du bloc with."""
    c = sqlite3.connect(str(DB_FILE), check_same_thread=False, timeout=30)
    c.row_factory = sqlite3.Row
    try:
        with c:
            yield c
    finally:
        c.close()


def init_db():
    """Crée les tables si elles n'existent pas."""
    with _get_conn() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS campaigns (
                id          TEXT PRIMARY KEY,
                name        TEXT NOT NULL,
                created_at  TEXT NOT NULL,
                sender_id   TEXT NOT NULL,
                sender_name TEXT NOT NULL,
                total       INTEGER DEFAULT 0,
                sent        INTEGER DEFAULT 0,
                failed      INTEGER DEFAULT 0,
                status      TEXT DEFAULT 'pending'
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS send_log (
                id            INTEGER PRIMARY KEY AUTOINCREMENT,
                campaign_id   TEXT NOT NULL,
                sent_at       TEXT NOT NULL,
                recipient     TEXT NOT NULL,
                subject       TEXT NOT NULL,
                sender_email  TEXT NOT NULL,
                status        TEXT NOT NULL,
                error_message TEXT
            )
        """)
        conn.execute("CREATE INDEX IF NOT EXISTS idx_log_campaign ON send_log(campaign_id)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_log_recipient ON send_log(campaign_id, recipient)")
        # Évolution : campagnes complètes, file d'attente et quota (ajouts seulement)
        cols = {r["name"] for r in conn.execute("PRAGMA table_info(campaigns)")}
        for name, kind in (("payload", "TEXT"), ("run_at", "REAL"), ("resume_at", "REAL"),
                           ("queued_at", "REAL"), ("finished_at", "REAL"), ("note", "TEXT"),
                           ("csv_path", "TEXT"), ("csv_name", "TEXT"), ("csv_note", "TEXT")):
            if name not in cols:
                conn.execute(f"ALTER TABLE campaigns ADD COLUMN {name} {kind}")
        first_run = not conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='quota'").fetchone()
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS queue (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                campaign_id TEXT NOT NULL,
                recipient TEXT NOT NULL,
                row TEXT NOT NULL,
                status TEXT NOT NULL,
                attempts INTEGER DEFAULT 0,
                next_try REAL DEFAULT 0,
                message TEXT,
                sender_email TEXT,
                msg_id TEXT,
                message_id TEXT,
                sent_at REAL,
                bad_address TEXT,
                bounced_at REAL,
                bounce_message TEXT,
                unsubscribed_at REAL,
                csv_removed_at REAL
            );
            CREATE INDEX IF NOT EXISTS idx_queue_campaign ON queue(campaign_id, status);
            CREATE INDEX IF NOT EXISTS idx_queue_msg ON queue(msg_id);
            CREATE INDEX IF NOT EXISTS idx_queue_message ON queue(message_id);
            CREATE TABLE IF NOT EXISTS quota (sender_email TEXT NOT NULL, at REAL NOT NULL);
            CREATE INDEX IF NOT EXISTS idx_quota ON quota(sender_email, at);
            CREATE TABLE IF NOT EXISTS sender_hold (
                sender_email TEXT PRIMARY KEY, until REAL NOT NULL, reason TEXT);
        """)
        if first_run:
            # Les envois récents faits avant la mise à jour comptent dans la limite des 24 h
            for r in conn.execute("SELECT sender_email, sent_at FROM send_log WHERE status='success'").fetchall():
                try:
                    at = datetime.fromisoformat(r["sent_at"]).timestamp()
                except ValueError:
                    continue
                if at > datetime.now().timestamp() - 86400:
                    conn.execute("INSERT INTO quota VALUES (?,?)", (r["sender_email"].lower(), at))
        conn.commit()


def create_campaign(campaign_id: str, name: str, sender_id: str, sender_name: str, total: int):
    with _get_conn() as conn:
        conn.execute(
            "INSERT INTO campaigns (id, name, created_at, sender_id, sender_name, total, status) VALUES (?,?,?,?,?,?,'running')",
            (campaign_id, name, datetime.now().isoformat(), sender_id, sender_name, total)
        )
        conn.commit()


def update_campaign_status(campaign_id: str, status: str, sent: int = None, failed: int = None):
    with _get_conn() as conn:
        if sent is not None and failed is not None:
            conn.execute(
                "UPDATE campaigns SET status=?, sent=?, failed=? WHERE id=?",
                (status, sent, failed, campaign_id)
            )
        else:
            conn.execute("UPDATE campaigns SET status=? WHERE id=?", (status, campaign_id))
        conn.commit()


def log_send(campaign_id: str, recipient: str, subject: str, sender_email: str,
             status: str, error_message: str = None):
    with _get_conn() as conn:
        conn.execute(
            """INSERT INTO send_log (campaign_id, sent_at, recipient, subject, sender_email, status, error_message)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (campaign_id, datetime.now().isoformat(), recipient, subject, sender_email, status, error_message)
        )
        conn.commit()


def get_already_sent(campaign_id: str) -> set:
    """Retourne les adresses déjà envoyées avec succès pour une campagne."""
    with _get_conn() as conn:
        rows = conn.execute(
            "SELECT recipient FROM send_log WHERE campaign_id=? AND status='success'",
            (campaign_id,)
        ).fetchall()
    return {row["recipient"] for row in rows}


def get_campaigns() -> list:
    with _get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM campaigns ORDER BY created_at DESC"
        ).fetchall()
    return [dict(r) for r in rows]


def get_campaign(campaign_id: str) -> Optional[dict]:
    with _get_conn() as conn:
        row = conn.execute("SELECT * FROM campaigns WHERE id=?", (campaign_id,)).fetchone()
    return dict(row) if row else None


def get_logs(campaign_id: str = None, status: str = None, limit: int = 500) -> list:
    query = "SELECT * FROM send_log WHERE 1=1"
    params = []
    if campaign_id:
        query += " AND campaign_id=?"
        params.append(campaign_id)
    if status:
        query += " AND status=?"
        params.append(status)
    query += " ORDER BY sent_at DESC LIMIT ?"
    params.append(limit)

    with _get_conn() as conn:
        rows = conn.execute(query, params).fetchall()
    return [dict(r) for r in rows]


def export_logs_csv(campaign_id: str = None) -> str:
    """Retourne un export CSV du journal sous forme de chaîne."""
    logs = get_logs(campaign_id=campaign_id, limit=100000)
    output = io.StringIO()
    writer = csv.DictWriter(output, fieldnames=[
        "id", "campaign_id", "sent_at", "recipient", "subject",
        "sender_email", "status", "error_message"
    ])
    writer.writeheader()
    writer.writerows(logs)
    return output.getvalue()


def get_campaign_stats(campaign_id: str) -> dict:
    with _get_conn() as conn:
        total = conn.execute(
            "SELECT COUNT(*) FROM send_log WHERE campaign_id=?", (campaign_id,)
        ).fetchone()[0]
        success = conn.execute(
            "SELECT COUNT(*) FROM send_log WHERE campaign_id=? AND status='success'", (campaign_id,)
        ).fetchone()[0]
        failed = conn.execute(
            "SELECT COUNT(*) FROM send_log WHERE campaign_id=? AND status!='success'", (campaign_id,)
        ).fetchone()[0]
    return {"total": total, "success": success, "failed": failed}


def get_global_stats() -> dict:
    """Statistiques globales pour le tableau de bord."""
    with _get_conn() as conn:
        total_campaigns = conn.execute("SELECT COUNT(*) FROM campaigns").fetchone()[0]
        total_sent = conn.execute("SELECT COUNT(*) FROM send_log").fetchone()[0]
        total_success = conn.execute(
            "SELECT COUNT(*) FROM send_log WHERE status='success'"
        ).fetchone()[0]
        total_failed = conn.execute(
            "SELECT COUNT(*) FROM send_log WHERE status!='success'"
        ).fetchone()[0]
        # Taux de réussite
        rate = round(total_success / total_sent * 100, 1) if total_sent > 0 else 0

        # Dernières campagnes (7 dernières) pour graphique
        recent = conn.execute("""
            SELECT name, sent, failed, created_at
            FROM campaigns
            ORDER BY created_at DESC
            LIMIT 7
        """).fetchall()

        # Répartition des statuts
        status_counts = conn.execute("""
            SELECT status, COUNT(*) as cnt
            FROM send_log
            GROUP BY status
        """).fetchall()

    return {
        "total_campaigns": total_campaigns,
        "total_sent": total_sent,
        "total_success": total_success,
        "total_failed": total_failed,
        "success_rate": rate,
        "recent_campaigns": [dict(r) for r in recent],
        "status_counts": {r["status"]: r["cnt"] for r in status_counts},
    }


def delete_campaign(campaign_id: str) -> bool:
    """Supprime une campagne et tous ses logs."""
    with _get_conn() as conn:
        conn.execute("DELETE FROM send_log WHERE campaign_id=?", (campaign_id,))
        conn.execute("DELETE FROM queue WHERE campaign_id=?", (campaign_id,))
        result = conn.execute("DELETE FROM campaigns WHERE id=?", (campaign_id,))
        conn.commit()
    return result.rowcount > 0
