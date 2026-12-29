"""
Gestion des brouillons et profils de campagne.
Permet de sauvegarder et recharger une configuration complète.
"""
import json
import uuid
from datetime import datetime
from typing import Optional
from backend import DATA_DIR
DRAFTS_FILE = DATA_DIR / "drafts.json"


def _load() -> list:
    if not DRAFTS_FILE.exists():
        return []
    try:
        return json.loads(DRAFTS_FILE.read_text(encoding="utf-8"))
    except Exception:
        return []


def _save(drafts: list) -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    DRAFTS_FILE.write_text(
        json.dumps(drafts, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def list_drafts() -> list:
    return _load()


def get_draft(draft_id: str) -> Optional[dict]:
    for d in _load():
        if d["id"] == draft_id:
            return d
    return None


def save_draft(data: dict, draft_id: Optional[str] = None) -> dict:
    """Crée ou met à jour un brouillon. Retourne le brouillon sauvegardé."""
    drafts = _load()
    now = datetime.now().isoformat()

    if draft_id:
        for i, d in enumerate(drafts):
            if d["id"] == draft_id:
                updated = {**d, **_clean(data), "id": draft_id, "updated_at": now}
                drafts[i] = updated
                _save(drafts)
                return updated

    # Nouveau brouillon
    draft = {
        "id": str(uuid.uuid4()),
        "name": data.get("name") or f"Brouillon {datetime.now().strftime('%d/%m %H:%M')}",
        "sender_id": data.get("sender_id", ""),
        "subject": data.get("subject", ""),
        "body_text": data.get("body_text", ""),
        "body_html": data.get("body_html", ""),
        "delay": float(data.get("delay", 5)),
        "attachments": list(data.get("attachments", []) or []),
        "signature_id": data.get("signature_id", ""),
        "created_at": now,
        "updated_at": now,
    }
    drafts.insert(0, draft)
    _save(drafts)
    return draft


def delete_draft(draft_id: str) -> bool:
    drafts = _load()
    new = [d for d in drafts if d["id"] != draft_id]
    if len(new) == len(drafts):
        return False
    _save(new)
    return True


def _clean(data: dict) -> dict:
    """Ne conserve que les champs autorisés dans un brouillon."""
    keys = ["name", "sender_id", "subject", "body_text", "body_html", "delay", "attachments", "signature_id"]
    return {k: data[k] for k in keys if k in data}

