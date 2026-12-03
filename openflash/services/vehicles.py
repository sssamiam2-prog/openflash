"""Vehicle preview profiles (photos + light maps) for multi-vehicle sim."""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

from openflash.config import settings
from openflash.services.capabilities import capability_banner, normalize_capabilities

logger = logging.getLogger("openflash.services.vehicles")

DEFAULT_VEHICLE_ID = "ford_f150_2019"


class VehicleCatalogService:
    def __init__(self) -> None:
        self.root = settings.config_dir / "vehicles"
        self.root.mkdir(parents=True, exist_ok=True)
        self._active_path = settings.data_dir / "active_vehicle.json"
        self._active_id = self._load_active_id()

    def _load_active_id(self) -> str:
        try:
            if self._active_path.exists():
                data = json.loads(self._active_path.read_text(encoding="utf-8"))
                vid = str(data.get("id") or DEFAULT_VEHICLE_ID)
                if (self.root / vid / "profile.json").exists():
                    return vid
        except Exception:
            logger.exception("Failed reading active vehicle")
        return DEFAULT_VEHICLE_ID

    def _persist_active(self) -> None:
        settings.data_dir.mkdir(parents=True, exist_ok=True)
        self._active_path.write_text(
            json.dumps({"id": self._active_id}, indent=2),
            encoding="utf-8",
        )

    def _read_profile(self, vehicle_id: str) -> dict[str, Any]:
        path = self.root / vehicle_id / "profile.json"
        if not path.exists():
            raise FileNotFoundError(vehicle_id)
        return json.loads(path.read_text(encoding="utf-8"))

    def list_vehicles(self) -> list[dict[str, Any]]:
        items: list[dict[str, Any]] = []
        for path in sorted(self.root.glob("*/profile.json")):
            try:
                data = self._read_profile(path.parent.name)
                caps = normalize_capabilities(data)
                items.append(
                    {
                        "id": data.get("id", path.parent.name),
                        "name": data.get("name", path.parent.name),
                        "make": data.get("make", ""),
                        "model": data.get("model", ""),
                        "years": data.get("years", ""),
                        "body": data.get("body", ""),
                        "preferred_bus": data.get("preferred_bus", ""),
                        "obd_lighting_tx": caps.get("obd_lighting_tx", False),
                        "capability_status": caps.get("status", "unsupported"),
                        "active": data.get("id", path.parent.name) == self._active_id,
                    }
                )
            except Exception:
                logger.exception("Bad vehicle profile %s", path)
        return items

    def get(self, vehicle_id: str | None = None) -> dict[str, Any]:
        vid = vehicle_id or self._active_id
        data = self._read_profile(vid)
        data["active"] = vid == self._active_id
        data["capabilities"] = normalize_capabilities(data)
        data["capability_banner"] = capability_banner(data)
        return data

    def active_id(self) -> str:
        return self._active_id

    def set_active(self, vehicle_id: str) -> dict[str, Any]:
        profile = self._read_profile(vehicle_id)
        self._active_id = profile.get("id", vehicle_id)
        self._persist_active()
        return self.get()

    def _write_profile(self, vehicle_id: str, data: dict[str, Any]) -> dict[str, Any]:
        path = self.root / vehicle_id / "profile.json"
        if not path.exists():
            raise FileNotFoundError(vehicle_id)
        # Keep identity fields consistent with folder name
        data = dict(data)
        data["id"] = data.get("id") or vehicle_id
        # Rotate a small backup so calibrations survive bad/partial writes
        try:
            if path.exists():
                backup = path.with_suffix(".json.bak")
                backup.write_text(path.read_text(encoding="utf-8"), encoding="utf-8")
        except Exception:
            logger.exception("Failed writing profile backup for %s", vehicle_id)
        path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
        logger.info("Saved vehicle light map vehicle=%s", vehicle_id)
        return self.get(vehicle_id)

    @staticmethod
    def _normalize_lamp(lamp: dict[str, Any]) -> dict[str, Any]:
        entry = {
            "x": float(lamp.get("x", 50)),
            "y": float(lamp.get("y", 50)),
            "c": str(lamp.get("c") or "#ffe566"),
            "shape": str(lamp.get("shape") or "burst"),
        }
        if lamp.get("s") is not None:
            entry["s"] = float(lamp["s"])
        if lamp.get("w") is not None:
            entry["w"] = float(lamp["w"])
        if lamp.get("h") is not None:
            entry["h"] = float(lamp["h"])
        return entry

    def save_light_layout(
        self,
        vehicle_id: str,
        light_map: dict[str, Any],
        extras: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        data = self._read_profile(vehicle_id)
        if not isinstance(light_map, dict):
            raise ValueError("light_map must be an object")

        # Merge per view — never blank out a view the client omitted/emptied
        existing_map = data.get("light_map") if isinstance(data.get("light_map"), dict) else {}
        merged: dict[str, Any] = {
            "front": dict(existing_map.get("front") or {}),
            "side": dict(existing_map.get("side") or {}),
            "rear": dict(existing_map.get("rear") or {}),
        }
        for view in ("front", "side", "rear"):
            view_map = light_map.get(view)
            if not isinstance(view_map, dict) or not view_map:
                continue
            cleaned_view: dict[str, Any] = {}
            for ch, lamp in view_map.items():
                if isinstance(lamp, dict):
                    cleaned_view[str(ch)] = self._normalize_lamp(lamp)
            if cleaned_view:
                merged[view] = cleaned_view
        data["light_map"] = merged

        if extras is not None:
            existing_extras = data.get("extras") if isinstance(data.get("extras"), dict) else {}
            cleaned_extras: dict[str, Any] = {
                "front": list(existing_extras.get("front") or []),
                "side": list(existing_extras.get("side") or []),
                "rear": list(existing_extras.get("rear") or []),
            }
            for view in ("front", "side", "rear"):
                rows = extras.get(view)
                if not isinstance(rows, list):
                    continue
                # Empty list is intentional clear for that view's extras
                out = []
                for row in rows:
                    if not isinstance(row, dict) or not row.get("id") or not row.get("channel"):
                        continue
                    item = {
                        "id": str(row["id"]),
                        "channel": str(row["channel"]),
                        "x": float(row.get("x", 50)),
                        "y": float(row.get("y", 50)),
                        "c": str(row.get("c") or "#ffe566"),
                    }
                    if row.get("s") is not None:
                        item["s"] = float(row["s"])
                    if row.get("w") is not None:
                        item["w"] = float(row["w"])
                    if row.get("h") is not None:
                        item["h"] = float(row["h"])
                    if row.get("shape"):
                        item["shape"] = str(row["shape"])
                    out.append(item)
                cleaned_extras[view] = out
            data["extras"] = cleaned_extras

        return self._write_profile(vehicle_id, data)
