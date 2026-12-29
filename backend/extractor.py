"""
Moteur de scraping / extraction d'adresses e-mail.
- Thread séparé (même pattern que campaign_runner)
- Profils de vitesse : prudent / normal / rapide
- Détection automatique des dépendances manquantes
- Scraping HTML statique (requests + BeautifulSoup4)
"""
import threading
import time
import uuid
import re
from datetime import datetime
from typing import Optional
from urllib.parse import urljoin, urlparse

from backend import extraction_store
from backend.email_validator import extract_emails_from_html, check_mx

# ─── Vérification des dépendances au démarrage ─────────────────────────────

def check_dependencies() -> dict:
    """
    Vérifie la présence des bibliothèques nécessaires.
    Retourne un dict {lib: True/False}.
    """
    result = {}
    for lib in ['requests', 'bs4', 'lxml', 'dns']:
        try:
            __import__(lib)
            result[lib] = True
        except ImportError:
            result[lib] = False
    return result


def get_missing_deps() -> list:
    """Retourne la liste des dépendances manquantes avec leur nom pip."""
    mapping = {
        'requests': 'requests',
        'bs4':      'beautifulsoup4',
        'lxml':     'lxml',
        'dns':      'dnspython',
    }
    deps = check_dependencies()
    return [mapping[k] for k, ok in deps.items() if not ok]


# ─── Profils de vitesse ──────────────────────────────────────────────────────

SPEED_PROFILES = {
    'prudent': {'delay': 4.0, 'timeout': 15, 'mx': True},
    'normal':  {'delay': 1.5, 'timeout': 10, 'mx': False},
    'rapide':  {'delay': 0.4, 'timeout':  6, 'mx': False},
}

# ─── État global (même pattern que campaign_runner) ─────────────────────────

_state = {
    "running": False,
    "session_id": None,
    "pages_total": 0,
    "pages_done": 0,
    "emails_found": 0,
    "current_url": "",
    "log": [],
    "started_at": None,
    "finished_at": None,
    "error": None,
}
_lock = threading.Lock()
_thread: Optional[threading.Thread] = None
_stop_event = threading.Event()


def get_state() -> dict:
    with _lock:
        return dict(_state)


def _add_log(entry: dict):
    with _lock:
        _state["log"].append(entry)
        if len(_state["log"]) > 200:
            _state["log"] = _state["log"][-200:]


def _update_state(**kwargs):
    with _lock:
        _state.update(kwargs)


def stop_extraction():
    _stop_event.set()


def is_running() -> bool:
    with _lock:
        return _state["running"]


# ─── Récupération d'une page ─────────────────────────────────────────────────

_HEADERS = {
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:125.0) Gecko/20100101 Firefox/125.0',
    'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
    'Accept-Language': 'fr-FR,fr;q=0.9,en-US;q=0.5',
    'Accept-Encoding': 'gzip, deflate, br',
    'DNT': '1',
    'Connection': 'keep-alive',
}


def _fetch_page(url: str, timeout: int, session) -> Optional[str]:
    """Télécharge une page HTML. Retourne le contenu ou None."""
    try:
        resp = session.get(url, headers=_HEADERS, timeout=timeout, allow_redirects=True)
        if resp.status_code == 200:
            resp.encoding = resp.apparent_encoding or 'utf-8'
            return resp.text
        elif resp.status_code in (403, 429):
            _add_log({"type": "warning",
                      "message": f"⊘ {url} — Accès refusé ({resp.status_code}), ignoré.",
                      "time": datetime.now().strftime("%H:%M:%S")})
            return None
        elif resp.status_code == 404:
            return None
        else:
            _add_log({"type": "warning",
                      "message": f"⚠ {url} — HTTP {resp.status_code}",
                      "time": datetime.now().strftime("%H:%M:%S")})
            return None
    except Exception as e:
        msg = str(e)
        if 'timeout' in msg.lower() or 'timed out' in msg.lower():
            _add_log({"type": "warning",
                      "message": f"⏱ {url} — Délai dépassé, ignoré.",
                      "time": datetime.now().strftime("%H:%M:%S")})
        else:
            _add_log({"type": "error",
                      "message": f"✗ {url} — {msg[:120]}",
                      "time": datetime.now().strftime("%H:%M:%S")})
        return None


# ─── Découverte de liens internes ────────────────────────────────────────────

def _discover_links(html: str, base_url: str, base_domain: str, max_links: int = 30) -> list:
    """Extrait les liens internes d'une page HTML."""
    try:
        from bs4 import BeautifulSoup
        soup = BeautifulSoup(html, 'lxml')
        links = set()
        for tag in soup.find_all('a', href=True):
            href = tag['href'].strip()
            if not href or href.startswith(('#', 'javascript:', 'mailto:', 'tel:')):
                continue
            full = urljoin(base_url, href).split('#')[0].split('?')[0]
            parsed = urlparse(full)
            if parsed.netloc == base_domain or parsed.netloc == f"www.{base_domain}" or f"www.{parsed.netloc}" == base_domain:
                if parsed.scheme in ('http', 'https'):
                    links.add(full)
            if len(links) >= max_links:
                break
        return list(links)
    except Exception:
        return []


# ─── Moteur principal ────────────────────────────────────────────────────────

