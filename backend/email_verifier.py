#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
================================================================================
  Pli Volant — Module de vérification d'adresses email
--------------------------------------------------------------------------------
  Pipeline : Import → Vérification auto → Nettoyage → Export
  Vérifie :
    ✅ Syntaxe de l'adresse (RFC 5322)
    ✅ Domaine existant (DNS A/AAAA)
    ✅ Enregistrement MX
    ✅ Adresses temporaires / jetables
    ✅ Adresses manifestement invalides
    ⚠️ Vérification SMTP (RCPT TO) quand possible
    📊 Statut : Valide / Invalide / Risquée / Inconnue
    🧹 Suppression automatique des doublons
    📥 Export de la liste nettoyée
================================================================================
"""
from __future__ import annotations
import re
import csv
import io
import time
import socket
import smtplib
import hashlib
import threading
from dataclasses import dataclass, asdict, field
from typing import Optional

# ─────────────────────────────────────────
# Regex RFC 5322 simplifiée
# ─────────────────────────────────────────
_EMAIL_RE = re.compile(
    r"^[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,63}$"
)

# ─────────────────────────────────────────
# Domaines jetables / temporaires connus
# ─────────────────────────────────────────
DISPOSABLE_DOMAINS = {
    # Les plus courants (liste étendue)
    "10minutemail.com", "10minmail.com", "tempmail.com", "temp-mail.org",
    "throwaway.email", "guerrillamail.com", "guerrillamail.net",
    "guerrillamail.org", "guerrillamailblock.com", "grr.la",
    "guerrillamail.de", "sharklasers.com", "guerrillamail.info",
    "mailinator.com", "mailinator.net", "mailinator2.com",
    "maildrop.cc", "dispostable.com", "yopmail.com", "yopmail.fr",
    "yopmail.net", "cool.fr.nf", "jetable.fr.nf",
    "trashmail.com", "trashmail.me", "trashmail.net",
    "fakeinbox.com", "mailnesia.com", "mailcatch.com",
    "tempail.com", "tempr.email", "temp-mail.io",
    "mohmal.com", "discard.email", "discardmail.com",
    "discardmail.de", "emailondeck.com", "33mail.com",
    "maildrop.cc", "mailforspam.com", "mytemp.email",
    "throwaway.email", "getairmail.com",
    "getnada.com", "nada.email", "nada.ltd",
    "mailsac.com", "inboxbear.com", "mailnull.com",
    "tempinbox.com", "tmpmail.org", "tmpmail.net",
    "burnermail.io", "harakirimail.com", "spamgourmet.com",
    "mailexpire.com", "safetymail.info", "spamfree24.org",
    "trash-mail.com", "wegwerfmail.de", "wegwerfmail.net",
    "emailfake.com", "crazymailing.com", "armyspy.com",
    "dayrep.com", "einrot.com", "fleckens.hu",
    "gustr.com", "jourrapide.com", "rhyta.com",
    "superrito.com", "teleworm.us",
    "tempmailo.com", "tempmailaddress.com",
    "mintemail.com", "filzmail.com", "dodgit.com",
    "mailmetrash.com", "thankyou2010.com",
    "trashinbox.com", "trashymail.com",
    "antichef.com", "binkmail.com", "bobmail.info",
    "chammy.info", "devnullmail.com", "emailigo.de",
    "emailisvalid.com", "emailthe.net",
    "fakemailgenerator.com", "incognitomail.org",
    "mailblocks.com", "mailscrap.com",
    "rcpt.at", "reallymymail.com", "recode.me",
    "spamavert.com", "spamhereplease.com",
    "throwam.com", "tmail.ws", "tmails.net",
    "uggsrock.com", "veryrealemail.com",
    "mailkept.com", "emlpro.com", "emlhub.com",
    "meltmail.com", "sogetthis.com",
    "spaml.de", "trashmail.org", "trashmail.at",
    "objectmail.com", "proxymail.eu",
    "hidemail.de", "spamobjekt.de",
    "lhsdv.com", "anonbox.net",
    "bspamfree.org", "nomail.xl.cx",
    "rtrtr.com", "sharklasers.com",
    "pjjkp.com", "rmqkr.net",
    "gishpuppy.com", "chacuo.net",
    "027168.com", "bccto.me", "bobmail.info",
}

# Patterns d'adresses manifestement invalides
INVALID_LOCAL_PATTERNS = [
    r"^(test|spam|fake|nobody|null|void|xxx|asdf|qwerty|admin|root)$",
    r"^no[-_.]?reply$",
    r"^(postmaster|mailer[-_.]daemon|abuse)$",
    r"^\d+$",  # que des chiffres
]
_INVALID_LOCAL_RES = [re.compile(p, re.I) for p in INVALID_LOCAL_PATTERNS]


# ─────────────────────────────────────────
# Structure d'un résultat de vérification
# ─────────────────────────────────────────
@dataclass
class VerifyResult:
    email: str = ""
    status: str = "unknown"     # valide, invalide, risquee, inconnue
    reason: str = ""
    syntax_ok: bool = False
    domain_exists: bool = False
    mx_found: bool = False
    is_disposable: bool = False
    is_role_based: bool = False
    smtp_check: str = "skip"    # skip, ok, fail, timeout, error
    original_row: dict = field(default_factory=dict)

    def to_dict(self):
        d = asdict(self)
        d.pop("original_row", None)
        return d


# ─────────────────────────────────────────
# Fonctions de vérification unitaires
# ─────────────────────────────────────────

def check_syntax(email: str) -> bool:
    """Vérifie la syntaxe RFC 5322 basique."""
    email = email.strip().lower()
    if not email or len(email) > 254:
        return False
    if not _EMAIL_RE.match(email):
        return False
    local, domain = email.rsplit("@", 1)
    if len(local) > 64 or len(domain) > 253:
        return False
    if ".." in email:
        return False
    return True


def is_disposable(domain: str) -> bool:
    """Vérifie si le domaine est un service email jetable."""
    domain = domain.lower().strip()
    return domain in DISPOSABLE_DOMAINS


def is_obviously_invalid(local_part: str) -> bool:
    """Vérifie si la partie locale est manifestement invalide."""
    for regex in _INVALID_LOCAL_RES:
        if regex.match(local_part):
            return True
    return False


ROLE_PREFIXES = {
    "info", "contact", "support", "admin", "sales", "marketing",
    "webmaster", "hostmaster", "billing", "office", "team",
    "help", "service", "enquiries", "feedback",
}


def is_role_based(local_part: str) -> bool:
    """Vérifie si l'adresse est role-based (pas une personne)."""
    return local_part.lower() in ROLE_PREFIXES


