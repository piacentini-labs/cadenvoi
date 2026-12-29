"""Backend package — Pli Volant."""
import os
import sys
import shutil
from pathlib import Path


VERSION = "1.0.0"


def _app_base() -> Path:
    """Dossier du programme (AppImage, exécutable compilé ou sources)."""
    if os.environ.get("APPIMAGE"):
        return Path(os.environ["APPIMAGE"]).resolve().parent
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


def is_portable() -> bool:
    """Version portable : un fichier portable.txt est à côté du programme, ou c'est une AppImage."""
    return bool(os.environ.get("APPIMAGE")) or (_app_base() / "portable.txt").exists()


def _system_user_dir() -> Path:
    if sys.platform == "win32":
        appdata = os.environ.get("APPDATA", "")
        return (Path(appdata) if appdata else Path.home() / "AppData" / "Roaming") / "Pli-Volant"
    return Path.home() / ".config" / "pli-volant"


def get_data_dir() -> Path:
    """Dossier des données (campagnes, historique, pièces jointes).
    - PLI_VOLANT_DATA_DIR              : dossier imposé (tests)
    - sources, version portable, ou ancien dossier data/ déjà présent : à côté du programme
    - version installée         : dossier de l'utilisateur
    """
    base = _app_base()
    if os.environ.get("PLI_VOLANT_DATA_DIR"):
        d = Path(os.environ["PLI_VOLANT_DATA_DIR"])
    elif not getattr(sys, "frozen", False) or is_portable() or (base / "data").is_dir():
        d = base / "data"
    elif sys.platform == "win32":
        d = _system_user_dir() / "data"
    else:
        d = Path.home() / ".local" / "share" / "pli-volant"
    d.mkdir(parents=True, exist_ok=True)
    return d


def get_user_data_dir() -> Path:
    """Dossier des expéditeurs et de la clé de chiffrement.
    Version portable : avec les données, pour suivre la clé USB. Sinon : dossier de l'utilisateur.
    """
    if os.environ.get("PLI_VOLANT_DATA_DIR"):
        return get_data_dir()
    if is_portable():
        d = get_data_dir()
        old = _system_user_dir()
        # Premier lancement portable : reprendre les expéditeurs déjà enregistrés sur ce PC
        if not (d / "secret.key").exists() and not (d / "senders.json").exists() \
                and (old / "secret.key").exists() and (old / "senders.json").exists():
            for f in ("secret.key", "senders.json"):
                shutil.copy2(old / f, d / f)
        return d
    d = _system_user_dir()
    d.mkdir(parents=True, exist_ok=True)
    return d


DATA_DIR = get_data_dir()
USER_DATA_DIR = get_user_data_dir()


def migrate_sender_data():
    """Migration unique : si senders.json ou secret.key existent dans
    l'ancien DATA_DIR (data/ du projet), les deplacer vers USER_DATA_DIR
    (%APPDATA%) pour qu'ils persistent entre les versions.
    """
    for filename in ("senders.json", "secret.key"):
        old = DATA_DIR / filename
        new = USER_DATA_DIR / filename
        if old.exists() and not new.exists():
            try:
                shutil.move(str(old), str(new))
                print(f"[MIGRATION] {filename} deplace vers {new}")
            except Exception as e:
                # En cas d'erreur, copier au lieu de deplacer
                try:
                    shutil.copy2(str(old), str(new))
                    print(f"[MIGRATION] {filename} copie vers {new}")
                except Exception as e2:
                    print(f"[MIGRATION] Erreur pour {filename}: {e2}")


# Executer la migration au demarrage
migrate_sender_data()


_lock_handle = None


def acquire_lock() -> bool:
    """Une seule instance par dossier de données : deux moteurs enverraient chaque message deux fois."""
    global _lock_handle
    if _lock_handle:
        return True
    h = open(DATA_DIR / "app.lock", "a+")
    try:
        if sys.platform == "win32":
            import msvcrt
            h.seek(0)
            msvcrt.locking(h.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(h, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        h.close()
        return False
    _lock_handle = h
    return True
