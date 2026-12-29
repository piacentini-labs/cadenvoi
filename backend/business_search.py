#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
================================================================================
  Pli Volant - Recherche B2B par secteur + ville
--------------------------------------------------------------------------------
  Deux moteurs combines :

  1) OpenStreetMap Overpass API (gratuit, sans cle, donnees structurees)
     - Excellente couverture Belgique / France / Europe
     - Retourne : nom, adresse, ville, code postal, telephone, site web

  2) Bing Web search (fallback quand OSM est pauvre pour un secteur)
     - Trouve les sites web des entreprises via recherche
     - Sans cle API, tolerant aux requetes automatisees

  Pour chaque business trouve :
     - On visite son site web
     - On y extrait les emails (mailto + regex sur pages contact)
     - On combine tout dans un CSV/JSON exportable
================================================================================
"""
from __future__ import annotations
import re
import time
import json
import urllib.parse
import unicodedata
from typing import Optional
from dataclasses import dataclass, asdict, field

import requests
from bs4 import BeautifulSoup

from backend import VERSION


def _log(msg: str):
    """Log dans le terminal pour debug."""
    print(f"[B2B] {msg}", flush=True)


def _normalize(text: str) -> str:
    """Supprime les accents et met en minuscules pour matching souple."""
    nfkd = unicodedata.normalize("NFKD", text.lower().strip())
    return "".join(c for c in nfkd if not unicodedata.combining(c))


# Headers HTTP realistes
_BROWSER_UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
               "AppleWebKit/537.36 (KHTML, like Gecko) "
               "Chrome/125.0.0.0 Safari/537.36")


# =============================================================================
#  Mapping secteur (francais) -> tags OSM
# =============================================================================
SECTOR_TO_OSM_TAGS: dict[str, list[tuple[str, str]]] = {
    # Batiment / renovation
    "plombier":          [("craft", "plumber")],
    "electricien":       [("craft", "electrician")],
    "chauffagiste":      [("craft", "hvac"), ("craft", "plumber")],
    "menuisier":         [("craft", "carpenter")],
    "peintre":           [("craft", "painter")],
    "macon":             [("craft", "stonemason"), ("craft", "bricklayer")],
    "couvreur":          [("craft", "roofer")],
    "carreleur":         [("craft", "tiler")],
    "serrurier":         [("craft", "locksmith")],
    "jardinier":         [("craft", "gardener"), ("shop", "garden_centre")],
    "carrossier":        [("shop", "car_repair"), ("craft", "car_repair")],
    "garagiste":         [("shop", "car_repair")],
    "charpentier":       [("craft", "carpenter")],
    "vitrier":           [("craft", "glaziery"), ("shop", "glaziery")],
    "demenageur":        [("office", "moving_company")],

    # Commerces / services
    "boulanger":         [("shop", "bakery")],
    "boucher":           [("shop", "butcher")],
    "coiffeur":          [("shop", "hairdresser")],
    "esthetique":        [("shop", "beauty")],
    "fleuriste":         [("shop", "florist")],
    "pharmacie":         [("amenity", "pharmacy")],
    "opticien":          [("shop", "optician")],
    "restaurant":        [("amenity", "restaurant")],
    "bar":               [("amenity", "bar"), ("amenity", "pub")],
    "cafe":              [("amenity", "cafe")],
    "hotel":             [("tourism", "hotel")],
    "immobilier":        [("office", "estate_agent")],
    "photographe":       [("craft", "photographer")],
    "traiteur":          [("shop", "deli"), ("amenity", "fast_food")],
    "pressing":          [("shop", "dry_cleaning")],
    "garage":            [("shop", "car_repair")],
    "taxi":              [("amenity", "taxi")],
    "supermarche":       [("shop", "supermarket")],

    # Services pro
    "avocat":            [("office", "lawyer")],
    "notaire":           [("office", "notary")],
    "comptable":         [("office", "accountant")],
    "architecte":        [("office", "architect")],
    "assurance":         [("office", "insurance")],
    "banque":            [("amenity", "bank")],
    "medecin":           [("amenity", "doctors")],
    "dentiste":          [("amenity", "dentist")],
    "veterinaire":       [("amenity", "veterinary")],
    "kine":              [("healthcare", "physiotherapist")],
    "psychologue":       [("healthcare", "psychotherapist")],
}

# Index normalise (sans accents) pour matching souple
_SECTOR_NORM: dict[str, str] = {_normalize(k): k for k in SECTOR_TO_OSM_TAGS}


def _find_sector_tags(sector_input: str) -> list[tuple[str, str]] | None:
    """Trouve les tags OSM pour un secteur, tolerant sur les accents."""
    norm = _normalize(sector_input)
    # Match exact normalise
    if norm in _SECTOR_NORM:
        return SECTOR_TO_OSM_TAGS[_SECTOR_NORM[norm]]
    # Match partiel (debut)
    for k in _SECTOR_NORM:
        if k.startswith(norm) or norm.startswith(k):
            return SECTOR_TO_OSM_TAGS[_SECTOR_NORM[k]]
    return None


# =============================================================================
#  Structure d'un lead B2B
# =============================================================================
@dataclass
class Lead:
    name: str = ""
    address: str = ""
    postal_code: str = ""
    city: str = ""
    country: str = ""
    phone: str = ""
    website: str = ""
    emails: list[str] = field(default_factory=list)
    source: str = ""             # "osm" ou "web"
    osm_id: Optional[str] = None

    def to_dict(self):
        return asdict(self)


# =============================================================================
#  1) Recherche OSM via Overpass API
# =============================================================================
OVERPASS_ENDPOINTS = [
    "https://overpass-api.de/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
    "https://maps.mail.ru/osm/tools/overpass/api/interpreter",
    "https://overpass.private.coffee/api/interpreter",
]


def _build_overpass_query(tags: list[tuple[str, str]], city: str,
                          country: str, radius_km: int = 15) -> str:
    """Construit une requete Overpass QL pour trouver les commerces
    correspondant aux tags dans un rayon autour de la ville."""
    tag_filters = "\n".join(
        f'  node["{k}"="{v}"]({{{{bbox}}}});\n'
        f'  way["{k}"="{v}"]({{{{bbox}}}});\n'
        f'  relation["{k}"="{v}"]({{{{bbox}}}});'
        for k, v in tags
    )
    return f"""[out:json][timeout:30];
