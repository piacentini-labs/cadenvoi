"""
Configuration générale de l'application.
Stockée dans data/config.json.
"""
import hashlib
import json
import os
from typing import Optional
from backend import DATA_DIR
CONFIG_FILE = DATA_DIR / "config.json"

DEFAULTS = {
    "auth_enabled": False,
    "password_hash": "",
    "password_salt": "",
    "rate_limit_per_hour": 0,   # 0 = illimité
    "default_delay": 5,
    "app_name": "Pli Volant",
    "daily_limit": 100,         # envois maximum par expéditeur sur 24 h glissantes
    "unsubscribe_enabled": True,
    "relay_url": "",            # adresse publique du relais de suivi
    "relay_secret": "",
}


def load() -> dict:
    if not CONFIG_FILE.exists():
        return dict(DEFAULTS)
    try:
        stored = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
        return {**DEFAULTS, **stored}
    except Exception:
        return dict(DEFAULTS)


def save(config: dict) -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    CONFIG_FILE.write_text(json.dumps(config, ensure_ascii=False, indent=2), encoding="utf-8")


def get(key: str):
    return load().get(key, DEFAULTS.get(key))


def set_value(key: str, value) -> None:
    config = load()
    config[key] = value
    save(config)


def set_password(password: str) -> None:
    salt = os.urandom(16).hex()
    h = hashlib.sha256((salt + password).encode("utf-8")).hexdigest()
    config = load()
    config["password_hash"] = h
    config["password_salt"] = salt
    config["auth_enabled"] = True
    save(config)


def check_password(password: str) -> bool:
    config = load()
    if not config.get("auth_enabled"):
        return True
    salt = config.get("password_salt", "")
    h = hashlib.sha256((salt + password).encode("utf-8")).hexdigest()
    return h == config.get("password_hash", "")


def disable_auth() -> None:
    config = load()
    config["auth_enabled"] = False
    config["password_hash"] = ""
    config["password_salt"] = ""
    save(config)
