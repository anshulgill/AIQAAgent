from __future__ import annotations

import json
import uuid
from pathlib import Path
from typing import Any

JOURNEYS_DIR = Path("journeys")
JOURNEYS_DIR.mkdir(exist_ok=True)

def list_journeys() -> list[dict[str, Any]]:
    journeys = []
    for f in JOURNEYS_DIR.glob("*.json"):
        try:
            data = json.loads(f.read_text(encoding="utf-8"))
            journeys.append(data)
        except Exception:
            continue
    return sorted(journeys, key=lambda x: x.get("created_at", ""), reverse=True)

def save_journey(name: str, steps: list[dict[str, Any]]) -> dict[str, Any]:
    from datetime import datetime
    journey_id = str(uuid.uuid4())
    data = {
        "id": journey_id,
        "name": name,
        "steps": steps,
        "created_at": datetime.now().isoformat(timespec="seconds")
    }
    path = JOURNEYS_DIR / f"{journey_id}.json"
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")
    return data

def get_journey(journey_id: str) -> dict[str, Any] | None:
    path = JOURNEYS_DIR / f"{journey_id}.json"
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None

def delete_journey(journey_id: str) -> bool:
    path = JOURNEYS_DIR / f"{journey_id}.json"
    if path.exists():
        path.unlink()
        return True
    return False
