"""JSON configuration profile save/load."""

from __future__ import annotations

import json
import logging
import re
from datetime import datetime, timezone
from pathlib import Path

from openflash.config import settings
from openflash.models.profile import AppProfile

logger = logging.getLogger("openflash.services.profiles")

_SAFE = re.compile(r"[^a-zA-Z0-9_\-]+")


def _safe_name(name: str) -> str:
    cleaned = _SAFE.sub("_", name.strip()).strip("_")
    return cleaned or "profile"


class ProfileService:
    def __init__(self) -> None:
        self.dir = settings.profiles_dir
        self.dir.mkdir(parents=True, exist_ok=True)
        self.default_path = settings.config_dir / "default_profile.json"

    def list_profiles(self) -> list[dict]:
        items = []
        for path in sorted(self.dir.glob("*.json")):
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                items.append(
                    {
                        "name": data.get("name", path.stem),
                        "description": data.get("description", ""),
                        "path": str(path),
                        "updated_at": datetime.fromtimestamp(
                            path.stat().st_mtime, tz=timezone.utc
                        ).isoformat(),
                    }
                )
            except Exception:
                logger.exception("Bad profile %s", path)
        # include default
        if self.default_path.exists():
            data = json.loads(self.default_path.read_text(encoding="utf-8"))
            items.insert(
                0,
                {
                    "name": data.get("name", "default"),
                    "description": data.get("description", ""),
                    "path": str(self.default_path),
                    "updated_at": datetime.fromtimestamp(
                        self.default_path.stat().st_mtime, tz=timezone.utc
                    ).isoformat(),
                    "is_default": True,
                },
            )
        return items

    def load(self, name: str = "default") -> AppProfile:
        if name == "default":
            path = self.default_path
        else:
            path = self.dir / f"{_safe_name(name)}.json"
            if not path.exists():
                # try exact match in listing
                path = self.default_path if name == "default" else path
        if not path.exists():
            raise FileNotFoundError(name)
        data = json.loads(path.read_text(encoding="utf-8"))
        profile = AppProfile.model_validate(data)
        # Enforce safety hard-limits regardless of file contents
        profile.safety.allow_vehicle_tx = False
        profile.safety.allow_module_config = False
        profile.safety.allow_gateway_bypass = False
        profile.connection.read_only = True
        profile.lighting.mode = "simulation_only"
        return profile

    def save(self, profile: AppProfile) -> Path:
        profile.safety.allow_vehicle_tx = False
        profile.safety.allow_module_config = False
        profile.safety.allow_gateway_bypass = False
        profile.connection.read_only = True
        name = _safe_name(profile.name)
        profile.name = name
        path = self.dir / f"{name}.json"
        path.write_text(profile.model_dump_json(indent=2), encoding="utf-8")
        logger.info("Profile saved: %s", path)
        return path

    def delete(self, name: str) -> None:
        if name == "default":
            raise PermissionError("Cannot delete default profile")
        path = self.dir / f"{_safe_name(name)}.json"
        if path.exists():
            path.unlink()