(
{tag_filters}
);
out center tags;
"""


def get_city_bbox(city: str, country: str, postal_code: str = "",
                  province: str = "") -> Optional[tuple[float, float, float, float]]:
    """Retourne (south, west, north, east) pour la ville via Nominatim.
    Accepte optionnellement un code postal et/ou province pour affiner."""
    parts = []
    if postal_code:
        parts.append(postal_code)
    if city:
        parts.append(city)
    if province:
        parts.append(province)
    parts.append(country)
    query = ", ".join(parts)

    _log(f"Nominatim: recherche '{query}'...")
    try:
        r = requests.get(
            "https://nominatim.openstreetmap.org/search",
            params={"q": query, "format": "json", "limit": 1},
            headers={"User-Agent": f"Pli-Volant/{VERSION} (+https://github.com/piacentini-labs/pli-volant)"},
            timeout=10
        )
        r.raise_for_status()
        data = r.json()
        if not data:
            _log(f"Nominatim: aucun resultat pour '{query}'")
            if postal_code:
                _log("Nominatim: nouvel essai sans code postal...")
                return get_city_bbox(city, country, province=province)
            if city and province:
                _log("Nominatim: nouvel essai sans province...")
                return get_city_bbox(city, country)
            raise RuntimeError(f"Aucune localité trouvée pour '{query}'")
        bb = data[0]["boundingbox"]
        display = data[0].get("display_name", "?")
        bbox = (float(bb[0]), float(bb[2]), float(bb[1]), float(bb[3]))
        _log(f"Nominatim OK: '{display}' -> bbox={bbox}")
        return bbox
    except requests.exceptions.RequestException as e:
        raise RuntimeError(f"Nominatim inaccessible: {e}")
    except (KeyError, IndexError, ValueError) as e:
        raise RuntimeError(f"Réponse Nominatim invalide pour '{query}': {e}")


def search_osm(sector: str, city: str, country: str = "Belgium",
               max_results: int = 100, postal_code: str = "",
               province: str = "") -> list[Lead]:
    """Cherche des businesses OSM correspondant au secteur dans la ville."""
    tags = _find_sector_tags(sector)
    if not tags:
        _log(f"Secteur '{sector}' non reconnu dans les tags OSM")
        return []

    _log(f"Tags OSM pour '{sector}': {tags}")

    bbox = get_city_bbox(city, country, postal_code=postal_code,
                         province=province)
    if not bbox:
        _log("Pas de bbox -> abandon recherche OSM")
        return []
    south, west, north, east = bbox
    bbox_str = f"{south},{west},{north},{east}"

    query = _build_overpass_query(tags, city, country).replace("{{bbox}}", bbox_str)
    _log(f"Overpass: requete pour {tags} dans bbox {bbox_str}")

    # Headers requis par certains miroirs Overpass
    headers = {
        "User-Agent": f"Pli-Volant/{VERSION} (+https://github.com/piacentini-labs/pli-volant)",
        "Accept": "*/*",
        "Content-Type": "application/x-www-form-urlencoded",
    }

    last_err = None
    r = None
    for endpoint in OVERPASS_ENDPOINTS:
        try:
            _log(f"Overpass: essai {endpoint}...")
            r = requests.post(endpoint, data={"data": query},
                              headers=headers, timeout=30)
            if r.status_code == 200:
                _log(f"Overpass: reponse OK ({len(r.text)} chars)")
                break
            last_err = f"HTTP {r.status_code}"
            _log(f"Overpass: echec {endpoint} -> {last_err}")
            r = None
        except Exception as e:
            last_err = str(e)
            _log(f"Overpass: exception {endpoint} -> {last_err}")
            r = None
            continue

    if r is None:
        raise RuntimeError(f"Overpass API injoignable ({last_err})")

    try:
        data = r.json()
    except Exception as e:
        raise RuntimeError(f"Réponse Overpass invalide: {e}")

    elements = data.get("elements", [])
    _log(f"Overpass: {len(elements)} elements bruts trouves")

    leads: list[Lead] = []
    seen = set()
    for el in elements[:max_results]:
        t = el.get("tags", {})
        name = t.get("name") or t.get("brand") or t.get("operator") or ""
        if not name or name in seen:
            continue
        seen.add(name)
        lead = Lead(
            name=name,
            address=" ".join(filter(None, [
                t.get("addr:housenumber", ""),
                t.get("addr:street", ""),
            ])).strip(),
            postal_code=t.get("addr:postcode", ""),
            city=t.get("addr:city", city),
            country=country,
            phone=t.get("phone") or t.get("contact:phone", ""),
            website=t.get("website") or t.get("contact:website", ""),
            source="osm",
            osm_id=f"{el.get('type', '?')}/{el.get('id', '?')}",
        )
        if t.get("email") or t.get("contact:email"):
            lead.emails = [t.get("email") or t.get("contact:email")]
        leads.append(lead)

    _log(f"OSM: {len(leads)} leads uniques apres filtrage")
    return leads


# =============================================================================
#  2) Recherche web via Bing (remplacement DDG qui bloque les bots)
# =============================================================================
def search_web(sector: str, city: str, country: str = "Belgium",
               max_results: int = 20) -> list[Lead]:
    """Recherche web des sites d'entreprises via Bing."""
    query = f"{sector} {city} {country} site contact"
    _log(f"Bing: recherche '{query}'...")

    session = requests.Session()
    session.headers.update({
        "User-Agent": _BROWSER_UA,
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "fr-BE,fr;q=0.9,en;q=0.5",
        "Accept-Encoding": "gzip, deflate",
        "DNT": "1",
    })

    leads: list[Lead] = []
    seen_domains = set()

    # Bing - premiere source
    try:
        r = session.get("https://www.bing.com/search",
                        params={"q": query, "count": "30"}, timeout=15)
        _log(f"Bing: reponse HTTP {r.status_code}, {len(r.text)} chars")
        if r.ok:
            soup = BeautifulSoup(r.text, "html.parser")
            # Bing utilise <li class="b_algo"> pour les resultats
            for li in soup.select("li.b_algo"):
                a = li.select_one("h2 a")
                if not a:
                    continue
                url = a.get("href", "")
                if not url.startswith(("http://", "https://")):
                    continue
                if any(x in url.lower() for x in (
                    "pagesjaunes", "google.", "facebook.", "linkedin.",
                    "yelp.", "tripadvisor.", "wikipedia.", "youtube.",
                    "bing.", "microsoft.", "instagram.", "tiktok."
                )):
                    continue
                try:
                    domain = urllib.parse.urlparse(url).netloc.lower()
                    if domain in seen_domains:
                        continue
                    seen_domains.add(domain)
                except Exception:
                    continue
                title = a.get_text(strip=True) or domain
                leads.append(Lead(
                    name=title[:100], website=url,
                    city=city, country=country, source="web"
                ))
                if len(leads) >= max_results:
                    break
            _log(f"Bing: {len(leads)} leads trouves")
    except Exception as e:
        _log(f"Bing: ERREUR -> {e}")

    # DDG lite en fallback si Bing a echoue
    if not leads:
        _log("DDG lite en fallback...")
        try:
            r = session.get("https://lite.duckduckgo.com/lite/",
                            params={"q": query}, timeout=15)
            _log(f"DDG lite: HTTP {r.status_code}, {len(r.text)} chars")
            if r.ok:
                soup = BeautifulSoup(r.text, "html.parser")
                for a in soup.find_all("a", class_="result-link"):
                    url = a.get("href", "")
                    if not url.startswith(("http://", "https://")):
                        continue
                    if any(x in url.lower() for x in (
                        "pagesjaunes", "google.", "facebook.", "linkedin.",
                        "yelp.", "tripadvisor.", "wikipedia.", "youtube."
                    )):
                        continue
                    try:
                        domain = urllib.parse.urlparse(url).netloc.lower()
                        if domain in seen_domains:
                            continue
                        seen_domains.add(domain)
                    except Exception:
                        continue
                    title = a.get_text(strip=True) or domain
                    leads.append(Lead(
                        name=title[:100], website=url,
                        city=city, country=country, source="web"
                    ))
                    if len(leads) >= max_results:
                        break
                _log(f"DDG lite: {len(leads)} leads trouves")
        except Exception as e:
            _log(f"DDG lite: ERREUR -> {e}")

    # Google en dernier recours
    if not leads:
        _log("Google en dernier recours...")
        try:
            r = session.get("https://www.google.com/search",
                            params={"q": query, "num": "20", "hl": "fr"},
                            timeout=15)
            _log(f"Google: HTTP {r.status_code}, {len(r.text)} chars")
            if r.ok:
                soup = BeautifulSoup(r.text, "html.parser")
                for a in soup.find_all("a", href=True):
                    href = a["href"]
                    # Google wraps URLs in /url?q=...
                    m = re.search(r"/url\?q=([^&]+)", href)
                    if m:
                        url = urllib.parse.unquote(m.group(1))
                    elif href.startswith(("http://", "https://")) and "google." not in href:
                        url = href
                    else:
                        continue
                    if not url.startswith(("http://", "https://")):
                        continue
                    if any(x in url.lower() for x in (
                        "pagesjaunes", "google.", "facebook.", "linkedin.",
                        "yelp.", "tripadvisor.", "wikipedia.", "youtube.",
                        "instagram.", "tiktok."
                    )):
                        continue
                    try:
                        domain = urllib.parse.urlparse(url).netloc.lower()
                        if domain in seen_domains:
                            continue
                        seen_domains.add(domain)
                    except Exception:
                        continue
                    title = a.get_text(strip=True) or domain
                    if len(title) < 3:
                        continue
                    leads.append(Lead(
                        name=title[:100], website=url,
                        city=city, country=country, source="web"
                    ))
                    if len(leads) >= max_results:
                        break
                _log(f"Google: {len(leads)} leads trouves")
        except Exception as e:
            _log(f"Google: ERREUR -> {e}")

    _log(f"Recherche web total: {len(leads)} leads")
    return leads


