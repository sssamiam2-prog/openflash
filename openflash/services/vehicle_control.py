"""Vehicle lighting arming + steering-wheel gesture toggle.

Safety
------
* Defaults to simulation (no TX).
* Arming requires explicit risk + legal acknowledgements.
* Does not bypass gateways or rewrite module configs — only sends frames from
  the user-configured lighting map while armed.
* Horn TX stays off in this revision.
"""

from __future__ import annotations

import json
import logging
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import TYPE_CHECKING, Any, Callable

from openflash.config import settings
from openflash.models.can_message import CANMessage
from openflash.models.vehicle_control import (
    GestureConfig,
    GestureStatus,
    LightingCanMap,
    VehicleArmRequest,
    VehicleArmState,
)

if TYPE_CHECKING:
    from openflash.hardware.base import BaseAdapter
    from openflash.services.lighting import LightingService

logger = logging.getLogger("openflash.services.vehicle_control")
safety = logging.getLogger("openflash.safety")


def _parse_can_id(value: str | int) -> int:
    if isinstance(value, int):
        return value
    text = str(value).strip().lower().replace("0x", "")
    return int(text, 16)


def _parse_data_hex(data_hex: str) -> bytes:
    parts = data_hex.replace(",", " ").split()
    return bytes(int(p, 16) for p in parts if p)


