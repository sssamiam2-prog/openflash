"""Vehicle lighting arming + steering-wheel gesture toggle.

Safety
------
* Defaults to simulation (no TX).
* Arming requires explicit risk + legal acknowledgements.
* HS stalk (0x083) drives turns / high beams.
* Park / fog / low beam use BCM UDS 0x2F when DIDs are enabled in the map.
* Horn TX stays off in this revision.
"""

from __future__ import annotations

import json
import logging
import threading
import time
from datetime import datetime, timezone
from typing import TYPE_CHECKING, Any, Callable

from openflash.config import settings
from openflash.models.can_message import CANMessage
from openflash.models.vehicle_control import (
    GestureConfig,
    GestureStatus,
    LightingCanMap,
    UdsChannelDid,
    VehicleArmRequest,
    VehicleArmState,
)
from openflash.services.ford_bcm_uds import (
    CHANNEL_DID_HINTS,
    DEFAULT_DID_CANDIDATES,
    FordBcmUds,
)
from openflash.services.ford_stalk import (
    STALK_CAN_ID,
    STALK_CHANNELS,
    compose_stalk_frame,
    stalk_state_from_lights,
)

if TYPE_CHECKING:
    from openflash.hardware.base import BaseAdapter
    from openflash.services.lighting import LightingService
    from openflash.services.vehicles import VehicleCatalogService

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


def _parse_did(did_hex: str | None) -> int | None:
    if not did_hex:
        return None
    text = str(did_hex).strip().lower().replace("0x", "")
    if not text:
        return None
    return int(text, 16)


