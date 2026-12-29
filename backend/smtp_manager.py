"""
Gestion des connexions SMTP et de l'envoi d'emails.
Supporte les pièces jointes (PDF, images, etc.).
"""
import base64
import mimetypes
import smtplib
import ssl
import re
import os
import uuid
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.mime.base import MIMEBase
from email.mime.image import MIMEImage
from email import encoders
from email.utils import formataddr, formatdate, make_msgid
from pathlib import Path
from typing import Optional


EMAIL_REGEX = re.compile(
    r"^[a-zA-Z0-9._%+\-'&/=!#$*?^{|}~]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,63}$"
)


def validate_email(address: str) -> bool:
    return bool(EMAIL_REGEX.match(address.strip()))


_DATA_URI_IMG = re.compile(
    r'(src\s*=\s*["\'])data:image/([a-zA-Z0-9.+-]+);base64,([A-Za-z0-9+/=\s]+)(["\'])'
)


def _extract_inline_images(html: str):
    """Remplace les <img src="data:..."> par des références cid: ; retourne (html, [(cid, subtype, bytes)])."""
    images = []

    def repl(m):
        subtype = m.group(2).lower()
        if subtype == "jpg":
            subtype = "jpeg"
        if subtype not in ("png", "jpeg", "gif", "webp", "bmp"):
            return m.group(0)
        try:
            data = base64.b64decode(re.sub(r"\s+", "", m.group(3)))
        except Exception:
            return m.group(0)
        cid = f"img{len(images) + 1}.{uuid.uuid4().hex[:12]}@pli-volant"
        images.append((cid, subtype, data))
        return f"{m.group(1)}cid:{cid}{m.group(4)}"

    return _DATA_URI_IMG.sub(repl, html), images


def _build_attachment_part(path: Path):
    """Construit la partie MIME d'une pièce jointe avec le bon type et un nom de fichier encodé (accents OK)."""
    ctype, encoding = mimetypes.guess_type(path.name)
    if ctype is None or encoding is not None:
        ctype = "application/octet-stream"
    maintype, subtype = ctype.split("/", 1)
    part = MIMEBase(maintype, subtype)
    part.set_payload(path.read_bytes())
    encoders.encode_base64(part)
    part.add_header("Content-Disposition", "attachment", filename=("utf-8", "", path.name))
    return part


def _build_connection(sender: dict):
    """Crée et retourne une connexion SMTP selon le type de sécurité."""
    host = sender["smtp_host"]
    port = int(sender["smtp_port"])
    security = sender.get("security", "STARTTLS").upper()

    if security == "SSL":
        context = ssl.create_default_context()
        conn = smtplib.SMTP_SSL(host, port, context=context, timeout=15)
    elif security == "STARTTLS":
        conn = smtplib.SMTP(host, port, timeout=15)
        conn.ehlo()
        context = ssl.create_default_context()
        conn.starttls(context=context)
        conn.ehlo()
    else:  # NONE
        conn = smtplib.SMTP(host, port, timeout=15)
        conn.ehlo()

    if sender.get("auth"):
        conn.login(sender.get("username", ""), sender.get("password", ""))

    return conn


def test_connection(sender: dict) -> dict:
    """Teste la connexion SMTP. Retourne {'ok': bool, 'message': str}."""
    try:
        conn = _build_connection(sender)
        conn.quit()
        return {"ok": True, "message": "Connexion réussie."}
    except smtplib.SMTPAuthenticationError:
        return {"ok": False, "message": "Authentification refusée. Vérifiez le login et le mot de passe."}
    except smtplib.SMTPConnectError as e:
        return {"ok": False, "message": f"Impossible de se connecter au serveur : {e}"}
    except ssl.SSLError as e:
        return {"ok": False, "message": f"Erreur TLS/SSL : {e}"}
    except smtplib.SMTPException as e:
        return {"ok": False, "message": f"Erreur SMTP : {e}"}
    except OSError as e:
        return {"ok": False, "message": f"Erreur réseau : {e}"}
    except Exception as e:
        return {"ok": False, "message": f"Erreur inattendue : {e}"}


