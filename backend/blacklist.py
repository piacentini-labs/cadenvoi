"""
Gestion de la liste noire d'adresses email.
Aucun email blacklisté ne sera jamais envoyé.
"""
import json
from backend import DATA_DIR
BLACKLIST_FILE = DATA_DIR / "blacklist.json"


def _load_set() -> set:
    if not BLACKLIST_FILE.exists():
        return set()
    try:
        data = json.loads(BLACKLIST_FILE.read_text(encoding="utf-8"))
        return set(e.lower().strip() for e in data if e.strip())
    except Exception:
        return set()


def _save(emails: set) -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    BLACKLIST_FILE.write_text(
        json.dumps(sorted(emails), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def add(email: str) -> None:
    bl = _load_set()
    bl.add(email.lower().strip())
    _save(bl)


def add_bulk(emails: list) -> int:
    """Ajoute plusieurs adresses. Retourne le nombre réellement ajouté."""
    bl = _load_set()
    before = len(bl)
    for e in emails:
        e = e.lower().strip()
        if e:
            bl.add(e)
    _save(bl)
    return len(bl) - before


def remove(email: str) -> bool:
    bl = _load_set()
    key = email.lower().strip()
    if key in bl:
        bl.discard(key)
        _save(bl)
        return True
    return False


def is_blocked(email: str) -> bool:
    return email.lower().strip() in _load_set()


def list_all() -> list:
    return sorted(_load_set())


def count() -> int:
    return len(_load_set())


def filter_rows(rows: list, email_col: str) -> tuple:
    """
    Sépare les lignes en deux listes : (à envoyer, bloquées).
    """
    bl = _load_set()
    ok, blocked = [], []
    for row in rows:
        email = row.get(email_col, "").lower().strip()
        if email in bl:
            blocked.append(row)
        else:
            ok.append(row)
    return ok, blocked
