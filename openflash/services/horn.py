"""Horn / siren simulation service — NEVER linked to live vehicle TX."""

from __future__ import annotations

import json
import logging
import threading
import time
from typing import Any
from uuid import uuid4

from openflash.config import settings
from openflash.models.horn import HornPattern, HornPreview, HornStep
from openflash.services.canned_horn_patterns import build_canned_horn_patterns

logger = logging.getLogger("openflash.services.horn")
safety = logging.getLogger("openflash.safety")


class HornService:
    def __init__(self) -> None:
        self._patterns: dict[str, HornPattern] = {}
        self._lock = threading.RLock()
        self._playing = False
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self._current_id: str | None = None
        self._step_index = 0
        self._level = 0.0
        self._frequency_hz = 0.0
        self._muted = False
        self._patterns_path = settings.config_dir / "horn_patterns.json"
        self._load()
        self._ensure_canned()

    def _ensure_canned(self) -> None:
        changed = False
        for pattern in build_canned_horn_patterns():
            existing = self._patterns.get(pattern.id)
            if existing is None or existing.model_dump() != pattern.model_dump():
                self._patterns[pattern.id] = pattern
                changed = True
        canned_names = {p.name for p in build_canned_horn_patterns()}
        for pid, p in list(self._patterns.items()):
            if not pid.startswith("horn-") and p.name in canned_names:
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
                self._patterns[item["id"]] = HornPattern.model_validate(item)
        except Exception:
            logger.exception("Failed loading horn patterns")

    def _save(self) -> None:
        self._patterns_path.parent.mkdir(parents=True, exist_ok=True)
        payload = [p.model_dump(mode="json") for p in self._patterns.values()]
        self._patterns_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    def list_patterns(self) -> list[dict[str, Any]]:
        canned = [p for pid, p in self._patterns.items() if pid.startswith("horn-")]
        user = [p for pid, p in self._patterns.items() if not pid.startswith("horn-")]
        return [p.model_dump(mode="json") for p in sorted(canned, key=lambda x: x.name.lower()) + user]

    def get_pattern(self, pattern_id: str) -> HornPattern:
        if pattern_id not in self._patterns:
            raise KeyError(pattern_id)
        return self._patterns[pattern_id]

    def upsert_pattern(self, pattern: HornPattern) -> HornPattern:
        pattern.execution_mode = "simulation_only"
        if not pattern.id:
            pattern.id = str(uuid4())
        if pattern.id.startswith("horn-") and pattern.id in {
            p.id for p in build_canned_horn_patterns()
        }:
            # Allow overwrite only for non-canned custom ids; block canned edits
            canned_ids = {p.id for p in build_canned_horn_patterns()}
            if pattern.id in canned_ids:
                raise PermissionError("Canned horn patterns are read-only")
        self._patterns[pattern.id] = pattern
        self._save()
        safety.info("Horn pattern saved id=%s (simulation_only)", pattern.id)
        return pattern

    def delete_pattern(self, pattern_id: str) -> None:
        if pattern_id.startswith("horn-") and pattern_id in {
            p.id for p in build_canned_horn_patterns()
        }:
            raise PermissionError("Cannot delete canned horn patterns")
        self._patterns.pop(pattern_id, None)
        self._save()

    def set_muted(self, muted: bool) -> HornPreview:
        self._muted = bool(muted)
        return self.preview()

    def preview(self) -> HornPreview:
        p = self._patterns.get(self._current_id) if self._current_id else None
        return HornPreview(
            playing=self._playing,
            pattern_id=self._current_id,
            pattern_name=p.name if p else None,
            step_index=self._step_index,
            level=0.0 if self._muted else self._level,
            frequency_hz=self._frequency_hz if self._level > 0 and not self._muted else 0.0,
            muted=self._muted,
            live_vehicle_linked=False,
        )

    def manual_honk(self, duration_ms: int = 250, frequency_hz: float = 420.0) -> HornPreview:
        """One-shot honk in simulation."""
        safety.info("Manual horn simulation (not linked to vehicle)")
        self.stop()
        pattern = HornPattern(
            id="__manual__",
            name="Manual",
            loop=False,
            steps=[
                HornStep(duration_ms=duration_ms, level=1.0, frequency_hz=frequency_hz, label="honk"),
            ],
        )
        return self._play_pattern(pattern, ephemeral=True)

    def play(self, pattern_id: str) -> HornPreview:
        pattern = self.get_pattern(pattern_id)
        safety.info("Horn pattern play id=%s — simulation only", pattern_id)
        return self._play_pattern(pattern, ephemeral=False)

    def _play_pattern(self, pattern: HornPattern, ephemeral: bool) -> HornPreview:
        self.stop()
        self._current_id = None if ephemeral else pattern.id
        self._stop.clear()
        self._playing = True

        def _run() -> None:
            idx = 0
            while not self._stop.is_set():
                if not pattern.steps:
                    break
                step = pattern.steps[idx % len(pattern.steps)]
                self._step_index = idx % len(pattern.steps)
                self._run_step(step)
                idx += 1
                if not pattern.loop and idx >= len(pattern.steps):
                    break
            with self._lock:
                self._level = 0.0
                self._frequency_hz = 0.0
                self._playing = False

        self._thread = threading.Thread(target=_run, name="horn-sim", daemon=True)
        self._thread.start()
        return self.preview()

    def _run_step(self, step: HornStep) -> None:
        duration = max(step.duration_ms, 20) / 1000.0
        start = time.time()
        end = start + duration
        while time.time() < end and not self._stop.is_set():
            t = (time.time() - start) / duration
            if step.sweep_from_hz is not None and step.sweep_to_hz is not None:
                freq = step.sweep_from_hz + (step.sweep_to_hz - step.sweep_from_hz) * t
            else:
                freq = float(step.frequency_hz or 400.0)
            with self._lock:
                self._level = float(step.level)
                self._frequency_hz = float(freq) if step.level > 0 else 0.0
            time.sleep(0.02)

    def stop(self) -> HornPreview:
        self._stop.set()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=2.0)
        self._thread = None
        self._playing = False
        with self._lock:
            self._level = 0.0
            self._frequency_hz = 0.0
        return self.preview()
