"""Graphical vehicle lighting preview + flash pattern editor.

CRITICAL: This service never talks to a live vehicle adapter. Patterns execute
only in simulation (or an explicitly isolated bench path, not wired here).
"""

from __future__ import annotations

import json
import logging
import threading
import time
from typing import Any
from uuid import uuid4

from openflash.config import settings
from openflash.models.lighting import (
    FlashPattern,
    LightChannel,
    LightingPreview,
    PatternStep,
)
from openflash.services.canned_patterns import build_canned_patterns

logger = logging.getLogger("openflash.services.lighting")
safety = logging.getLogger("openflash.safety")

DEFAULT_CHANNELS = [c.value for c in LightChannel]


class LightingService:
    def __init__(self) -> None:
        self._patterns: dict[str, FlashPattern] = {}
        self._lock = threading.RLock()
        self._playing = False
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self._current_id: str | None = None
        self._step_index = 0
        self._lights: dict[str, float] = {c: 0.0 for c in DEFAULT_CHANNELS}
        self._patterns_path = settings.config_dir / "lighting_patterns.json"
        self._load()
        self._ensure_canned()

    def _ensure_canned(self) -> None:
        """Merge / refresh stable canned patterns (All Front, Wigwag, etc.)."""
        changed = False
        for pattern in build_canned_patterns():
            existing = self._patterns.get(pattern.id)
            if existing is None or existing.model_dump() != pattern.model_dump():
                self._patterns[pattern.id] = pattern
                changed = True
        # Drop legacy random-UUID demos that duplicate canned names
        canned_names = {p.name for p in build_canned_patterns()}
        for pid, p in list(self._patterns.items()):
            if not pid.startswith("canned-") and p.name in canned_names:
                self._patterns.pop(pid, None)
                changed = True
        if changed or not self._patterns_path.exists():
            self._save()

    def _load(self) -> None:
        if not self._patterns_path.exists():
            return
        try:
            data = json.loads(self._patterns_path.read_text(encoding="utf-8"))
            for item in data:
                p = FlashPattern.model_validate(item)
                self._patterns[p.id] = p
        except Exception:
            logger.exception("Failed loading lighting patterns")

    def _save(self) -> None:
        self._patterns_path.parent.mkdir(parents=True, exist_ok=True)
        payload = [p.model_dump(mode="json") for p in self._patterns.values()]
        self._patterns_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    def list_patterns(self) -> list[dict[str, Any]]:
        # Canned first (stable order), then user patterns
        canned = [p for pid, p in self._patterns.items() if pid.startswith("canned-")]
        user = [p for pid, p in self._patterns.items() if not pid.startswith("canned-")]
        canned_sorted = sorted(canned, key=lambda p: p.name.lower())
        return [p.model_dump(mode="json") for p in canned_sorted + user]

    def get_pattern(self, pattern_id: str) -> FlashPattern:
        if pattern_id not in self._patterns:
            raise KeyError(pattern_id)
        return self._patterns[pattern_id]

    def upsert_pattern(self, pattern: FlashPattern) -> FlashPattern:
        if pattern.execution_mode not in {"simulation_only", "bench_isolated"}:
            raise PermissionError("Invalid execution mode")
        pattern.execution_mode = "simulation_only"
        if not pattern.id:
            pattern.id = str(uuid4())
        if pattern.id.startswith("canned-"):
            raise PermissionError("Canned patterns are read-only; save a copy under a new name")
        self._patterns[pattern.id] = pattern
        self._save()
        safety.info("Lighting pattern saved id=%s name=%s (simulation_only)", pattern.id, pattern.name)
        return pattern

    def delete_pattern(self, pattern_id: str) -> None:
        if pattern_id.startswith("canned-"):
            raise PermissionError("Cannot delete canned patterns")
        self._patterns.pop(pattern_id, None)
        self._save()

    def preview(self) -> LightingPreview:
        p = self._patterns.get(self._current_id) if self._current_id else None
        # Ensure all channels present (incl. newly added backup_camera)
        lights = {c: float(self._lights.get(c, 0.0)) for c in DEFAULT_CHANNELS}
        return LightingPreview(
            playing=self._playing,
            pattern_id=self._current_id,
            pattern_name=p.name if p else None,
            step_index=self._step_index,
            lights=lights,
            live_vehicle_linked=False,
        )

    def set_manual(self, channel: str, intensity: float) -> LightingPreview:
        if channel not in DEFAULT_CHANNELS:
            raise KeyError(channel)
        intensity = max(0.0, min(1.0, float(intensity)))
        with self._lock:
            self._lights[channel] = intensity
        return self.preview()

    def all_off(self) -> LightingPreview:
        self.stop()
        with self._lock:
            self._lights = {c: 0.0 for c in DEFAULT_CHANNELS}
        return self.preview()

    def play(self, pattern_id: str) -> LightingPreview:
        pattern = self.get_pattern(pattern_id)
        safety.info(
            "Lighting pattern play id=%s — simulation only, not linked to vehicle",
            pattern_id,
        )
        self.stop()
        self._current_id = pattern_id
        self._stop.clear()
        self._playing = True

        def _run() -> None:
            idx = 0
            while not self._stop.is_set():
                if not pattern.steps:
                    break
                step = pattern.steps[idx % len(pattern.steps)]
                self._step_index = idx % len(pattern.steps)
                with self._lock:
                    self._lights = {c: 0.0 for c in DEFAULT_CHANNELS}
                    for ch, val in step.channels.items():
                        if ch in self._lights:
                            self._lights[ch] = float(val)
                end = time.time() + step.duration_ms / 1000.0
                while time.time() < end and not self._stop.is_set():
                    time.sleep(0.02)
                idx += 1
                if not pattern.loop and idx >= len(pattern.steps):
                    break
            self._playing = False

        self._thread = threading.Thread(target=_run, name="lighting-sim", daemon=True)
        self._thread.start()
        return self.preview()

    def stop(self) -> LightingPreview:
        self._stop.set()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=2.0)
        self._thread = None
        self._playing = False
        return self.preview()
