"""Horloge unique de l'application (remplaçable dans les tests)."""
import time as _time
from datetime import datetime


def now() -> float:
    """Heure actuelle en secondes UTC (insensible au fuseau et au changement d'heure)."""
    return _time.time()


def sleep(seconds: float) -> None:
    _time.sleep(seconds)


def parse(value: str) -> float:
    """Date ISO -> secondes UTC. Sans fuseau, la date est lue en heure locale du PC."""
    return datetime.fromisoformat(value.strip().replace("Z", "+00:00")).timestamp()


def iso(ts) -> str | None:
    """Secondes UTC -> date ISO avec fuseau local (lisible telle quelle par le navigateur)."""
    return datetime.fromtimestamp(ts).astimezone().isoformat(timespec="seconds") if ts else None