def check_dns_domain(domain: str, timeout: float = 5.0) -> Optional[bool]:
    """True : le domaine existe. False : il n'existe pas. None : le DNS n'a pas répondu."""
    import dns.exception
    import dns.resolver
    try:
        resolver = dns.resolver.Resolver()
        resolver.lifetime = timeout
        for kind in ("A", "AAAA", "MX"):
            try:
                resolver.resolve(domain, kind)
                return True
            except dns.resolver.NXDOMAIN:
                return False
            except dns.resolver.NoAnswer:
                continue
        return False
    except (dns.exception.DNSException, OSError):
        return None


def check_mx(domain: str, timeout: float = 5.0) -> tuple[bool, list[str]]:
    """Vérifie les enregistrements MX du domaine.
    Retourne (has_mx, list_of_mx_hosts)."""
    try:
        import dns.resolver
        resolver = dns.resolver.Resolver()
        resolver.lifetime = timeout
        answers = resolver.resolve(domain, "MX")
        mx_hosts = sorted(
            [(r.preference, str(r.exchange).rstrip(".")) for r in answers],
            key=lambda x: x[0]
        )
        return True, [h for _, h in mx_hosts]
    except ImportError:
        return False, []
    except Exception:
        return False, []


def check_smtp(email: str, mx_hosts: list[str], timeout: int = 10,
               from_addr: str = "verify@pli-volant.local") -> str:
    """Vérification SMTP via RCPT TO.
    Retourne: 'ok', 'fail', 'timeout', 'error', 'greylisted'.
    Anti-spam : un seul essai, pas de pipeline, timeout court.
    """
    if not mx_hosts:
        return "error"

    for mx in mx_hosts[:2]:  # Max 2 MX tentés
        try:
            smtp = smtplib.SMTP(timeout=timeout)
            smtp.connect(mx, 25)
            smtp.ehlo("pli-volant.local")

            # Certains serveurs demandent STARTTLS
            if smtp.has_extn("STARTTLS"):
                try:
                    smtp.starttls()
                    smtp.ehlo("pli-volant.local")
                except Exception:
                    pass

            code, _ = smtp.mail(from_addr)
            if code != 250:
                smtp.quit()
                continue

            code, msg = smtp.rcpt(email)
            smtp.quit()

            if code == 250:
                return "ok"
            elif code == 550 or code == 551 or code == 553:
                return "fail"
            elif code == 450 or code == 451 or code == 452:
                return "greylisted"
            else:
                return "error"

        except smtplib.SMTPServerDisconnected:
            return "timeout"
        except socket.timeout:
            return "timeout"
        except Exception:
            continue

    return "error"


