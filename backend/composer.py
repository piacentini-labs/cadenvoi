"""Construction du message final : variables, signature, suivi et désinscription.

Aperçu, email de test et campagne passent tous ici : ce qui est affiché est ce qui part.
"""
import html as _html
import re
from urllib.parse import quote

from backend import relay, template_engine

_HREF = re.compile(r"""(<a\b[^>]*?\bhref\s*=\s*)(["'])(.*?)\2""", re.I | re.S)


def insert_end(document: str, fragment: str) -> str:
    """Ajoute un fragment à la fin du message, avant </body> s'il existe."""
    pos = document.lower().rfind("</body>")
    return document + fragment if pos < 0 else document[:pos] + fragment + document[pos:]


def add_tracking(document: str, link_for, pixel_url: str) -> str:
    """Remplace les liens web par des liens suivis et ajoute le pixel d'ouverture."""
    def swap(m):
        url = _html.unescape(m.group(3)).strip()
        if not re.match(r"https?://", url, re.I):
            return m.group(0)
        return f'{m.group(1)}"{_html.escape(link_for(url))}"'

    pixel = f'<img src="{_html.escape(pixel_url)}" width="1" height="1" style="display:none" alt="">'
    return insert_end(_HREF.sub(swap, document), pixel)


def text_to_html(text: str) -> str:
    return ('<div style="font-family:Arial,sans-serif;font-size:14px;color:#222">'
            + _html.escape(text).replace("\n", "<br>") + "</div>")


def html_to_text(document: str) -> str:
    t = re.sub(r"(?is)<(style|script|head).*?</\1>", "", document)
    t = re.sub(r"(?i)<br\s*/?>|</(p|div|h\d|li|tr)>", "\n", t)
    return re.sub(r"\n{3,}", "\n\n", _html.unescape(re.sub(r"<[^>]+>", "", t))).strip()


def unsubscribe_link(sender_email: str, msg_id: str) -> tuple[str, dict]:
    """Lien de désinscription et en-têtes. Sans relais, la demande arrive par email."""
    mailto = f"mailto:{sender_email}?subject={quote('DESINSCRIPTION ' + msg_id)}"
    if relay.enabled():
        url = relay.unsubscribe_url(msg_id)
        return url, {"List-Unsubscribe": f"<{url}>, <{mailto}>",
                     "List-Unsubscribe-Post": "List-Unsubscribe=One-Click"}
    return mailto, {"List-Unsubscribe": f"<{mailto}>"}


def compose(payload: dict, row: dict, sender_email: str, msg_id: str) -> dict:
    """Retourne {subject, text, html, headers}."""
    subject = " ".join(template_engine.render(payload.get("subject", ""), row).split())
    text = template_engine.render(payload.get("body_text", ""), row)
    html = template_engine.render(payload.get("body_html", ""), row, html=True)
    signature = payload.get("signature") or {}
    unsubscribe = payload.get("unsubscribe", True)
    headers = {}

    if not text.strip() and html.strip():
        text = html_to_text(html)
    if not html.strip() and (signature or unsubscribe or payload.get("tracking")):
        html = text_to_html(text)

    if signature:
        html = insert_end(html, '<br>' + signature.get("html", ""))
        text = f"{text.rstrip()}\n\n-- \n{signature.get('text', '')}"

    if payload.get("tracking") and relay.enabled():
        html = add_tracking(html, lambda u: relay.click_url(msg_id, u), relay.open_url(msg_id))

    if unsubscribe:
        link, headers = unsubscribe_link(sender_email, msg_id)
        html = insert_end(html, (
            '<div style="margin-top:24px;padding-top:10px;border-top:1px solid #dddddd;'
            'font-family:Arial,sans-serif;font-size:11px;color:#767676">'
            'Vous ne souhaitez plus recevoir ces messages ? '
            f'<a href="{_html.escape(link)}" style="color:#767676">Se désinscrire</a></div>'))
        text = f"{text.rstrip()}\n\nSe désinscrire : {link}"

    return {"subject": subject, "text": text, "html": html, "headers": headers}