class VehicleControlService:
    def __init__(
        self,
        lighting: LightingService,
        vehicles: VehicleCatalogService | None = None,
    ) -> None:
        self.lighting = lighting
        self.vehicles = vehicles
        self._lock = threading.RLock()
        self._arm = VehicleArmState()
        self._adapter: BaseAdapter | None = None
        self._map_path = settings.config_dir / "f150_2019_lighting_map.json"
        self._gesture_path = settings.config_dir / "gesture_config.json"
        self._defaults_gesture = settings.config_dir / "gesture_defaults.json"
        self._did_path = (
            settings.config_dir / "vehicles" / "ford_f150_2019" / "bcm_lighting_dids.json"
        )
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
        self._last_stalk: tuple[int, int] | None = None
        self._uds_active: dict[str, bool] = {}
        self._bcm: FordBcmUds | None = None
        self._on_status: list[Callable[[], None]] = []
        self._last_probe: dict[str, Any] | None = None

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
        ch.method = "raw"
        return self.save_map(self._lighting_map)

    def assign_uds_did(self, channel: str, did_hex: str, *, enable: bool = True) -> LightingCanMap:
        did_hex = did_hex.strip().upper().replace("0X", "")
        _parse_did(did_hex)  # validate
        found = False
        for entry in self._lighting_map.uds.channels:
            if entry.channel == channel:
                entry.did_hex = did_hex
                entry.enabled = enable
                found = True
                break
        if not found:
            self._lighting_map.uds.channels.append(
                UdsChannelDid(
                    channel=channel,
                    did_hex=did_hex,
                    enabled=enable,
                    label=CHANNEL_DID_HINTS.get(channel, channel),
                )
            )
        if channel in self._lighting_map.channels:
            self._lighting_map.channels[channel].method = "uds"
        self._persist_did_assignment(channel, did_hex, enable)
        return self.save_map(self._lighting_map)

    def _persist_did_assignment(self, channel: str, did_hex: str, enable: bool) -> None:
        doc: dict[str, Any] = {}
        if self._did_path.exists():
            try:
                doc = json.loads(self._did_path.read_text(encoding="utf-8"))
            except Exception:
                doc = {}
        assignments = dict(doc.get("assignments") or {})
        assignments[channel] = {"did_hex": did_hex, "enabled": enable}
        doc["assignments"] = assignments
        doc.setdefault("vehicle", "ford_f150_2019")
        self._did_path.parent.mkdir(parents=True, exist_ok=True)
        self._did_path.write_text(json.dumps(doc, indent=2), encoding="utf-8")

    def get_gesture(self) -> GestureConfig:
        return self._gesture

    # ------------------------------------------------------------------- adapter
    def bind_adapter(self, adapter: BaseAdapter | None) -> None:
        self._adapter = adapter
        self._bcm = None
        if adapter is None and self._arm.armed:
            self.disarm("Adapter disconnected — vehicle control disarmed")

    def _ensure_bcm(self) -> FordBcmUds | None:
        if not self._adapter:
            return None
        if self._bcm is None:
            req = _parse_can_id(self._lighting_map.uds.bcm_request_id)
            resp = _parse_can_id(self._lighting_map.uds.bcm_response_id)
            self._bcm = FordBcmUds(self._adapter, request_id=req, response_id=resp)
        return self._bcm

    # --------------------------------------------------------------------- arming
    def _active_capability(self) -> dict[str, Any]:
        if not self.vehicles:
            return {"obd_lighting_tx": True, "status": "partial", "summary": ""}
        try:
            return self.vehicles.get().get("capability_banner") or {}
        except Exception:
            return {"obd_lighting_tx": False, "status": "unsupported", "summary": "Vehicle profile unavailable."}

    def status(self) -> dict[str, Any]:
        configured = self._channels_configured()
        uds_ready = [
            e.channel
            for e in self._lighting_map.uds.channels
            if e.enabled and e.did_hex
        ]
        stalk_ready = list(self._lighting_map.stalk.channels) if self._lighting_map.stalk.enabled else []
        caps = self._active_capability()
        return {
            "arm": self._arm.model_dump(mode="json"),
            "gesture": self.gesture_status().model_dump(mode="json"),
            "capability": caps,
            "map": {
                "vehicle": self._lighting_map.vehicle,
                "preferred_bus": self._lighting_map.preferred_bus,
                "configured_channels": configured,
                "stalk_channels": stalk_ready,
                "uds_channels": uds_ready,
                "total_channels": len(self._lighting_map.channels),
                "ready_for_tx": len(configured) > 0 and bool(caps.get("obd_lighting_tx")),
                "tx_interval_ms": self._lighting_map.tx_interval_ms,
            },
            "probe": self._last_probe,
            "warnings": [
                "Arming enables CAN transmits only for vehicles with a verified OBD lighting map.",
                "Confirm local laws before using flashing exterior lights on public roads.",
                "Horn remains simulation-only in this build.",
            ],
        }

    def _channels_configured(self) -> list[str]:
        out: set[str] = set()
        if self._lighting_map.stalk.enabled:
            out.update(self._lighting_map.stalk.channels)
        for entry in self._lighting_map.uds.channels:
            if entry.enabled and entry.did_hex:
                out.add(entry.channel)
        for name, ch in self._lighting_map.channels.items():
            if ch.method == "raw" and (ch.on or ch.off):
                out.add(name)
            elif ch.on or ch.off:
                # legacy raw frames still count unless method is uds/stalk without frames needed
                if ch.method in {"auto", "raw"} and (ch.on or ch.off):
                    out.add(name)
        return sorted(out)

    def arm(self, req: VehicleArmRequest) -> VehicleArmState:
        if not req.acknowledge_risk or not req.acknowledge_legal:
            raise PermissionError(
                "Both acknowledge_risk and acknowledge_legal must be true to arm vehicle lighting TX."
            )
        caps = self._active_capability()
        if not caps.get("obd_lighting_tx"):
            summary = caps.get("summary") or "This vehicle has no OBD lighting TX map in OpenFlash."
            raise PermissionError(
                f"Cannot arm lighting TX for the selected vehicle. {summary}"
            )
        if not self._adapter or not self._adapter.connected:
            raise RuntimeError("Connect an adapter (vLinker FD / ELM) before arming vehicle control.")
        if req.enable_lighting_tx and not self._channels_configured():
            raise RuntimeError(
                "Lighting map has no TX-ready channels. Stalk turns/highs should be present in "
                "config/f150_2019_lighting_map.json."
            )
        if req.enable_horn_tx:
            raise PermissionError("Horn TX is not enabled in this build (simulation only).")

        if hasattr(self._adapter, "set_vehicle_tx_allowed"):
            self._adapter.set_vehicle_tx_allowed(True)  # type: ignore[attr-defined]

        # Prefer HS for stalk / BCM diagnostics
        try:
            from openflash.hardware.base import BusMode

            if hasattr(self._adapter, "set_bus"):
                self._adapter.set_bus(BusMode.HS_CAN)
        except Exception:
            logger.exception("Failed to force HS-CAN on arm")

        self._arm = VehicleArmState(
            armed=True,
            lighting_tx_enabled=bool(req.enable_lighting_tx),
            horn_tx_enabled=False,
            armed_at=datetime.now(timezone.utc),
            message=(
                "Vehicle lighting TX ARMED — HS stalk (turns/highs) live; "
                "UDS lamps live only when DIDs are enabled."
            ),
        )
        safety.warning(
            "VEHICLE LIGHTING TX ARMED adapter=%s channels=%s stalk=%s uds=%s",
            getattr(self._adapter, "adapter_type", "?"),
            self._channels_configured(),
            self._lighting_map.stalk.channels,
            [e.channel for e in self._lighting_map.uds.channels if e.enabled and e.did_hex],
        )
        self._last_stalk = None
        self._uds_active = {}
        self._bcm = None
        self._start_tx_loop()
        return self._arm

    def disarm(self, reason: str = "Disarmed by user") -> VehicleArmState:
        self._stop_tx_loop()
        try:
            self._release_uds_all()
        except Exception:
            logger.exception("UDS release during disarm")
        try:
            self._tx_stalk_idle_best_effort()
        except Exception:
            logger.exception("Stalk idle during disarm")
        if self._adapter and hasattr(self._adapter, "set_vehicle_tx_allowed"):
            self._adapter.set_vehicle_tx_allowed(False)  # type: ignore[attr-defined]
        try:
            self.lighting.stop()
            self.lighting.all_off()
        except Exception:
            logger.exception("Lighting stop during disarm")
        self._arm = VehicleArmState(armed=False, message=reason)
        self._last_tx_channels = {}
        self._last_stalk = None
        self._uds_active = {}
        self._bcm = None
        safety.info("Vehicle lighting TX disarmed: %s", reason)
        return self._arm

    def _tx_stalk_idle_best_effort(self) -> None:
        if not self._adapter or not getattr(self._adapter, "_vehicle_tx_allowed", False):
            return
        base = _parse_data_hex(self._lighting_map.stalk.base_data_hex)
        data = compose_stalk_frame(turn=0, hi_flash=0, base=base)
        can_id = _parse_can_id(self._lighting_map.stalk.can_id) if self._lighting_map.stalk.can_id else STALK_CAN_ID
        self._adapter.transmit(can_id, data, vehicle_session=True)

    def _release_uds_all(self) -> None:
        bcm = self._ensure_bcm()
        if not bcm or not self._adapter:
            return
        if not getattr(self._adapter, "_vehicle_tx_allowed", False):
            return
        for entry in self._lighting_map.uds.channels:
            did = _parse_did(entry.did_hex)
            if not did or not entry.enabled:
                continue
            try:
                bcm.return_control(did, vehicle_session=True)
            except Exception:
                logger.exception("return_control failed for %s", entry.channel)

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

        # 1) Merged stalk frame for turns + high beams
        if self._lighting_map.stalk.enabled:
            self._tx_stalk(desired)

        # 2) UDS channels on edges / refresh
        if self._lighting_map.uds.enabled:
            self._tx_uds(desired)

        # 3) Raw per-channel frames (legacy / manual assigns)
        for ch, level in desired.items():
            if ch in STALK_CHANNELS and self._lighting_map.stalk.enabled:
                continue
            if self._uds_entry(ch) and self._uds_entry(ch).enabled and self._uds_entry(ch).did_hex:
                continue
            prev = self._last_tx_channels.get(ch, 0.0)
            on_now = level > 0.15
            on_prev = prev > 0.15
            if on_now and not on_prev:
                self._send_raw_channel(ch, True)
            elif not on_now and on_prev:
                self._send_raw_channel(ch, False)
            elif on_now:
                self._send_raw_channel(ch, True)

        self._last_tx_channels = desired

    def _tx_stalk(self, lights: dict[str, float]) -> None:
        if not self._adapter:
            return
        st = stalk_state_from_lights(lights)
        key = (st.turn, st.hi_flash)
        # Always refresh while any stalk channel active; send idle once on release
        active = key != (0, 0)
        if not active and self._last_stalk in (None, (0, 0)):
            self._last_stalk = (0, 0)
            return
        base = _parse_data_hex(self._lighting_map.stalk.base_data_hex)
        data = compose_stalk_frame(turn=st.turn, hi_flash=st.hi_flash, base=base)
        can_id = _parse_can_id(self._lighting_map.stalk.can_id)
        self._adapter.transmit(can_id, data, vehicle_session=True)
        self._last_stalk = key

    def _uds_entry(self, channel: str) -> UdsChannelDid | None:
        for e in self._lighting_map.uds.channels:
            if e.channel == channel:
                return e
        return None

    def _tx_uds(self, lights: dict[str, float]) -> None:
        bcm = self._ensure_bcm()
        if not bcm:
            return
        for entry in self._lighting_map.uds.channels:
            did = _parse_did(entry.did_hex)
            if not entry.enabled or did is None:
                continue
            on_now = float(lights.get(entry.channel, 0.0) or 0.0) > 0.15
            was = self._uds_active.get(entry.channel, False)
            if on_now == was and on_now:
                # refresh hold
                try:
                    bcm.io_control(did, on=True, vehicle_session=True)
                except Exception:
                    logger.exception("UDS refresh %s", entry.channel)
                continue
            if on_now == was:
                continue
            try:
                ok = bcm.io_control(did, on=on_now, vehicle_session=True)
                if ok or on_now:
                    self._uds_active[entry.channel] = on_now
                if not on_now:
                    bcm.return_control(did, vehicle_session=True)
                    self._uds_active[entry.channel] = False
            except Exception:
                logger.exception("UDS IOControl %s", entry.channel)

    def _tx_all_off(self) -> None:
        idle = {ch: 0.0 for ch in self._last_tx_channels}
        idle.update({c: 0.0 for c in self._lighting_map.channels})
        if self._lighting_map.stalk.enabled:
            self._tx_stalk(idle)
        if self._lighting_map.uds.enabled:
            self._tx_uds(idle)
        for ch in self._lighting_map.channels:
            self._send_raw_channel(ch, False)
        self._last_tx_channels = {}
        self._last_stalk = (0, 0)
        self._uds_active = {}

    def _send_raw_channel(self, channel: str, turn_on: bool) -> None:
        ch_map = self._lighting_map.channels.get(channel)
        if not ch_map or not self._adapter:
            return
        if ch_map.method in {"stalk", "uds"}:
            return
        frames = ch_map.on if turn_on else ch_map.off
        if not frames:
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

    # -------------------------------------------------------------- UDS probe
    def probe_bcm_dids(
        self,
        *,
        candidates: list[int] | None = None,
        limit: int = 120,
    ) -> dict[str, Any]:
        """Sweep candidate DIDs with 0x2F returnControl (should not light lamps)."""
        if not self._arm.armed or not self._arm.lighting_tx_enabled:
            raise PermissionError("Arm vehicle lighting TX before probing BCM DIDs.")
        if not self._adapter or not self._adapter.connected:
            raise RuntimeError("Adapter not connected")
        bcm = self._ensure_bcm()
        if not bcm:
            raise RuntimeError("BCM UDS client unavailable")
        if not bcm.open_extended_session(vehicle_session=True):
            raise RuntimeError(
                "BCM did not accept extended diagnostic session on 0x726. "
                "Confirm HS-CAN, key RUN, and that the gateway allows body diagnostics."
            )
        pool = list(candidates or DEFAULT_DID_CANDIDATES)[: max(1, limit)]
        hits: list[dict[str, Any]] = []
        checked = 0
        for did in pool:
            checked += 1
            try:
                result = bcm.probe_io_support(did, vehicle_session=True)
            except Exception as exc:
                result = {"did": did, "did_hex": f"{did:04X}", "supported": False, "error": str(exc)}
            if result.get("supported"):
                hits.append(result)
            # Keep session alive periodically
            if checked % 20 == 0:
                bcm.tester_present(vehicle_session=True)
        self._last_probe = {
            "checked": checked,
            "hits": hits,
            "at": datetime.now(timezone.utc).isoformat(),
        }
        # Persist discoveries
        doc: dict[str, Any] = {}
        if self._did_path.exists():
            try:
                doc = json.loads(self._did_path.read_text(encoding="utf-8"))
            except Exception:
                doc = {}
        doc["discovered"] = hits
        doc["last_probe_at"] = self._last_probe["at"]
        self._did_path.parent.mkdir(parents=True, exist_ok=True)
        self._did_path.write_text(json.dumps(doc, indent=2), encoding="utf-8")
        safety.info("BCM DID probe checked=%s hits=%s", checked, len(hits))
        return self._last_probe
