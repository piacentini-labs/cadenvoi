"""
Suivi des ouvertures et clics d'emails.
- Pixel 1×1 transparent pour les ouvertures
- Redirection pour les clics sur liens
"""
import sqlite3
from contextlib import contextmanager
import threading
from datetime import datetime
from backend import DATA_DIR

_DB_PATH = DATA_DIR / "tracker.db"
_lock = threading.Lock()


@contextmanager
def _conn():
    """Connexion validée (ou annulée en cas d'erreur) puis fermée à la sortie du bloc with."""
    c = sqlite3.connect(str(_DB_PATH), check_same_thread=False, timeout=30)
    c.row_factory = sqlite3.Row
    try:
        with c:
            yield c
    finally:
        c.close()


def init_db():
    """Crée les tables de suivi si elles n'existent pas."""
    _DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    with _conn() as c:
        c.executescript("""
            CREATE TABLE IF NOT EXISTS tracking_opens (
                id         INTEGER PRIMARY KEY AUTOINCREMENT,
                msg_id     TEXT NOT NULL,
                campaign_id TEXT,
                recipient  TEXT,
                opened_at  TEXT NOT NULL,
                ip         TEXT,
                user_agent TEXT
            );
            CREATE INDEX IF NOT EXISTS idx_opens_msg ON tracking_opens(msg_id);
            CREATE INDEX IF NOT EXISTS idx_opens_cid ON tracking_opens(campaign_id);

            CREATE TABLE IF NOT EXISTS tracking_clicks (
                id         INTEGER PRIMARY KEY AUTOINCREMENT,
                msg_id     TEXT NOT NULL,
                campaign_id TEXT,
                recipient  TEXT,
                url        TEXT,
                clicked_at TEXT NOT NULL,
                ip         TEXT,
                user_agent TEXT
            );
            CREATE INDEX IF NOT EXISTS idx_clicks_msg ON tracking_clicks(msg_id);
            CREATE INDEX IF NOT EXISTS idx_clicks_cid ON tracking_clicks(campaign_id);

            CREATE TABLE IF NOT EXISTS tracking_messages (
                msg_id      TEXT PRIMARY KEY,
                campaign_id TEXT NOT NULL,
                recipient   TEXT NOT NULL,
                subject     TEXT,
                created_at  TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_msgs_cid ON tracking_messages(campaign_id);

            CREATE TABLE IF NOT EXISTS relay_cursor (id INTEGER PRIMARY KEY CHECK (id=1), position INTEGER NOT NULL);
        """)


def get_cursor() -> int:
    with _conn() as c:
        r = c.execute("SELECT position FROM relay_cursor").fetchone()
    return r["position"] if r else 0


def record_events(events: list, position: int):
    """Enregistre les événements du relais et la position lue, en une seule opération."""
    with _lock:
        with _conn() as c:
            for e in events:
                row = c.execute("SELECT campaign_id, recipient FROM tracking_messages WHERE msg_id=?", (e.get("m"),)).fetchone()
                if not row or e.get("a") not in ("o", "c"):
                    continue
                at = datetime.fromtimestamp(e["t"]).isoformat()
                if e["a"] == "o":
                    c.execute("INSERT INTO tracking_opens (msg_id, campaign_id, recipient, opened_at) VALUES (?,?,?,?)",
                              (e["m"], row["campaign_id"], row["recipient"], at))
                else:
                    c.execute("INSERT INTO tracking_clicks (msg_id, campaign_id, recipient, url, clicked_at) VALUES (?,?,?,?,?)",
                              (e["m"], row["campaign_id"], row["recipient"], e.get("u", ""), at))
            c.execute("INSERT OR REPLACE INTO relay_cursor VALUES (1, ?)", (position,))


def register_message(msg_id: str, campaign_id: str, recipient: str, subject: str = ""):
    """Enregistre un message pour le suivi."""
    with _lock:
        with _conn() as c:
            c.execute("""
                INSERT OR IGNORE INTO tracking_messages
                (msg_id, campaign_id, recipient, subject, created_at)
                VALUES (?,?,?,?,?)
            """, (msg_id, campaign_id, recipient, subject, datetime.now().isoformat()))


def record_open(msg_id: str, ip: str = "", user_agent: str = ""):
    """Enregistre une ouverture."""
    with _lock:
        with _conn() as c:
            # Récupérer les infos du message
            row = c.execute("SELECT campaign_id, recipient FROM tracking_messages WHERE msg_id=?", (msg_id,)).fetchone()
            campaign_id = row["campaign_id"] if row else ""
            recipient = row["recipient"] if row else ""
            c.execute("""
                INSERT INTO tracking_opens (msg_id, campaign_id, recipient, opened_at, ip, user_agent)
                VALUES (?,?,?,?,?,?)
            """, (msg_id, campaign_id, recipient, datetime.now().isoformat(), ip, user_agent))


