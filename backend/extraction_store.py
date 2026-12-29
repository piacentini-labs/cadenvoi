"""
Stockage SQLite des sessions et résultats d'extraction d'adresses e-mail.
"""
import sqlite3
import csv
import io
import json
from datetime import datetime
from backend import DATA_DIR
DB_FILE = DATA_DIR / "extraction.db"


def _get_conn():
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(DB_FILE), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    with _get_conn() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS extraction_sessions (
                id           TEXT PRIMARY KEY,
                created_at   TEXT NOT NULL,
                name         TEXT,
                urls_input   TEXT,
                status       TEXT DEFAULT 'pending',
                pages_done   INTEGER DEFAULT 0,
                pages_total  INTEGER DEFAULT 0,
                emails_found INTEGER DEFAULT 0,
                emails_valid INTEGER DEFAULT 0,
                finished_at  TEXT
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS extracted_emails (
                id           INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id   TEXT NOT NULL,
                email        TEXT NOT NULL,
                source_url   TEXT,
                context      TEXT,
                confidence   INTEGER DEFAULT 0,
                mx_valid     INTEGER,
                is_duplicate INTEGER DEFAULT 0,
                found_at     TEXT NOT NULL,
                UNIQUE(session_id, email)
            )
        """)
        conn.execute("CREATE INDEX IF NOT EXISTS idx_ext_session ON extracted_emails(session_id)")
        conn.commit()


def create_session(session_id: str, name: str, urls: list) -> None:
    with _get_conn() as conn:
        conn.execute(
            "INSERT INTO extraction_sessions (id, created_at, name, urls_input, status, pages_total) VALUES (?,?,?,?,'running',?)",
            (session_id, datetime.now().isoformat(), name, json.dumps(urls), len(urls))
        )
        conn.commit()


def update_session(session_id: str, **kwargs):
    if not kwargs:
        return
    fields = ", ".join(f"{k}=?" for k in kwargs)
    values = list(kwargs.values()) + [session_id]
    with _get_conn() as conn:
        conn.execute(f"UPDATE extraction_sessions SET {fields} WHERE id=?", values)
        conn.commit()


def add_email(session_id: str, email: str, source_url: str, context: str, confidence: int, mx_valid=None) -> bool:
    """Ajoute un email. Retourne True si nouveau, False si doublon."""
    try:
        with _get_conn() as conn:
            conn.execute(
                """INSERT INTO extracted_emails
                   (session_id, email, source_url, context, confidence, mx_valid, found_at)
                   VALUES (?,?,?,?,?,?,?)""",
                (session_id, email.lower().strip(), source_url, context[:300], confidence,
                 mx_valid, datetime.now().isoformat())
            )
            conn.commit()
            return True
    except sqlite3.IntegrityError:
        return False  # doublon


def get_session(session_id: str) -> dict:
    with _get_conn() as conn:
        row = conn.execute(
            "SELECT * FROM extraction_sessions WHERE id=?", (session_id,)
        ).fetchone()
        return dict(row) if row else {}


def get_emails(session_id: str, min_confidence: int = 0) -> list:
    with _get_conn() as conn:
        rows = conn.execute(
            """SELECT email, source_url, confidence, mx_valid, found_at
               FROM extracted_emails
               WHERE session_id=? AND confidence>=?
               ORDER BY confidence DESC, found_at ASC""",
            (session_id, min_confidence)
        ).fetchall()
        return [dict(r) for r in rows]


def list_sessions(limit: int = 50) -> list:
    with _get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM extraction_sessions ORDER BY created_at DESC LIMIT ?", (limit,)
        ).fetchall()
        return [dict(r) for r in rows]


def delete_session(session_id: str) -> bool:
    with _get_conn() as conn:
        conn.execute("DELETE FROM extracted_emails WHERE session_id=?", (session_id,))
        r = conn.execute("DELETE FROM extraction_sessions WHERE id=?", (session_id,))
        conn.commit()
        return r.rowcount > 0


def export_csv(session_id: str, min_confidence: int = 0) -> str:
    """Exporte les emails d'une session en CSV (retourne la chaîne CSV)."""
    emails = get_emails(session_id, min_confidence)
    output = io.StringIO()
    writer = csv.DictWriter(output, fieldnames=['email', 'source_url', 'confidence', 'mx_valid', 'found_at'])
    writer.writeheader()
    for row in emails:
        row['mx_valid'] = {1: 'oui', 0: 'non', None: ''}[row.get('mx_valid')]
        writer.writerow(row)
    return output.getvalue()