# =============================================================================
#  3) Enrichissement : visiter chaque site pour trouver les emails
# =============================================================================
EMAIL_REGEX = re.compile(
    r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}"
)

CONTACT_HINTS = ["contact", "nous-contacter", "about", "a-propos", "impressum", "mentions"]


def _extract_emails_from_html(html: str, domain: str) -> set[str]:
    emails = set()
    for m in re.finditer(r"mailto:([^\s\"'>?]+)", html, re.I):
        emails.add(m.group(1).lower())
    for m in EMAIL_REGEX.finditer(html):
        em = m.group(0).lower()
        if any(bad in em for bad in ("example.com", "@sentry", "@wixpress",
                                       "@2x.png", ".png@", ".jpg@")):
            continue
        emails.add(em)
    return emails


def enrich_lead_with_emails(lead: Lead, timeout: int = 8,
                            max_pages: int = 3) -> Lead:
    """Visite le site du lead et extrait les emails."""
    if not lead.website or lead.emails:
        return lead
    try:
        base = lead.website if lead.website.startswith("http") else f"https://{lead.website}"
        parsed = urllib.parse.urlparse(base)
        domain = parsed.netloc.lower()

        headers = {"User-Agent": _BROWSER_UA}
        found = set()

        try:
            r = requests.get(base, headers=headers, timeout=timeout, verify=False)
            if r.ok:
                found |= _extract_emails_from_html(r.text, domain)
                soup = BeautifulSoup(r.text, "html.parser")
                contact_urls = set()
                for a in soup.find_all("a", href=True):
                    href = a["href"].lower()
                    if any(h in href for h in CONTACT_HINTS):
                        full = urllib.parse.urljoin(base, a["href"])
                        if urllib.parse.urlparse(full).netloc == domain:
                            contact_urls.add(full)
                for curl in list(contact_urls)[:max_pages]:
                    try:
                        rr = requests.get(curl, headers=headers,
                                          timeout=timeout, verify=False)
                        if rr.ok:
                            found |= _extract_emails_from_html(rr.text, domain)
                    except Exception:
                        continue
        except Exception:
            pass

        lead.emails = sorted(found)[:10]
    except Exception:
        pass
    return lead