def send_email(
    sender: dict,
    to_email: str,
    subject: str,
    body_text: str,
    body_html: str = None,
    attachments: Optional[list] = None,
    headers: Optional[dict] = None,
    message_id: str = None,
) -> dict:
    """
    Envoie un email avec pièces jointes optionnelles.
    attachments : liste de chemins de fichiers absolus.
    Retourne {'ok': bool, 'message': str, 'status': str}
    Statuts : 'accepted', 'invalid_email', 'auth_error', 'rejected', 'error'
    'retry' précise quoi faire en cas d'échec :
      'sender'    limite d'envoi atteinte ou serveur injoignable : mettre l'expéditeur en pause
      'message'   refus temporaire de ce message : réessayer plus tard
      'uncertain' connexion coupée pendant l'envoi : ne pas renvoyer (risque de doublon)
    'bad_address' : motif si le serveur affirme que l'adresse n'existe pas.
    """
    to_email = to_email.strip()

    if not validate_email(to_email):
        return {"ok": False, "message": "Adresse email invalide.", "status": "invalid_email"}

    try:
        has_html = bool(body_html and body_html.strip())
        has_attachments = bool(attachments)

        from_name = sender.get("name", "")
        from_email = sender.get("email", "")

        # Images collées dans l'éditeur (data:URI) -> pièces "inline" référencées par cid:
        inline_images = []
        if has_html:
            body_html, inline_images = _extract_inline_images(body_html)

        # Corps : plain + html (alternative), éventuellement avec images inline (related)
        alt = MIMEMultipart("alternative")
        alt.attach(MIMEText(body_text or "", "plain", "utf-8"))
        if has_html:
            alt.attach(MIMEText(body_html, "html", "utf-8"))

        body_part = alt
        if inline_images:
            related = MIMEMultipart("related")
            related.attach(alt)
            for cid, subtype, data in inline_images:
                img = MIMEImage(data, _subtype=subtype)
                img.add_header("Content-ID", f"<{cid}>")
                img.add_header("Content-Disposition", "inline", filename=f"{cid}.{subtype}")
                related.attach(img)
            body_part = related

        # Pièces jointes (n'importe quel type : image, PDF, vidéo, archive, ...)
        attach_parts = []
        for filepath in (attachments or []):
            path = Path(filepath)
            if not path.is_file():
                return {"ok": False, "message": f"Pièce jointe introuvable : {path.name}", "status": "error", "retry": "stop"}
            attach_parts.append(_build_attachment_part(path))

        if attach_parts:
            msg = MIMEMultipart("mixed")
            msg.attach(body_part)
            for part in attach_parts:
                msg.attach(part)
        else:
            msg = body_part

        msg["From"] = formataddr((from_name, from_email))
        msg["To"] = to_email
        msg["Subject"] = subject
        msg["Date"] = formatdate(localtime=True)
        domain = from_email.split("@")[-1] if "@" in from_email else None
        msg["Message-ID"] = message_id or make_msgid(domain=domain)
        for key, value in (headers or {}).items():
            msg[key] = value

    except Exception as e:
        return {"ok": False, "message": f"Message impossible à préparer : {e}", "status": "error"}

    # Phase 1 : connexion (rien n'est encore parti, un nouvel essai est sans risque)
    try:
        conn = _build_connection(sender)
    except smtplib.SMTPAuthenticationError as e:
        if 400 <= e.smtp_code < 500:
            return _failure(e.smtp_code, e.smtp_error)
        return {"ok": False, "message": "Authentification SMTP refusée.", "status": "auth_error"}
    except ssl.SSLError as e:
        return {"ok": False, "message": f"Erreur TLS : {e}", "status": "error", "retry": "sender"}
    except smtplib.SMTPResponseException as e:
        return {**_failure(e.smtp_code, e.smtp_error), "retry": "sender"}
    except (smtplib.SMTPException, OSError) as e:
        return {"ok": False, "message": f"Serveur injoignable : {e}", "status": "error", "retry": "sender"}

    # Phase 2 : envoi
    try:
        rejected = conn.sendmail(from_email, to_email, msg.as_string())
        if rejected:
            code, text = next(iter(rejected.values()))
            return _failure(code, text, "rejected")
        return {"ok": True, "message": "Accepté par le serveur SMTP.", "status": "accepted",
                "message_id": msg["Message-ID"]}
    except smtplib.SMTPRecipientsRefused as e:
        code, text = next(iter(e.recipients.values()), (550, b""))
        return _failure(code, text, "rejected")
    except smtplib.SMTPResponseException as e:      # expéditeur ou contenu refusé
        return _failure(e.smtp_code, e.smtp_error)
    except (smtplib.SMTPServerDisconnected, OSError) as e:
        return {"ok": False, "status": "error", "retry": "uncertain",
                "message": f"Connexion coupée pendant l'envoi, arrivée incertaine : {e}"}
    except Exception as e:
        return {"ok": False, "message": f"Erreur inattendue : {e}", "status": "error"}
    finally:
        try:
            conn.quit()     # une erreur ici ne change rien : le message est déjà traité
        except Exception:
            pass


_LIMIT_WORDS = re.compile(r"rate.?limit|quota exceeded|sending (limit|quota)|limit exceeded|too many (messages|emails|connections)|newly registered", re.I)
_POLICY_WORDS = re.compile(r"spam|policy|blocked|blacklist|blocklist|reputation|spf|dkim|dmarc|full|quota", re.I)
_NO_ADDRESS = re.compile(r"\b5\.1\.(1|2|3|6|10)\b")
_NO_ADDRESS_WORDS = re.compile(r"user unknown|unknown user|no such user|no such (recipient|mailbox)|(user|mailbox|address|recipient) (does not|doesn.t) exist|invalid recipient|recipient not found|user not found", re.I)


def nonexistent_address(code: int, text: str) -> bool:
    """True seulement si le serveur affirme, de façon définitive, que l'adresse n'existe pas."""
    if code and not 500 <= code < 600:
        return False
    if _POLICY_WORDS.search(text):
        return False
    return bool(_NO_ADDRESS.search(text) or _NO_ADDRESS_WORDS.search(text))


def _failure(code: int, text, status: str = "error") -> dict:
    text = text.decode("utf-8", "replace") if isinstance(text, bytes) else str(text)
    out = {"ok": False, "status": status, "message": f"Refus du serveur ({code}) : {text}"}
    if _LIMIT_WORDS.search(text):
        out["retry"] = "sender"
    elif 400 <= code < 500:
        out["retry"] = "message"
    elif nonexistent_address(code, text):
        out["bad_address"] = f"Adresse inexistante ({code})"
    return out
