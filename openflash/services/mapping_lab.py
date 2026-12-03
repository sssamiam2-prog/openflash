"""Guided self-mapping playbooks when no public OBD lighting map exists."""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

from openflash.config import settings

logger = logging.getLogger("openflash.services.mapping_lab")


class MappingLabService:
    def __init__(self) -> None:
        self.root = settings.config_dir / "mapping_playbooks"
        self.root.mkdir(parents=True, exist_ok=True)

    def list_playbooks(self) -> list[dict[str, Any]]:
        items: list[dict[str, Any]] = []
        for path in sorted(self.root.glob("*.json")):
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                items.append(
                    {
                        "id": data.get("id", path.stem),
                        "title": data.get("title", path.stem),
                        "applies_to": data.get("applies_to", []),
                        "status": data.get("status", ""),
                        "verdict": data.get("verdict", ""),
                    }
                )
            except Exception:
                logger.exception("Bad playbook %s", path)
        return items

    def get(self, playbook_id: str) -> dict[str, Any]:
        path = self.root / f"{playbook_id}.json"
        if not path.exists():
            # allow id without assuming filename match
            for p in self.root.glob("*.json"):
                data = json.loads(p.read_text(encoding="utf-8"))
                if data.get("id") == playbook_id:
                    return data
            raise FileNotFoundError(playbook_id)
        return json.loads(path.read_text(encoding="utf-8"))

    def for_vehicle(self, vehicle_id: str) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        for path in sorted(self.root.glob("*.json")):
            data = json.loads(path.read_text(encoding="utf-8"))
            if vehicle_id in (data.get("applies_to") or []):
                out.append(data)
        return out

    def experimental_candidates(self, vehicle_id: str) -> dict[str, Any] | None:
        path = settings.config_dir / "vehicles" / vehicle_id / "experimental_stalk_candidates.json"
        if not path.exists():
            return None
        return json.loads(path.read_text(encoding="utf-8"))
