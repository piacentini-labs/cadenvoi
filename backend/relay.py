"""Relais de suivi : petites adresses publiques hébergées en ligne (dossier relais/).

Le relais ne reçoit aucune adresse email, seulement des identifiants aléatoires signés.
"""
import base64
import hashlib
import hmac
import io
import secrets
import zipfile
from urllib.parse import urlencode

import requests

from backend import _app_base, config_store, tracker
from pathlib import Path
import sys


def _secret() -> str:
    s = config_store.get("relay_secret")
    if not s:
        s = secrets.token_hex(32)
        config_store.set_value("relay_secret", s)
    return s


def _base() -> str:
    return (config_store.get("relay_url") or "").strip()


def valid_url(url: str) -> bool:
    """HTTPS obligatoire (sauf essai sur ce PC)."""
    return url.startswith(("https://", "http://127.0.0.1", "http://localhost"))


def enabled() -> bool:
    return valid_url(_base())


def sign(text: str) -> str:
    return hmac.new(_secret().encode(), text.encode(), hashlib.sha256).hexdigest()[:32]


def _url(**params) -> str:
    return _base() + "?" + urlencode(params)


def open_url(msg_id: str) -> str:
    return _url(a="o", m=msg_id, s=sign(f"o|{msg_id}"))


def click_url(msg_id: str, target: str) -> str:
    u = base64.urlsafe_b64encode(target.encode()).decode().rstrip("=")
    return _url(a="c", m=msg_id, u=u, s=sign(f"c|{msg_id}|{u}"))


def unsubscribe_url(msg_id: str) -> str:
    return _url(a="u", m=msg_id, s=sign(f"u|{msg_id}"))


def _api_key() -> str:
    return sign("api")


def fetch() -> dict:
    """Récupère les nouveaux événements. Retourne {ok, message, unsubscribed: [msg_id]}."""
    if not enabled():
        return {"ok": False, "message": "Relais non configuré.", "unsubscribed": []}
    unsubscribed, total = [], 0
    try:
        while True:
            cursor = tracker.get_cursor()
            r = requests.get(_url(a="e", **{"from": cursor}), headers={"X-Relay-Key": _api_key()},
                             timeout=20, allow_redirects=False)
            if r.status_code == 403:
                return {"ok": False, "message": "Le relais refuse la clé : réinstallez le ZIP fourni par l'application.", "unsubscribed": unsubscribed}
            r.raise_for_status()
            data = r.json()
            tracker.record_events(data["events"], int(data["next"]))
            unsubscribed += [e["m"] for e in data["events"] if e.get("a") == "u"]
            total += len(data["events"])
            if not data["events"] or int(data["next"]) == cursor:
                break
        return {"ok": True, "message": f"Relais joignable, {total} nouvel(s) événement(s).", "unsubscribed": unsubscribed}
    except (requests.RequestException, ValueError, KeyError, TypeError) as e:
        return {"ok": False, "message": f"Relais injoignable : {type(e).__name__}", "unsubscribed": unsubscribed}


def source_dir() -> Path:
    base = Path(sys._MEIPASS) if getattr(sys, "frozen", False) else _app_base()
    return base / "relais"


def build_zip() -> bytes:
    """ZIP prêt à déposer en ligne, avec la clé propre à cette installation."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for name in ("index.php", ".htaccess", "LISEZ-MOI.txt"):
            z.write(source_dir() / name, f"suivi/{name}")
        z.writestr("suivi/config.php", f"<?php\nreturn ['secret' => '{_secret()}'];\n")
    return buf.getvalue()
