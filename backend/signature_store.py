"""Signatures d'email : création, modèles et logo.

Mise en page en tableau, adaptée du projet MIT "responsive-html-email-signature"
(voir THIRD-PARTY-NOTICES.md).
"""
import html as _html
import json
import re
import uuid

from backend import DATA_DIR

FILE = DATA_DIR / "signatures.json"
FIELDS = ("full_name", "role", "company", "phone", "email", "website", "address")
TEMPLATES = {"logo-gauche": "Logo à gauche", "logo-dessus": "Logo au-dessus",
             "ligne": "Filet coloré", "simple": "Texte simple"}
_LOGO = re.compile(r"^data:image/(png|jpeg|gif);base64,[A-Za-z0-9+/=]+$")
MAX_LOGO = 700_000


def load() -> list:
    try:
        return json.loads(FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []


def _save(items: list) -> None:
    tmp = FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(FILE)


def clean(data: dict) -> dict:
    """Valide les champs. Lève ValueError avec un message lisible."""
    out = {k: str(data.get(k) or "").strip()[:200] for k in FIELDS}
    out["name"] = str(data.get("name") or "").strip()[:80]
    out["template"] = data.get("template") if data.get("template") in TEMPLATES else "logo-gauche"
    color = str(data.get("color") or "")
    out["color"] = color if re.fullmatch(r"#[0-9a-fA-F]{6}", color) else "#2563eb"
    try:
        out["logo_width"] = min(300, max(40, int(data.get("logo_width") or 120)))
    except (TypeError, ValueError):
        out["logo_width"] = 120
    logo = str(data.get("logo") or "")
    if logo and (not _LOGO.match(logo) or len(logo) > MAX_LOGO):
        raise ValueError("Logo refusé : utilisez une image PNG, JPEG ou GIF de moins de 500 Ko.")
    out["logo"] = logo
    return out


def save(data: dict, sig_id: str = None) -> dict:
    sig = clean(data)
    if not sig["name"]:
        raise ValueError("Donnez un nom à la signature.")
    if not any(sig[k] for k in FIELDS) and not sig["logo"]:
        raise ValueError("La signature est vide.")
    items = load()
    sig["id"] = sig_id or str(uuid.uuid4())
    if sig_id:
        if not any(s["id"] == sig_id for s in items):
            raise KeyError(sig_id)
        items = [sig if s["id"] == sig_id else s for s in items]
    else:
        items.append(sig)
    _save(items)
    return sig


def delete(sig_id: str) -> bool:
    items = load()
    kept = [s for s in items if s["id"] != sig_id]
    if len(kept) == len(items):
        return False
    _save(kept)
    return True


def _site(url: str) -> str:
    return url if re.match(r"https?://", url, re.I) else "https://" + url


def render(sig: dict) -> dict:
    """Retourne {html, text} prêt à ajouter au message."""
    e = _html.escape
    color, font = sig["color"], "font-family:Arial,Helvetica,sans-serif"
    lines = []
    if sig["full_name"]:
        lines.append(f'<div style="font-size:16px;font-weight:bold;color:{color}">{e(sig["full_name"])}</div>')
    job = " · ".join(e(sig[k]) for k in ("role", "company") if sig[k])
    if job:
        lines.append(f'<div style="font-size:13px;color:#444444">{job}</div>')
    link = f'style="color:{color};text-decoration:none"'
    contact = []
    if sig["phone"]:
        contact.append(f'<a href="tel:{e(re.sub(r"[^0-9+]", "", sig["phone"]))}" {link}>{e(sig["phone"])}</a>')
    if sig["email"]:
        contact.append(f'<a href="mailto:{e(sig["email"])}" {link}>{e(sig["email"])}</a>')
    if sig["website"]:
        contact.append(f'<a href="{e(_site(sig["website"]))}" {link}>{e(re.sub(r"^https?://", "", sig["website"]))}</a>')
    if contact:
        lines.append(f'<div style="font-size:12px;color:#666666;padding-top:6px">{" &nbsp;|&nbsp; ".join(contact)}</div>')
    if sig["address"]:
        lines.append(f'<div style="font-size:12px;color:#666666">{e(sig["address"])}</div>')
    body = "".join(lines)
    logo = (f'<img src="{sig["logo"]}" width="{sig["logo_width"]}" alt="{e(sig["company"] or "Logo")}" '
            f'style="display:block;border:0;width:{sig["logo_width"]}px;height:auto">') if sig["logo"] else ""

    table = '<table role="presentation" cellpadding="0" cellspacing="0" border="0" style="' + font + ';line-height:1.45">'
    side = f'<td valign="middle" style="padding-left:16px;border-left:3px solid {color}">{body}</td>'
    if sig["template"] == "logo-gauche":
        first = f'<td valign="middle" style="padding-right:16px">{logo}</td>' if logo else ""
        out = f"{table}<tr>{first}{side if body else ''}</tr></table>"
    elif sig["template"] == "logo-dessus":
        top = f'<tr><td style="padding-bottom:10px">{logo}</td></tr>' if logo else ""
        out = f"{table}{top}<tr><td>{body}</td></tr></table>"
    elif sig["template"] == "ligne":
        bottom = f'<div style="padding-top:10px">{logo}</div>' if logo else ""
        out = f'{table}<tr><td style="border-top:3px solid {color};padding-top:10px">{body}{bottom}</td></tr></table>'
    else:
        out = f"{table}<tr><td>{body}{logo}</td></tr></table>"

    text = [sig["full_name"], " - ".join(sig[k] for k in ("role", "company") if sig[k]),
            sig["phone"], sig["email"], _site(sig["website"]) if sig["website"] else "", sig["address"]]
    return {"html": out, "text": "\n".join(t for t in text if t)}


def snapshot(sig_id: str) -> dict | None:
    """Copie figée pour une campagne : la modifier plus tard ne change pas les envois passés."""
    for s in load():
        if s["id"] == sig_id:
            return {"id": sig_id, "name": s["name"], **render(s)}
    return None