class VehicleControlService:
    def __init__(self, lighting: LightingService) -> None:
        self.lighting = lighting
        self._lock = threading.RLock()
        self._arm = VehicleArmState()
        self._adapter: BaseAdapter | None = None
        self._map_path = settings.config_dir / "f150_2019_lighting_map.json"
        self._gesture_path = settings.config_dir / "gesture_config.json"
        self._defaults_gesture = settings.config_dir / "gesture_defaults.json"
        self._lighting_map = self._load_map()
        self._gesture = self._load_gesture()
        self._learning = False
        self._press_times: list[float] = []
        self._last_toggle = 0.0
        self._last_event = ""
        self._recent_candidate: dict[str, Any] | None = None
        self._tx_thread: threading.Thread | None = None
        self._tx_stop = threading.Event()
        self._last_tx_channels: dict[str, float] = {}
        self._on_status: list[Callable[[], None]] = []

    # ----------------------------------------------------------------- load/save
    def _load_map(self) -> LightingCanMap:
        if self._map_path.exists():
            return LightingCanMap.model_validate_json(self._map_path.read_text(encoding="utf-8"))
        return LightingCanMap()

    def _load_gesture(self) -> GestureConfig:
        path = self._gesture_path if self._gesture_path.exists() else self._defaults_gesture
        if path.exists():
            return GestureConfig.model_validate_json(path.read_text(encoding="utf-8"))
        return GestureConfig()

    def save_gesture(self, config: GestureConfig) -> GestureConfig:
        self._gesture = config
        self._gesture_path.write_text(config.model_dump_json(indent=2), encoding="utf-8")
        safety.info("Gesture config saved presses=%s", config.presses_to_toggle)
        return self._gesture

    def save_map(self, lighting_map: LightingCanMap) -> LightingCanMap:
        self._lighting_map = lighting_map
        self._map_path.write_text(lighting_map.model_dump_json(indent=2), encoding="utf-8")
        safety.info("Lighting CAN map saved vehicle=%s", lighting_map.vehicle)
        return self._lighting_map

    def get_map(self) -> LightingCanMap:
        return self._lighting_map

    def assign_channel_frame(
        self,
        channel: str,
        state: str,
        can_id: str,
        data_hex: str,
        extended: bool = False,
        replace: bool = True,
        comment: str = "",
    ) -> LightingCanMap:
        from openflash.models.vehicle_control import CanFrameSpec, ChannelFrameMap

        if channel not in self._lighting_map.channels:
            raise KeyError(f"Unknown lighting channel: {channel}")
        if state not in {"on", "off"}:
            raise ValueError("state must be 'on' or 'off'")
        frame = CanFrameSpec(
            can_id=can_id.strip(),
            data_hex=data_hex.strip(),
            extended=bool(extended),
            comment=comment or f"Captured for {channel} {state}",
        )
        ch = self._lighting_map.channels[channel]
        # Ensure ChannelFrameMap instance
        if not isinstance(ch, ChannelFrameMap):
            ch = ChannelFrameMap.model_validate(ch)
            self._lighting_map.channels[channel] = ch
        target = list(ch.on if state == "on" else ch.off)
        if replace:
            target = [frame]
        else:
            target.append(frame)
        if state == "on":
            ch.on = target
        else:
            ch.off = target
        return self.save_map(self._lighting_map)

    def get_gesture(self) -> GestureConfig:
        return self._gesture

    # ------------------------------------------------------------------- adapter
    def bind_adapter(self, adapter: BaseAdapter | None) -> None:
        self._adapter = adapter
        if adapter is None and self._arm.armed:
            self.disarm("Adapter disconnected — vehicle control disarmed")

    # --------------------------------------------------------------------- arming
    def status(self) -> dict[str, Any]:
        configured = self._channels_configured()
        return {
            "arm": self._arm.model_dump(mode="json"),
            "gesture": self.gesture_status().model_dump(mode="json"),
            "map": {
                "vehicle": self._lighting_map.vehicle,
                "preferred_bus": self._lighting_map.preferred_bus,
                "configured_channels": configured,
                "total_channels": len(self._lighting_map.channels),
                "ready_for_tx": len(configured) > 0,
            },
            "warnings": [
                "Arming enables CAN transmits from your lighting map to the connected adapter.",
                "Confirm local laws before using flashing exterior lights on public roads.",
                "Populate config/f150_2019_lighting_map.json with frames captured from YOUR truck.",
                "Horn remains simulation-only in this build.",
            ],
        }

    def _channels_configured(self) -> list[str]:
        out = []
        for name, ch in self._lighting_map.channels.items():
            if ch.on or ch.off:
                out.append(name)
        return sorted(out)

    def arm(self, req: VehicleArmRequest) -> VehicleArmState:
        if not req.acknowledge_risk or not req.acknowledge_legal:
            raise PermissionError(
                "Both acknowledge_risk and acknowledge_legal must be true to arm vehicle lighting TX."
            )
        if not self._adapter or not self._adapter.connected:
            raise RuntimeError("Connect an adapter (vLinker FD / ELM) before arming vehicle control.")
        if req.enable_lighting_tx and not self._channels_configured():
            raise RuntimeError(
                "Lighting CAN map has no frames yet. Capture/configure "
                "config/f150_2019_lighting_map.json before arming TX."
            )
        if req.enable_horn_tx:
            raise PermissionError("Horn TX is not enabled in this build (simulation only).")

        # Enable adapter TX gate
        if hasattr(self._adapter, "set_vehicle_tx_allowed"):
            self._adapter.set_vehicle_tx_allowed(True)  # type: ignore[attr-defined]

        self._arm = VehicleArmState(
            armed=True,
            lighting_tx_enabled=bool(req.enable_lighting_tx),
            horn_tx_enabled=False,
            armed_at=datetime.now(timezone.utc),
            message="Vehicle lighting TX ARMED — steering-wheel gesture can start/stop the bound pattern.",
        )
        safety.warning(
            "VEHICLE LIGHTING TX ARMED adapter=%s channels=%s",
            getattr(self._adapter, "adapter_type", "?"),
            self._channels_configured(),
        )
        self._start_tx_loop()
        return self._arm

    def disarm(self, reason: str = "Disarmed by user") -> VehicleArmState:
        self._stop_tx_loop()
        if self._adapter and hasattr(self._adapter, "set_vehicle_tx_allowed"):
            self._adapter.set_vehicle_tx_allowed(False)  # type: ignore[attr-defined]
        try:
            self.lighting.stop()
            self.lighting.all_off()
        except Exception:
            logger.exception("Lighting stop during disarm")
        self._arm = VehicleArmState(armed=False, message=reason)
        self._last_tx_channels = {}
        safety.info("Vehicle lighting TX disarmed: %s", reason)
        return self._arm

    # ------------------------------------------------------------------- gesture
    def gesture_status(self) -> GestureStatus:
        return GestureStatus(
            learning=self._learning,
            press_count=len(self._press_times),
            last_press_at=None,
            last_event=self._last_event,
            config=self._gesture,
            recent_candidate=self._recent_candidate,
        )

    def start_learn(self) -> GestureStatus:
        self._learning = True
        self._recent_candidate = None
        self._last_event = "Learning — press the steering-wheel button now"
        safety.info("Gesture learn mode started")
        return self.gesture_status()

    def stop_learn(self, save: bool = False) -> GestureStatus:
        self._learning = False
        if save and self._recent_candidate:
            self._gesture.learned.can_id = self._recent_candidate.get("can_id")
            self._gesture.learned.can_id_hex = self._recent_candidate.get("can_id_hex")
            self._gesture.learned.data_hex = self._recent_candidate.get("data_hex")
            self.save_gesture(self._gesture)
            self._last_event = f"Saved button {self._gesture.learned.can_id_hex} {self._gesture.learned.data_hex}"
        else:
            self._last_event = "Learn cancelled"
        return self.gesture_status()

    def bind_pattern(self, pattern_id: str | None, pattern_name: str | None = None) -> GestureConfig:
        self._gesture.bound_pattern_id = pattern_id
        self._gesture.bound_pattern_name = pattern_name
        return self.save_gesture(self._gesture)

    def on_can_message(self, msg: CANMessage) -> None:
        """Called from monitor ingest path."""
        if self._learning:
            # Prefer MS-CAN-ish / any during learn; keep latest candidate
            self._recent_candidate = {
                "can_id": msg.can_id,
                "can_id_hex": msg.can_id_hex,
                "data_hex": msg.data_hex,
                "bus": msg.bus.value if hasattr(msg.bus, "value") else str(msg.bus),
                "ts": datetime.now(timezone.utc).isoformat(),
            }
            self._last_event = f"Candidate {msg.can_id_hex} [{msg.data_hex}]"
            return

        if not self._gesture.enabled:
            return
        learned = self._gesture.learned
        if learned.can_id is None:
            return
        if self._gesture.bus != "ANY":
            bus = msg.bus.value if hasattr(msg.bus, "value") else str(msg.bus)
            if bus not in {self._gesture.bus, "UNKNOWN", "SIMULATED"}:
                # Allow UNKNOWN so USB labeling mismatches don't block
                if bus not in {"UNKNOWN"}:
                    pass  # soft: still match on id
        if msg.can_id != learned.can_id:
            return
        if learned.match_mode == "id_and_data" and learned.data_hex:
            if msg.data_hex.replace(" ", "").upper() != learned.data_hex.replace(" ", "").upper():
                return

        now = time.monotonic()
        self._press_times = [t for t in self._press_times if now - t <= self._gesture.window_ms / 1000.0]
        self._press_times.append(now)
        self._last_event = f"Button press {len(self._press_times)}/{self._gesture.presses_to_toggle}"
        if len(self._press_times) >= self._gesture.presses_to_toggle:
            if now - self._last_toggle < self._gesture.cooldown_ms / 1000.0:
                self._press_times.clear()
                return
            self._press_times.clear()
            self._last_toggle = now
            self._toggle_bound_pattern()

    def _toggle_bound_pattern(self) -> None:
        pid = self._gesture.bound_pattern_id
        if not pid:
            self._last_event = "Gesture matched but no pattern bound"
            return
        if self.lighting.preview().playing:
            self.lighting.stop()
            if self._arm.armed and self._arm.lighting_tx_enabled:
                self._tx_all_off()
            self._last_event = f"Stopped pattern via steering-wheel gesture ({pid})"
            safety.info(self._last_event)
            return
        try:
            self.lighting.play(pid)
            self._last_event = f"Started pattern via steering-wheel gesture ({pid})"
            safety.info(self._last_event)
        except Exception as exc:
            self._last_event = f"Failed to start pattern: {exc}"
            logger.exception("gesture start failed")

    # -------------------------------------------------------------- TX loop
    def _start_tx_loop(self) -> None:
        self._stop_tx_loop()
        if not self._arm.armed or not self._arm.lighting_tx_enabled:
            return
        self._tx_stop.clear()

        def _loop() -> None:
            interval = max(self._lighting_map.tx_interval_ms, 20) / 1000.0
            while not self._tx_stop.is_set():
                try:
                    self._sync_tx_to_preview()
                except Exception:
                    logger.exception("TX sync error")
                time.sleep(interval)

        self._tx_thread = threading.Thread(target=_loop, name="vehicle-lighting-tx", daemon=True)
        self._tx_thread.start()

    def _stop_tx_loop(self) -> None:
        self._tx_stop.set()
        if self._tx_thread and self._tx_thread.is_alive():
            self._tx_thread.join(timeout=2.0)
        self._tx_thread = None

    def _sync_tx_to_preview(self) -> None:
        if not self._arm.armed or not self._arm.lighting_tx_enabled:
            return
        preview = self.lighting.preview()
        desired = {ch: float(v) for ch, v in preview.lights.items()}
        # Transmit on/off edges + refresh active ons
        for ch, level in desired.items():
            prev = self._last_tx_channels.get(ch, 0.0)
            on_now = level > 0.15
            on_prev = prev > 0.15
            if on_now and not on_prev:
                self._send_channel(ch, True)
            elif not on_now and on_prev:
                self._send_channel(ch, False)
            elif on_now:
                self._send_channel(ch, True)
        self._last_tx_channels = desired

    def _tx_all_off(self) -> None:
        for ch in self._lighting_map.channels:
            self._send_channel(ch, False)
        self._last_tx_channels = {}

    def _send_channel(self, channel: str, turn_on: bool) -> None:
        ch_map = self._lighting_map.channels.get(channel)
        if not ch_map:
            return
        frames = ch_map.on if turn_on else ch_map.off
        if not frames or not self._adapter:
            return
        for frame in frames:
            can_id = _parse_can_id(frame.can_id)
            data = _parse_data_hex(frame.data_hex)
            self._adapter.transmit(
                can_id,
                data,
                extended=frame.extended,
                vehicle_session=True,
            )
