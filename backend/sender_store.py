"""
Gestion des expéditeurs SMTP avec chiffrement Fernet.
Les mots de passe ne sont jamais stockés en clair.

Les données sont stockées dans %APPDATA%/Pli-Volant/ (Windows) ou
~/.config/pli-volant/ (Linux/Mac) pour survivre aux mises à jour.
"""
import json
import os
import uuid
from typing import Optional
from pathlib import Path
from cryptography.fernet import Fernet
from backend import USER_DATA_DIR

KEY_FILE = USER_DATA_DIR / "secret.key"
SENDERS_FILE = USER_DATA_DIR / "senders.json"


def _get_or_create_key() -> bytes:
    USER_DATA_DIR.mkdir(parents=True, exist_ok=True)
    if KEY_FILE.exists():
        return KEY_FILE.read_bytes()
    key = Fernet.generate_key()
    KEY_FILE.write_bytes(key)
    return key


def _fernet() -> Fernet:
    return Fernet(_get_or_create_key())


def _encrypt(text: str) -> str:
    return _fernet().encrypt(text.encode()).decode()


def _decrypt(token: str) -> str:
    try:
        return _fernet().decrypt(token.encode()).decode()
    except Exception:
        return ""


def load_senders() -> list:
    if not SENDERS_FILE.exists():
        return []
    try:
        return json.loads(SENDERS_FILE.read_text(encoding="utf-8"))
    except Exception:
        return []


def _save_senders(senders: list) -> None:
    USER_DATA_DIR.mkdir(parents=True, exist_ok=True)
    SENDERS_FILE.write_text(json.dumps(senders, ensure_ascii=False, indent=2), encoding="utf-8")


def get_sender(sender_id: str) -> Optional[dict]:
    for s in load_senders():
        if s["id"] == sender_id:
            return s
    return None


def get_sender_with_password(sender_id: str) -> Optional[dict]:
    """Retourne l'expéditeur avec le mot de passe déchiffré (usage interne)."""
    sender = get_sender(sender_id)
    if sender is None:
        return None
    result = dict(sender)
    if result.get("password_enc"):
        result["password"] = _decrypt(result["password_enc"])
    else:
        result["password"] = ""
    return result


def add_sender(data: dict) -> dict:
    senders = load_senders()
    sender = {
        "id": str(uuid.uuid4()),
        "name": data.get("name", "").strip(),
        "email": data.get("email", "").strip(),
        "smtp_host": data.get("smtp_host", "").strip(),
        "smtp_port": int(data.get("smtp_port", 587)),
        "security": data.get("security", "STARTTLS"),  # SSL, STARTTLS, NONE
        "auth": bool(data.get("auth", True)),
        "username": data.get("username", "").strip(),
        "imap_host": data.get("imap_host", "").strip(),
        "imap_port": int(data.get("imap_port") or 993),
        "password_enc": _encrypt(data.get("password", "")) if data.get("password") else "",
    }
    senders.append(sender)
    _save_senders(senders)
    return _public(sender)


def update_sender(sender_id: str, data: dict) -> Optional[dict]:
    senders = load_senders()
    for i, s in enumerate(senders):
        if s["id"] == sender_id:
            s["name"] = data.get("name", s["name"]).strip()
            s["email"] = data.get("email", s["email"]).strip()
            s["smtp_host"] = data.get("smtp_host", s["smtp_host"]).strip()
            s["smtp_port"] = int(data.get("smtp_port", s["smtp_port"]))
            s["security"] = data.get("security", s["security"])
            s["auth"] = bool(data.get("auth", s["auth"]))
            s["username"] = data.get("username", s["username"]).strip()
            s["imap_host"] = data.get("imap_host", s.get("imap_host", "")).strip()
            s["imap_port"] = int(data.get("imap_port") or s.get("imap_port") or 993)
            if data.get("password"):
                s["password_enc"] = _encrypt(data["password"])
            senders[i] = s
            _save_senders(senders)
            return _public(s)
    return None


def delete_sender(sender_id: str) -> bool:
    senders = load_senders()
    new = [s for s in senders if s["id"] != sender_id]
    if len(new) == len(senders):
        return False
    _save_senders(new)
    return True


def to_public(sender: dict) -> dict:
    """Retourne l'expéditeur sans le mot de passe chiffré (usage API)."""
    result = dict(sender)
    result.pop("password_enc", None)
    result["has_password"] = bool(sender.get("password_enc"))
    return result

# Alias interne pour compatibilité
_public = to_public


def list_senders_public() -> list:
    return [_public(s) for s in load_senders()]