def record_click(msg_id: str, url: str, ip: str = "", user_agent: str = ""):
    """Enregistre un clic."""
    with _lock:
        with _conn() as c:
            row = c.execute("SELECT campaign_id, recipient FROM tracking_messages WHERE msg_id=?", (msg_id,)).fetchone()
            campaign_id = row["campaign_id"] if row else ""
            recipient = row["recipient"] if row else ""
            c.execute("""
                INSERT INTO tracking_clicks (msg_id, campaign_id, recipient, url, clicked_at, ip, user_agent)
                VALUES (?,?,?,?,?,?,?)
            """, (msg_id, campaign_id, recipient, url, datetime.now().isoformat(), ip, user_agent))


def get_campaign_tracking(campaign_id: str) -> dict:
    """Retourne les stats de tracking pour une campagne."""
    with _conn() as c:
        total_msgs = c.execute(
            "SELECT COUNT(*) as n FROM tracking_messages WHERE campaign_id=?", (campaign_id,)
        ).fetchone()["n"]

        unique_opens = c.execute(
            "SELECT COUNT(DISTINCT msg_id) as n FROM tracking_opens WHERE campaign_id=?", (campaign_id,)
        ).fetchone()["n"]

        total_opens = c.execute(
            "SELECT COUNT(*) as n FROM tracking_opens WHERE campaign_id=?", (campaign_id,)
        ).fetchone()["n"]

        unique_clicks = c.execute(
            "SELECT COUNT(DISTINCT msg_id) as n FROM tracking_clicks WHERE campaign_id=?", (campaign_id,)
        ).fetchone()["n"]

        total_clicks = c.execute(
            "SELECT COUNT(*) as n FROM tracking_clicks WHERE campaign_id=?", (campaign_id,)
        ).fetchone()["n"]

        # Top URLs cliquées
        top_urls = [dict(r) for r in c.execute("""
            SELECT url, COUNT(*) as cnt
            FROM tracking_clicks WHERE campaign_id=?
            GROUP BY url ORDER BY cnt DESC LIMIT 5
        """, (campaign_id,)).fetchall()]

        # Détail par destinataire
        recipients = [dict(r) for r in c.execute("""
            SELECT
                m.recipient,
                m.subject,
                (SELECT COUNT(*) FROM tracking_opens o WHERE o.msg_id=m.msg_id) as opens,
                (SELECT COUNT(*) FROM tracking_clicks cl WHERE cl.msg_id=m.msg_id) as clicks,
                (SELECT MIN(o.opened_at) FROM tracking_opens o WHERE o.msg_id=m.msg_id) as first_open
            FROM tracking_messages m
            WHERE m.campaign_id=?
            ORDER BY opens DESC, clicks DESC
            LIMIT 100
        """, (campaign_id,)).fetchall()]

    open_rate  = round(unique_opens / total_msgs * 100, 1) if total_msgs else 0
    click_rate = round(unique_clicks / total_msgs * 100, 1) if total_msgs else 0

    return {
        "campaign_id":   campaign_id,
        "total_tracked": total_msgs,
        "unique_opens":  unique_opens,
        "total_opens":   total_opens,
        "open_rate":     open_rate,
        "unique_clicks": unique_clicks,
        "total_clicks":  total_clicks,
        "click_rate":    click_rate,
        "top_urls":      top_urls,
        "recipients":    recipients,
    }


def get_global_tracking_stats() -> dict:
    """Stats de tracking globales."""
    with _conn() as c:
        total_tracked  = c.execute("SELECT COUNT(*) as n FROM tracking_messages").fetchone()["n"]
        unique_opens   = c.execute("SELECT COUNT(DISTINCT msg_id) as n FROM tracking_opens").fetchone()["n"]
        unique_clicks  = c.execute("SELECT COUNT(DISTINCT msg_id) as n FROM tracking_clicks").fetchone()["n"]
    return {
        "total_tracked": total_tracked,
        "unique_opens":  unique_opens,
        "unique_clicks": unique_clicks,
        "open_rate":     round(unique_opens / total_tracked * 100, 1) if total_tracked else 0,
        "click_rate":    round(unique_clicks / total_tracked * 100, 1) if total_tracked else 0,
    }


# Pixel GIF 1×1 transparent (constante binaire)
TRANSPARENT_PIXEL = (
    b"GIF89a\x01\x00\x01\x00\x80\x00\x00\xff\xff\xff\x00\x00\x00"
    b"!\xf9\x04\x00\x00\x00\x00\x00,\x00\x00\x00\x00\x01\x00"
    b"\x01\x00\x00\x02\x02D\x01\x00;"
)