def start_extraction(
    urls: list,
    profile: str = 'normal',
    min_confidence: int = 40,
    crawl: bool = False,
    max_pages_per_site: int = 10,
    verify_mx: bool = False,
    session_name: str = None,
) -> dict:
    """
    Lance l'extraction dans un thread.
    urls            : liste d'URLs à scraper
    profile         : 'prudent' | 'normal' | 'rapide'
    min_confidence  : score minimum pour enregistrer un email
    crawl           : si True, suit les liens internes
    max_pages_per_site : limite de pages par domaine (si crawl=True)
    verify_mx       : si True, vérifie les enregistrements MX
    """
    global _thread

    if is_running():
        return {"ok": False, "message": "Une extraction est déjà en cours."}

    # Vérification des dépendances
    missing = get_missing_deps()
    if 'requests' in missing or 'beautifulsoup4' in missing:
        return {
            "ok": False,
            "message": f"Bibliothèques manquantes : {', '.join(missing)}. Installez-les via le bouton ci-dessous.",
            "missing_deps": missing,
        }

    cfg = SPEED_PROFILES.get(profile, SPEED_PROFILES['normal'])
    delay = cfg['delay']
    timeout = cfg['timeout']
    do_mx = verify_mx or cfg.get('mx', False)

    session_id = str(uuid.uuid4())
    name = session_name or f"Extraction {datetime.now().strftime('%d/%m/%Y %H:%M')}"

    # Construire la liste complète des pages à visiter
    pages_to_visit = []
    for url in urls:
        url = url.strip()
        if not url:
            continue
        if not url.startswith(('http://', 'https://')):
            url = 'https://' + url
        pages_to_visit.append(url)

    total = len(pages_to_visit)
    extraction_store.init_db()
    extraction_store.create_session(session_id, name, pages_to_visit)

    _stop_event.clear()
    _update_state(
        running=True,
        session_id=session_id,
        pages_total=total,
        pages_done=0,
        emails_found=0,
        current_url="",
        log=[],
        started_at=datetime.now().isoformat(),
        finished_at=None,
        error=None,
    )

    _add_log({"type": "info",
              "message": f"▶ Extraction démarrée — {total} URL(s) — profil : {profile}",
              "time": datetime.now().strftime("%H:%M:%S")})
    if do_mx:
        _add_log({"type": "info", "message": "🔍 Vérification MX activée.",
                  "time": datetime.now().strftime("%H:%M:%S")})

    def run():
        import requests as req
        from bs4 import BeautifulSoup

        http_session = req.Session()
        emails_found = 0
        pages_done = 0

        # File de pages à visiter (avec crawl optionnel)
        queue = list(pages_to_visit)
        visited = set()
        # domaine -> nombre de pages visitées
        domain_count = {}

        while queue and not _stop_event.is_set():
            url = queue.pop(0)
            if url in visited:
                continue
            visited.add(url)

            parsed = urlparse(url)
            base_domain = parsed.netloc.removeprefix('www.')
            domain_count[base_domain] = domain_count.get(base_domain, 0) + 1

            _update_state(current_url=url)
            _add_log({"type": "info",
                      "message": f"→ {url}",
                      "time": datetime.now().strftime("%H:%M:%S")})

            html = _fetch_page(url, timeout, http_session)
            pages_done += 1
            _update_state(pages_done=pages_done)
            extraction_store.update_session(session_id, pages_done=pages_done)

            if html:
                found = extract_emails_from_html(html, url)
                new_count = 0
                for item in found:
                    if item['confidence'] < min_confidence:
                        continue
                    mx = None
                    if do_mx:
                        domain = item['email'].split('@')[1]
                        mx_result = check_mx(domain)
                        mx = 1 if mx_result is True else (0 if mx_result is False else None)
                        if mx == 0:
                            continue  # domaine sans MX → rejet
                    is_new = extraction_store.add_email(
                        session_id, item['email'], url,
                        item.get('context', ''), item['confidence'], mx
                    )
                    if is_new:
                        new_count += 1
                        emails_found += 1

                if new_count > 0:
                    _add_log({"type": "success",
                              "message": f"✓ {new_count} email(s) trouvé(s) sur {url}",
                              "time": datetime.now().strftime("%H:%M:%S")})
                else:
                    _add_log({"type": "muted",
                              "message": f"○ Aucun email valide sur {url}",
                              "time": datetime.now().strftime("%H:%M:%S")})

                _update_state(emails_found=emails_found)
                extraction_store.update_session(session_id, emails_found=emails_found)

                # Crawl : ajout des liens internes si quota non atteint
                if crawl and domain_count.get(base_domain, 0) < max_pages_per_site:
                    new_links = _discover_links(html, url, base_domain, max_links=20)
                    for lnk in new_links:
                        if lnk not in visited and lnk not in queue:
                            queue.append(lnk)
                    # Mettre à jour le total affiché
                    new_total = pages_done + len([u for u in queue if u not in visited])
                    _update_state(pages_total=new_total)

            # Délai entre requêtes
            if queue and not _stop_event.is_set():
                waited = 0
                while waited < delay and not _stop_event.is_set():
                    time.sleep(min(0.5, delay - waited))
                    waited += 0.5

        # Fin
        final_status = "stopped" if _stop_event.is_set() else "completed"
        extraction_store.update_session(
            session_id,
            status=final_status,
            finished_at=datetime.now().isoformat(),
            emails_valid=emails_found,
        )
        _update_state(running=False, finished_at=datetime.now().isoformat())
        _add_log({"type": "info",
                  "message": f"{'⏹ Extraction interrompue' if _stop_event.is_set() else '✅ Extraction terminée'} — {emails_found} email(s) collecté(s).",
                  "time": datetime.now().strftime("%H:%M:%S")})

    _thread = threading.Thread(target=run, daemon=True)
    _thread.start()

    return {"ok": True, "session_id": session_id,
            "message": f"Extraction lancée — {total} URL(s) à traiter."}
