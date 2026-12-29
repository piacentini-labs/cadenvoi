"""Retire des lignes d'un CSV en conservant tout le reste à l'octet près."""
import csv
import io
import os
import re
from datetime import datetime
from pathlib import Path

from backend import DATA_DIR
from backend.csv_parser import detect_encoding, detect_separator

BACKUP_DIR = DATA_DIR / "backups" / "csv"
_ADDRESS = re.compile(r"[^\s@,;<>\"()]+@[^\s@,;<>\"()]+\.[^\s@,;<>\"().]{2,}")


def clearly_invalid(value: str) -> bool:
    """True si le champ ne contient aucune adresse exploitable (un champ vide n'est pas concerné)."""
    v = value.strip()
    return bool(v) and not any(".." not in a for a in _ADDRESS.findall(v))


def remove(path: str, email_col: str, addresses: set) -> dict:
    """Supprime les lignes dont l'email est dans addresses. Sauvegarde le fichier avant d'écrire."""
    path = Path(path)
    raw = path.read_bytes()
    encoding = detect_encoding(raw)
    # latin-1 associe un caractère à chaque octet : rien n'est altéré à la réécriture
    codec = encoding if encoding.lower().startswith("utf-16") else "latin-1"
    text = raw.decode(codec)
    header_text = raw.decode(encoding, errors="replace")
    separator = detect_separator(header_text)
    header = next(csv.reader(io.StringIO(header_text, newline=""), delimiter=separator), [])
    names = [h.strip().lstrip("\ufeff") for h in header]
    if email_col not in names:
        raise ValueError(f"Colonne « {email_col} » absente du fichier.")
    index = names.index(email_col)

    wanted = {a.strip().lower() for a in addresses}
    lines = list(io.StringIO(text, newline=""))
    reader = csv.reader(iter(lines), delimiter=separator)
    next(reader)
    kept, removed, start = lines[:reader.line_num], [], reader.line_num
    for record in reader:
        block = lines[start:reader.line_num]
        start = reader.line_num
        value = record[index].strip().lower() if len(record) > index else ""
        if value and value in wanted:
            removed.append(value)
        else:
            kept += block
    if not removed:
        return {"removed": [], "backup": None}

    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    backup = BACKUP_DIR / f"{path.stem}-{datetime.now().strftime('%Y%m%d-%H%M%S-%f')}{path.suffix}"
    backup.write_bytes(raw)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_bytes("".join(kept).encode(codec))
    try:
        os.replace(tmp, path)
    except OSError:
        tmp.unlink(missing_ok=True)
        raise
    return {"removed": removed, "backup": str(backup)}