# =============================================================================
#  4) API publique
# =============================================================================
def search_businesses(sector: str, city: str, country: str = "Belgium",
                      max_results: int = 50,
                      enrich_emails: bool = True,
                      postal_code: str = "",
                      province: str = "",
                      progress_callback=None) -> list[dict]:
    """Point d'entree principal."""
    def emit(cur, tot, msg):
        if progress_callback:
            try: progress_callback(cur, tot, msg)
            except Exception: pass

    _log(f"=== DEBUT RECHERCHE: sector='{sector}', city='{city}', "
         f"country='{country}', postal_code='{postal_code}', "
         f"province='{province}', max={max_results} ===")

    geo_label = city or province or country
    if postal_code:
        geo_label = f"{postal_code} {geo_label}".strip()

    has_osm_tags = _find_sector_tags(sector) is not None
    _log(f"Secteur '{sector}' -> tags OSM: {has_osm_tags}")

    leads: list[Lead] = []
    osm_error = ""

    if has_osm_tags:
        emit(0, 100, f"Recherche OSM pour '{sector}' a {geo_label}...")
        try:
            leads = search_osm(sector, city, country, max_results,
                               postal_code=postal_code, province=province)
        except RuntimeError as e:
            osm_error = str(e)
            _log(f"OSM RuntimeError: {e}")
            emit(10, 100, f"OSM indisponible — recherche web...")
    else:
        emit(0, 100, f"Secteur libre '{sector}' — recherche web directe...")

    _log(f"Apres OSM: {len(leads)} leads")

    # Complement web si OSM est pauvre ou inexistant
    if len(leads) < max(5, max_results // 3):
        reason = "Recherche web en cours..."
        if has_osm_tags and not leads:
            reason = "OSM insuffisant — recherche web..."
        elif has_osm_tags:
            reason = f"OSM: {len(leads)} — complement web..."
        emit(20, 100, reason)
        try:
            search_city = f"{postal_code} {city}".strip() if postal_code else city
            _log(f"Web fallback: search_city='{search_city}'")
            web_leads = search_web(sector, search_city, country,
                                   max_results=max_results)
        except Exception as e:
            web_leads = []
            _log(f"Web exception: {e}")
            emit(25, 100, f"Recherche web echouee: {e}")
        # Dedup par domaine
        known_domains = {urllib.parse.urlparse(l.website).netloc.lower()
                         for l in leads if l.website}
        for l in web_leads:
            if not l.website:
                continue
            d = urllib.parse.urlparse(l.website).netloc.lower()
            if d not in known_domains:
                leads.append(l)
                known_domains.add(d)
        leads = leads[:max_results]

    _log(f"Total leads apres OSM+Web: {len(leads)}")

    if not leads:
        emit(100, 100, f"Aucun resultat pour '{sector}' a {geo_label}."
             + (f" (OSM: {osm_error})" if osm_error else ""))
        return []

    emit(30, 100, f"{len(leads)} entreprises trouvees. Extraction des emails...")

    if enrich_emails:
        for i, lead in enumerate(leads):
            try:
                enrich_lead_with_emails(lead)
            except Exception:
                pass
            emit(30 + int(60 * (i + 1) / max(1, len(leads))), 100,
                 f"Emails {i+1}/{len(leads)} - {lead.name}")

    emit(100, 100, f"Termine. {len(leads)} entreprises, "
         f"{sum(1 for l in leads if l.emails)} avec email.")
    _log(f"=== FIN RECHERCHE: {len(leads)} leads ===")
    return [l.to_dict() for l in leads]


def list_supported_sectors() -> list[str]:
    """Retourne la liste des secteurs supportes (pour un dropdown UI)."""
    return sorted(SECTOR_TO_OSM_TAGS.keys())
