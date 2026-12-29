"""
Validation d'adresses e-mail avec score de confiance contextuel.
Niveau 1 : format RFC 5322 strict
Niveau 2 : score contextuel selon la position dans le HTML
Niveau 3 : vérification MX optionnelle (dnspython)
"""
import re
from typing import Optional

# Extensions de fichiers à rejeter (faux positifs courants dans le HTML/CSS)
_FAKE_EXTENSIONS = {
    'png','jpg','jpeg','gif','svg','webp','ico','bmp','tiff',
    'css','js','ts','jsx','tsx','min','map','woff','woff2','ttf','eot',
    'mp4','mp3','avi','mov','pdf','zip','tar','gz','exe','dmg',
    'xml','json','yaml','yml','csv','xls','xlsx','doc','docx',
}

# Préfixes locaux qui indiquent une adresse non humaine
_ROBOT_PREFIXES = {
    'noreply','no-reply','no_reply','donotreply','do-not-reply',
    'bounce','mailer-daemon','postmaster','abuse','spam','robot',
    'notification','notifications','alert','alerts','info@',
    'support@','helpdesk@','newsletter@','unsubscribe@',
}

# Regex RFC 5322 strict (sans lookaheads complexes pour la compat Python re)
_EMAIL_RE = re.compile(
    r"(?<![=/@'\"])([a-zA-Z0-9!#$%&'*+/=?^_`{|}~-]+"
    r"(?:\.[a-zA-Z0-9!#$%&'*+/=?^_`{|}~-]+)*"
    r"@"
    r"(?:[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?"
    r"(?:\.[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?)*"
    r"\.[a-zA-Z]{2,12}))"
)

# Regex pour détecter le contexte mailto:
_MAILTO_RE = re.compile(r'mailto:([^"\'>\s]+)', re.IGNORECASE)


def _is_fake_email(email: str) -> bool:
    """Retourne True si l'email ressemble à un asset ou robot."""
    local, domain = email.rsplit('@', 1)
    # Extension de fichier dans la partie locale
    if '.' in local:
        ext = local.rsplit('.', 1)[-1].lower()
        if ext in _FAKE_EXTENSIONS:
            return True
    # Extension de fichier dans le domaine (hors TLD normal)
    parts = domain.split('.')
    if len(parts) >= 2 and parts[-1].lower() in _FAKE_EXTENSIONS:
        return True
    # Longueur aberrante
    if len(local) > 64 or len(domain) > 253:
        return True
    return False


def _is_robot(email: str) -> bool:
    """Retourne True si l'email est clairement une adresse technique."""
    local = email.split('@')[0].lower()
    return any(local.startswith(p) or local == p.rstrip('@') for p in _ROBOT_PREFIXES)


def validate_format(email: str) -> bool:
    """Valide le format de l'email. Retourne True si valide."""
    email = email.strip()
    if not email or '@' not in email:
        return False
    if _is_fake_email(email):
        return False
    return bool(_EMAIL_RE.fullmatch(email))


def score_email(email: str, context: str = "", source_domain: str = "") -> int:
    """
    Calcule un score de confiance 0-100 pour un email trouvé dans un contexte HTML.
    context : texte brut environnant l'email dans le HTML (max 200 chars)
    source_domain : domaine du site scrappé
    """
    if not validate_format(email):
        return 0

    if _is_robot(email):
        return 5

    score = 50  # Base

    ctx_lower = context.lower()
    email_domain = email.split('@')[1].lower() if '@' in email else ''

    # Bonus : contexte fort
    if 'mailto:' in ctx_lower:
        score += 35
    if any(kw in ctx_lower for kw in ['contact', 'email', 'mail', 'e-mail', 'courriel']):
        score += 15
    if any(kw in ctx_lower for kw in ['<td', '<p ', '<span', '<li', '<div']):
        score += 10

    # Malus : contextes suspects
    if any(kw in ctx_lower for kw in ['src=', 'background:', 'url(', '<!--', 'style=']):
        score -= 35
    if 'href=' in ctx_lower and 'mailto:' not in ctx_lower:
        score -= 20

    # Malus : domaine identique au site source (souvent noreply/info)
    if source_domain and email_domain == source_domain.lower().lstrip('www.'):
        score -= 10

    # Robot léger (pas forcément à 5, mais pénalisé)
    if _is_robot(email):
        score -= 30

    return max(0, min(100, score))


def extract_emails_from_html(html: str, source_url: str = "") -> list:
    """
    Extrait les emails d'un document HTML avec leur score de confiance.
    Retourne une liste de dicts : {email, context, confidence}
    """
    from urllib.parse import urlparse
    source_domain = ""
    if source_url:
        try:
            source_domain = urlparse(source_url).netloc.lstrip('www.')
        except Exception:
            pass

    results = {}  # email -> meilleur score

    # Priorité 1 : liens mailto (score élevé garanti)
    for m in _MAILTO_RE.finditer(html):
        raw = m.group(1).split('?')[0].strip()
        if validate_format(raw) and not _is_robot(raw):
            email = raw.lower()
            ctx = html[max(0, m.start()-100):m.end()+100]
            sc = score_email(email, ctx, source_domain)
            sc = max(sc, 75)  # mailto = confiance minimale 75
            if email not in results or results[email]['confidence'] < sc:
                results[email] = {'email': email, 'context': 'mailto:', 'confidence': sc}

    # Priorité 2 : regex général sur le HTML
    for m in _EMAIL_RE.finditer(html):
        email = m.group(1).lower().strip()
        if not validate_format(email):
            continue
        ctx = html[max(0, m.start()-150):m.end()+150]
        sc = score_email(email, ctx, source_domain)
        if sc < 20:
            continue
        if email not in results or results[email]['confidence'] < sc:
            results[email] = {'email': email, 'context': ctx[:200], 'confidence': sc}

    return list(results.values())


def check_mx(domain: str, timeout: float = 3.0) -> Optional[bool]:
    """
    Vérifie l'existence d'un enregistrement MX.
    Retourne True (MX ok), False (pas de MX), None (erreur/timeout).
    """
    try:
        import dns.resolver
        resolver = dns.resolver.Resolver()
        resolver.lifetime = timeout
        answers = resolver.resolve(domain, 'MX')
        return len(answers) > 0
    except ImportError:
        return None  # dnspython non installé
    except Exception:
        return None
