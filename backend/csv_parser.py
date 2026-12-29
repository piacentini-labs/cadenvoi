"""
Parser CSV avec détection automatique :
- encodage (UTF-8, UTF-8-BOM, Latin-1, CP1252)
- séparateur (, ou ;)
- colonnes dynamiques
"""
import csv
import io
from typing import Optional
import chardet


def detect_encoding(raw_bytes: bytes) -> str:
    # Vérification BOM UTF-8
    if raw_bytes.startswith(b"\xef\xbb\xbf"):
        return "utf-8-sig"
    detected = chardet.detect(raw_bytes)
    enc = detected.get("encoding") or "utf-8"
    # Normalisation
    enc_lower = enc.lower()
    if enc_lower in ("ascii", "utf-8"):
        return "utf-8"
    if enc_lower in ("windows-1252", "cp1252", "iso-8859-1", "latin-1", "iso-8859-15"):
        return enc
    return enc


def detect_separator(text_sample: str) -> str:
    """Détecte , ou ; en comptant les occurrences sur les premières lignes."""
    lines = text_sample.splitlines()[:5]
    sample = "\n".join(lines)
    count_comma = sample.count(",")
    count_semicolon = sample.count(";")
    return ";" if count_semicolon > count_comma else ","


def parse_csv(raw_bytes: bytes) -> dict:
    """
    Parse un fichier CSV brut.
    Retourne :
    {
        'columns': ['col1', 'col2', ...],
        'rows': [{'col1': 'val', ...}, ...],
        'count': int,
        'encoding': str,
        'separator': str,
        'errors': []
    }
    """
    result = {"columns": [], "rows": [], "count": 0, "encoding": "", "separator": "", "errors": []}

    # Détection encodage
    encoding = detect_encoding(raw_bytes)
    result["encoding"] = encoding

    try:
        text = raw_bytes.decode(encoding, errors="replace")
    except Exception:
        text = raw_bytes.decode("latin-1", errors="replace")
        result["encoding"] = "latin-1"

    # Détection séparateur
    separator = detect_separator(text)
    result["separator"] = separator

    # Parsing CSV
    try:
        reader = csv.DictReader(io.StringIO(text), delimiter=separator)
        rows = []
        errors = []
        for i, row in enumerate(reader):
            # Nettoyage des clés (supprime espaces et BOM résiduels)
            clean_row = {}
            for k, v in row.items():
                if k is not None:
                    clean_key = k.strip().lstrip("﻿")
                    clean_row[clean_key] = (v or "").strip()
            rows.append(clean_row)

        columns = [c.strip().lstrip("﻿") for c in (reader.fieldnames or []) if c]
        result["columns"] = columns
        result["rows"] = rows
        result["count"] = len(rows)
    except Exception as e:
        result["errors"].append(f"Erreur de lecture CSV : {e}")

    return result


def get_email_column(columns: list) -> Optional[str]:
    """
    Tente de détecter automatiquement la colonne email.
    Retourne le nom de la colonne ou None.
    """
    candidates = ["email", "e-mail", "mail", "courriel", "adresse_email", "adresse email"]
    for col in columns:
        if col.lower().strip() in candidates:
            return col
    # Recherche partielle
    for col in columns:
        if "mail" in col.lower():
            return col
    return None