def verify_single(email: str, do_smtp: bool = False) -> VerifyResult:
    """Vérification complète d'une adresse email."""
    result = VerifyResult(email=email.strip().lower())

    # 1. Syntaxe
    if not check_syntax(result.email):
        result.status = "invalide"
        result.reason = "Syntaxe invalide"
        return result
    result.syntax_ok = True

    local, domain = result.email.rsplit("@", 1)

    # 2. Adresse manifestement invalide
    if is_obviously_invalid(local):
        result.status = "invalide"
        result.reason = f"Adresse manifestement invalide ({local})"
        return result

    # 3. Domaine jetable
    if is_disposable(domain):
        result.is_disposable = True
        result.status = "invalide"
        result.reason = "Domaine email jetable / temporaire"
        return result

    # 4. Role-based
    result.is_role_based = is_role_based(local)

    # 5. DNS du domaine
    exists = check_dns_domain(domain)
    if exists is None:
        result.status = "inconnue"
        result.reason = "DNS injoignable, vérification impossible"
        return result
    if not exists:
        result.status = "invalide"
        result.reason = "Domaine inexistant (DNS)"
        return result
    result.domain_exists = True

    # 6. MX
    has_mx, mx_hosts = check_mx(domain)
    result.mx_found = has_mx
    if not has_mx:
        result.status = "risquee"
        result.reason = "Pas d'enregistrement MX"
        # On ne marque pas invalide car certains domaines utilisent A record
        if not do_smtp:
            return result

    # 7. SMTP (optionnel, prudent)
    if do_smtp and mx_hosts:
        smtp_result = check_smtp(result.email, mx_hosts)
        result.smtp_check = smtp_result
        if smtp_result == "fail":
            result.status = "invalide"
            result.reason = "Boîte mail inexistante (SMTP rejeté)"
            return result
        elif smtp_result == "ok":
            # Confirmé par SMTP
            if result.is_role_based:
                result.status = "risquee"
                result.reason = "Adresse role-based (validée SMTP)"
            else:
                result.status = "valide"
                result.reason = "Validée (syntaxe + DNS + MX + SMTP)"
            return result
        elif smtp_result == "greylisted":
            result.status = "risquee"
            result.reason = "Greylisted — vérification partielle"
            return result
        elif smtp_result == "timeout":
            result.smtp_check = "timeout"
            # Pas concluant, on continue avec MX seul

    # 8. Statut final basé sur MX
    if has_mx:
        if result.is_role_based:
            result.status = "risquee"
            result.reason = "Adresse role-based (MX ok)"
        else:
            result.status = "valide"
            result.reason = "Validée (syntaxe + DNS + MX)"
    else:
        result.status = "risquee"
        result.reason = "Pas de MX mais domaine existant"

    return result


# ─────────────────────────────────────────
# Moteur de vérification en batch (thread)
# ─────────────────────────────────────────

_verify_state = {
    "running": False,
    "progress": 0,
    "total": 0,
    "message": "Prêt.",
    "results": [],
    "stats": {
        "valide": 0, "invalide": 0, "risquee": 0, "inconnue": 0,
        "doublons": 0, "total_input": 0,
    },
    "stop_requested": False,
}
_verify_lock = threading.Lock()


def get_verify_state() -> dict:
    """Retourne l'état actuel de la vérification."""
    with _verify_lock:
        return {
            "running": _verify_state["running"],
            "progress": _verify_state["progress"],
            "total": _verify_state["total"],
            "message": _verify_state["message"],
            "results": [r.to_dict() for r in _verify_state["results"]],
            "stats": dict(_verify_state["stats"]),
        }


def start_verification(emails: list[str], do_smtp: bool = False,
                       original_rows: list[dict] = None,
                       email_col: str = "email") -> dict:
    """Lance la vérification en arrière-plan.
    emails: liste d'adresses à vérifier
    original_rows: lignes CSV originales (pour garder le contexte)
    """
    with _verify_lock:
        if _verify_state["running"]:
            return {"ok": False, "message": "Une vérification est déjà en cours."}
        _verify_state["running"] = True
        _verify_state["stop_requested"] = False

    t = threading.Thread(
        target=_run_verification,
        args=(emails, do_smtp, original_rows, email_col),
        daemon=True,
    )
    t.start()
    return {"ok": True, "message": f"Vérification lancée pour {len(emails)} adresses."}


