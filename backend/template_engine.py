"""
Moteur de substitution de variables dynamiques.
Supporte deux syntaxes : {nom_colonne} et [nom_colonne].
Ajoute automatiquement les variables système : date, heure, email.
"""
import html as _html
import re
from datetime import datetime


# Variables système ajoutées automatiquement si absentes du CSV
def _system_vars() -> dict:
    """Variables système disponibles dans tous les templates."""
    now = datetime.now()
    return {
        "date": now.strftime("%d/%m/%Y"),
        "heure": now.strftime("%H:%M"),
        "jour": now.strftime("%A"),
        "mois": now.strftime("%B"),
        "annee": now.strftime("%Y"),
    }


def render(template: str, variables: dict, html: bool = False) -> str:
    """
    Remplace toutes les occurrences de {variable} et [variable]
    par la valeur correspondante.
    Les variables non trouvées sont laissées telles quelles.
    La substitution est insensible à la casse des noms de colonnes.
    Les accents sont aussi normalisés (prénom → prenom fonctionne aussi).
    html=True : les valeurs sont échappées (&, <, >) pour un corps HTML.
    """
    if not template:
        return ""

    # Fusionner variables système (sans écraser les données CSV)
    merged = dict(_system_vars())
    merged.update(variables)

    # Index insensible à la casse + version sans accents
    lower_vars = {k.lower(): v for k, v in merged.items()}
    stripped_vars = {_strip_accents(k.lower()): v for k, v in merged.items()}

    def val(v):
        s = str(v)
        return _html.escape(s, quote=False) if html else s

    def replace(match):
        key = match.group(1).strip()
        # Cherche d'abord la clé exacte
        if key in merged:
            return val(merged[key])
        # Puis insensible à la casse
        if key.lower() in lower_vars:
            return val(lower_vars[key.lower()])
        # Puis sans accents (prénom == prenom)
        if _strip_accents(key.lower()) in stripped_vars:
            return val(stripped_vars[_strip_accents(key.lower())])
        # Variable non trouvée : on la laisse
        return match.group(0)

    # D'abord substituer {variable}
    result = re.sub(r"\{([^}]+)\}", replace, template)
    # Puis substituer [variable] (même logique)
    result = re.sub(r"\[([^\]]+)\]", replace, result)

    return result


def _strip_accents(text: str) -> str:
    """Retire les accents d'un texte pour comparaison souple."""
    import unicodedata
    nfkd = unicodedata.normalize("NFKD", text)
    return "".join(c for c in nfkd if not unicodedata.combining(c))


def extract_variables(template: str) -> list:
    """Retourne la liste des noms de variables utilisées dans un template.
    Détecte les deux syntaxes : {var} et [var]."""
    found = re.findall(r"\{([^}]+)\}", template)
    found += re.findall(r"\[([^\]]+)\]", template)
    return list(dict.fromkeys(m.strip() for m in found))


def check_variables(template: str, available_columns: list) -> dict:
    """
    Vérifie que toutes les variables du template sont reconnues.
    Retourne {ok, missing, system_vars, csv_vars}.
    """
    used = extract_variables(template)
    sys_keys = set(_system_vars().keys())
    col_lower = {c.lower() for c in available_columns}
    col_stripped = {_strip_accents(c.lower()) for c in available_columns}

    missing = []
    csv_vars = []
    system_vars = []

    for var in used:
        var_l = var.lower()
        var_s = _strip_accents(var_l)
        if var_l in sys_keys or var_s in {_strip_accents(s) for s in sys_keys}:
            system_vars.append(var)
        elif var_l in col_lower or var_s in col_stripped:
            csv_vars.append(var)
        else:
            missing.append(var)

    return {
        "ok": len(missing) == 0,
        "missing": missing,
        "system_vars": system_vars,
        "csv_vars": csv_vars,
    }


def preview(subject: str, body: str, first_row: dict) -> dict:
    """
    Génère un aperçu de l'email avec les données du premier contact.
    """
    return {
        "subject": render(subject, first_row),
        "body": render(body, first_row),
    }