def stop_verification():
    """Demande l'arrêt de la vérification."""
    with _verify_lock:
        _verify_state["stop_requested"] = True


def _run_verification(emails: list[str], do_smtp: bool,
                      original_rows: list[dict], email_col: str):
    """Thread de vérification en batch."""
    try:
        # Dédoublonnage
        seen = {}
        unique_emails = []
        duplicates = 0

        for i, email in enumerate(emails):
            email_clean = email.strip().lower()
            if not email_clean:
                continue
            if email_clean in seen:
                duplicates += 1
                continue
            seen[email_clean] = i
            unique_emails.append((email_clean, i))

        total = len(unique_emails)

        with _verify_lock:
            _verify_state["total"] = total
            _verify_state["progress"] = 0
            _verify_state["results"] = []
            _verify_state["message"] = f"Vérification de {total} adresses ({duplicates} doublons retirés)..."
            _verify_state["stats"] = {
                "valide": 0, "invalide": 0, "risquee": 0, "inconnue": 0,
                "doublons": duplicates, "total_input": len(emails),
            }

        results = []
        for idx, (email, orig_idx) in enumerate(unique_emails):
            with _verify_lock:
                if _verify_state["stop_requested"]:
                    _verify_state["message"] = f"Arrêté. {idx}/{total} vérifiés."
                    break

            result = verify_single(email, do_smtp=do_smtp)

            # Garder la ligne originale si disponible
            if original_rows and orig_idx < len(original_rows):
                result.original_row = original_rows[orig_idx]

            results.append(result)

            with _verify_lock:
                _verify_state["progress"] = idx + 1
                _verify_state["results"] = results
                _verify_state["stats"][result.status] = _verify_state["stats"].get(result.status, 0) + 1
                _verify_state["message"] = f"{idx + 1}/{total} — {email}"

            # Délai entre vérifications SMTP pour éviter le rate limiting
            if do_smtp and (idx + 1) % 5 == 0:
                time.sleep(1.0)
            elif do_smtp:
                time.sleep(0.3)

        with _verify_lock:
            s = _verify_state["stats"]
            _verify_state["message"] = (
                f"Terminé. {s['valide']} valides, {s['invalide']} invalides, "
                f"{s['risquee']} risquées, {s['inconnue']} inconnues. "
                f"{s['doublons']} doublons retirés."
            )

    except Exception as e:
        with _verify_lock:
            _verify_state["message"] = f"Erreur : {str(e)}"
    finally:
        with _verify_lock:
            _verify_state["running"] = False


# ─────────────────────────────────────────
# Export CSV nettoyé
# ─────────────────────────────────────────

def export_verified_csv(status_filter: list[str] = None) -> str:
    """Exporte les résultats filtrés en CSV.
    status_filter: liste de statuts à inclure (ex: ["valide", "risquee"])
    """
    with _verify_lock:
        results = list(_verify_state["results"])

    if status_filter:
        results = [r for r in results if r.status in status_filter]

    output = io.StringIO()
    writer = csv.writer(output, delimiter=";")
    writer.writerow(["email", "statut", "raison", "syntaxe", "domaine",
                     "mx", "jetable", "role_based", "smtp"])

    for r in results:
        writer.writerow([
            r.email,
            r.status,
            r.reason,
            "oui" if r.syntax_ok else "non",
            "oui" if r.domain_exists else "non",
            "oui" if r.mx_found else "non",
            "oui" if r.is_disposable else "non",
            "oui" if r.is_role_based else "non",
            r.smtp_check,
        ])

    return output.getvalue()


def get_clean_emails(include_risky: bool = False) -> list[str]:
    """Retourne la liste des emails valides (et éventuellement risqués)."""
    with _verify_lock:
        results = list(_verify_state["results"])
    allowed = {"valide"}
    if include_risky:
        allowed.add("risquee")
    return [r.email for r in results if r.status in allowed]


def is_list_verified() -> bool:
    """Retourne True si une vérification a été effectuée et terminée."""
    with _verify_lock:
        return (
            not _verify_state["running"]
            and _verify_state["total"] > 0
            and _verify_state["progress"] >= _verify_state["total"]
        )
