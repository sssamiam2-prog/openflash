"""Interactive BCM / UDS light discovery — find which DIDs flash lamps."""

from __future__ import annotations

import json
import logging
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from openflash.config import settings
from openflash.models.discovery import (
    DiscoveryAssignRequest,
    DiscoveryHit,
    DiscoveryMarkRequest,
    DiscoveryStartRequest,
    DiscoveryStatus,
)
from openflash.services.ford_bcm_uds import (
    DEFAULT_BCM_REQUEST_ID,
    DEFAULT_BCM_RESPONSE_ID,
    DEFAULT_DID_CANDIDATES,
    FordBcmUds,
)

logger = logging.getLogger("openflash.services.light_discovery")
safety = logging.getLogger("openflash.safety")


def _parse_hex_id(value: str | None, default: int) -> int:
    if not value:
        return default
    return int(str(value).replace("0x", "").replace("0X", "").strip(), 16)


def _parse_did(did_hex: str) -> int:
    return int(str(did_hex).replace("0x", "").replace("0X", "").strip(), 16)


class LightDiscoveryService:
    """
    Two modes:
      - return_control: safe sweep (same idea as vehicle.probe_bcm_dids) — no lamp energy
      - flash_test: short-term IOControl ON → hold → OFF/return; user marks if a lamp flashed

    Discovery has its own TX arm so it can run even when the vehicle profile has no
    verified lighting map yet (research / self-mapping).
    """

    def __init__(self, vehicle_control: Any) -> None:
        self._vehicle = vehicle_control
        self._lock = threading.RLock()
        self._armed = False
        self._active = False
        self._mode: str | None = None
        self._queue: list[int] = []
        self._index = 0
        self._hold_ms = 450
        self._settle_ms = 250
        self._awaiting_mark = False
        self._current: dict[str, Any] | None = None
        self._last_pulse: dict[str, Any] | None = None
        self._hits: list[DiscoveryHit] = []
        self._misses: list[str] = []
        self._bcm: FordBcmUds | None = None
        self._message = "Idle — start a discovery session to scan BCM lamp DIDs."
        self._request_id = DEFAULT_BCM_REQUEST_ID
        self._response_id = DEFAULT_BCM_RESPONSE_ID

    # ------------------------------------------------------------------ status
    def status(self) -> DiscoveryStatus:
        with self._lock:
            return DiscoveryStatus(
                active=self._active,
                mode=self._mode,
                armed=self._armed,
                queue_total=len(self._queue),
                queue_index=self._index,
                current=self._current,
                last_pulse=self._last_pulse,
                awaiting_mark=self._awaiting_mark,
                hits=list(self._hits),
                misses=list(self._misses),
                message=self._message,
                hold_ms=self._hold_ms,
                settle_ms=self._settle_ms,
            )

    # ------------------------------------------------------------------- start
    def start(self, req: DiscoveryStartRequest) -> DiscoveryStatus:
        if not req.acknowledge_risk or not req.acknowledge_legal:
            raise PermissionError(
                "Both acknowledge_risk and acknowledge_legal must be true to run light discovery."
            )
        adapter = getattr(self._vehicle, "_adapter", None)
        if not adapter or not getattr(adapter, "connected", False):
            raise RuntimeError("Connect an OBD adapter before starting light discovery.")

        with self._lock:
            if self._active:
                raise RuntimeError("Discovery already running — stop it first.")

            self._request_id = _parse_hex_id(req.request_id, DEFAULT_BCM_REQUEST_ID)
            self._response_id = _parse_hex_id(req.response_id, DEFAULT_BCM_RESPONSE_ID)
            # Prefer IDs from loaded lighting map when not overridden
            try:
                lighting_map = self._vehicle.get_map()
                if not req.request_id:
                    self._request_id = _parse_hex_id(
                        lighting_map.uds.bcm_request_id, DEFAULT_BCM_REQUEST_ID
                    )
                if not req.response_id:
                    self._response_id = _parse_hex_id(
                        lighting_map.uds.bcm_response_id, DEFAULT_BCM_RESPONSE_ID
                    )
            except Exception:
                pass

            self._queue = self._build_queue(req)
            if not self._queue:
                raise RuntimeError(
                    "No DIDs to test. Run return_control discovery first, or choose "
                    "source=candidates / supply custom_dids."
                )

            if hasattr(adapter, "set_vehicle_tx_allowed"):
                adapter.set_vehicle_tx_allowed(True)

            try:
                from openflash.hardware.base import BusMode

                if hasattr(adapter, "set_bus"):
                    adapter.set_bus(BusMode.HS_CAN)
            except Exception:
                logger.exception("Failed to force HS-CAN for discovery")

            self._bcm = FordBcmUds(
                adapter, request_id=self._request_id, response_id=self._response_id
            )
            if not self._bcm.open_extended_session(vehicle_session=True):
                if hasattr(adapter, "set_vehicle_tx_allowed"):
                    adapter.set_vehicle_tx_allowed(False)
                raise RuntimeError(
                    f"BCM did not accept extended session on 0x{self._request_id:03X}. "
                    "Key RUN, HS-CAN, and gateway must allow body diagnostics."
                )

            self._armed = True
            self._active = True
            self._mode = req.mode
            self._index = 0
            self._hold_ms = req.hold_ms
            self._settle_ms = req.settle_ms
            self._awaiting_mark = False
            self._current = None
            self._last_pulse = None
            self._hits = []
            self._misses = []
            self._message = (
                f"Discovery ARMED ({req.mode}) — {len(self._queue)} DIDs queued. "
                "Use Pulse next; watch exterior lamps on private property."
            )
            safety.warning(
                "LIGHT DISCOVERY ARMED mode=%s dids=%s req=%03X resp=%03X",
                req.mode,
                len(self._queue),
                self._request_id,
                self._response_id,
            )
            self._set_current_from_index()
            return self.status()

    def _build_queue(self, req: DiscoveryStartRequest) -> list[int]:
        limit = max(1, req.limit)
        if req.source == "custom":
            return [_parse_did(d) for d in req.custom_dids][:limit]
        if req.source == "candidates":
            return list(DEFAULT_DID_CANDIDATES)[:limit]
        # discovered — from bcm_lighting_dids.json or last vehicle probe
        dids: list[int] = []
        path = self._did_path()
        if path.exists():
            try:
                doc = json.loads(path.read_text(encoding="utf-8"))
                for hit in doc.get("discovered") or []:
                    hx = hit.get("did_hex") or hit.get("did")
                    if hx is not None:
                        dids.append(int(str(hx), 16) if isinstance(hx, str) else int(hx))
            except Exception:
                logger.exception("Failed reading discovered DIDs")
        probe = getattr(self._vehicle, "_last_probe", None) or {}
        for hit in probe.get("hits") or []:
            hx = hit.get("did_hex")
            if hx:
                dids.append(_parse_did(hx))
        # unique preserve order
        seen: set[int] = set()
        out: list[int] = []
        for d in dids:
            if d not in seen:
                seen.add(d)
                out.append(d)
        if not out and req.mode == "return_control":
            return list(DEFAULT_DID_CANDIDATES)[:limit]
        return out[:limit]

    def _did_path(self) -> Path:
        # Prefer vehicle catalog folder when available
        vid = None
        try:
            if self._vehicle.vehicles:
                vid = self._vehicle.vehicles.active_id()
        except Exception:
            vid = None
        if not vid:
            try:
                vid = self._vehicle.get_map().vehicle
            except Exception:
                vid = "unknown"
        # Normalize common map vehicle keys to folder ids
        folder = str(vid)
        if folder == "2019_ford_f150_lariat":
            folder = "ford_f150_2019"
        return settings.config_dir / "vehicles" / folder / "bcm_lighting_dids.json"

    def _set_current_from_index(self) -> None:
        if 0 <= self._index < len(self._queue):
            did = self._queue[self._index]
            self._current = {
                "index": self._index,
                "did": did,
                "did_hex": f"{did:04X}",
                "remaining": len(self._queue) - self._index,
            }
        else:
            self._current = None

    # ------------------------------------------------------------------- pulse
    def pulse_next(self, *, repeats: int = 1) -> DiscoveryStatus:
        repeats = max(1, min(8, int(repeats or 1)))
        with self._lock:
            if not self._active or not self._armed or not self._bcm:
                raise RuntimeError("Start a discovery session first.")
            if self._awaiting_mark:
                raise RuntimeError("Report the previous trigger first (which lamp, or no flash observed).")
            if self._index >= len(self._queue):
                self._message = "Queue finished — stop discovery or restart with a new source."
                return self.status()

            did = self._queue[self._index]
            self._set_current_from_index()
            mode = self._mode or "flash_test"

            if mode == "return_control":
                result = self._bcm.probe_io_support(did, vehicle_session=True)
                self._last_pulse = {
                    "did_hex": f"{did:04X}",
                    "mode": mode,
                    "supported": bool(result.get("supported")),
                    "response": result.get("response"),
                    "at": datetime.now(timezone.utc).isoformat(),
                }
                # Auto-mark for return_control: supported → hit (no channel yet)
                if result.get("supported"):
                    self._hits.append(
                        DiscoveryHit(
                            did=did,
                            did_hex=f"{did:04X}",
                            notes="returnControl accepted (lamp not energized)",
                            at=datetime.now(timezone.utc),
                            response=result.get("response"),
                        )
                    )
                else:
                    self._misses.append(f"{did:04X}")
                self._index += 1
                self._set_current_from_index()
                self._awaiting_mark = False
                self._message = (
                    f"Checked 0x{did:04X} — "
                    + ("SUPPORTED" if result.get("supported") else "no")
                    + f". Next: {self._current['did_hex'] if self._current else 'done'}."
                )
                self._persist()
                return self.status()

            # flash_test — ON/OFF flashes so the walker can spot the lamp
            safety.warning(
                "DISCOVERY FLASH PULSE DID=0x%04X hold_ms=%s repeats=%s",
                did,
                self._hold_ms,
                repeats,
            )
            on_ok = False
            off_ok = False
            ret_ok = False
            for _ in range(repeats):
                on_ok = self._bcm.io_control(did, on=True, vehicle_session=True)
                time.sleep(self._hold_ms / 1000.0)
                off_ok = self._bcm.io_control(did, on=False, vehicle_session=True)
                ret_ok = self._bcm.return_control(did, vehicle_session=True)
                time.sleep(self._settle_ms / 1000.0)

            self._last_pulse = {
                "did_hex": f"{did:04X}",
                "mode": mode,
                "on_ok": on_ok,
                "off_ok": off_ok,
                "return_ok": ret_ok,
                "hold_ms": self._hold_ms,
                "repeats": repeats,
                "at": datetime.now(timezone.utc).isoformat(),
            }
            self._awaiting_mark = True
            self._message = (
                f"Triggered 0x{did:04X} ×{repeats} "
                f"({self._hold_ms} ms on each). "
                "Walk the truck — pick which lamp flashed, or No flash observed."
            )
            return self.status()

    def replay_current(self, *, repeats: int = 1) -> DiscoveryStatus:
        """Re-run ON/OFF flashes for the DID waiting on a report (does not advance)."""
        repeats = max(1, min(8, int(repeats or 1)))
        with self._lock:
            if not self._active or not self._armed or not self._bcm:
                raise RuntimeError("Start a discovery session first.")
            if not self._awaiting_mark or not self._last_pulse:
                raise RuntimeError("Nothing to replay — send a trigger first.")
            if (self._mode or "") != "flash_test":
                raise RuntimeError("Replay is only for flash_test mode.")
            did = _parse_did(self._last_pulse["did_hex"])
            safety.warning("DISCOVERY REPLAY DID=0x%04X repeats=%s", did, repeats)
            on_ok = False
            off_ok = False
            ret_ok = False
            for _ in range(repeats):
                on_ok = self._bcm.io_control(did, on=True, vehicle_session=True)
                time.sleep(self._hold_ms / 1000.0)
                off_ok = self._bcm.io_control(did, on=False, vehicle_session=True)
                ret_ok = self._bcm.return_control(did, vehicle_session=True)
                time.sleep(self._settle_ms / 1000.0)
            self._last_pulse = {
                **self._last_pulse,
                "on_ok": on_ok,
                "off_ok": off_ok,
                "return_ok": ret_ok,
                "repeats": repeats,
                "replay": True,
                "at": datetime.now(timezone.utc).isoformat(),
            }
            self._message = (
                f"Replayed 0x{did:04X} ×{repeats}. "
                "Pick which lamp flashed, or No flash observed."
            )
            return self.status()

    # -------------------------------------------------------------------- mark
    def mark(self, req: DiscoveryMarkRequest) -> DiscoveryStatus:
        with self._lock:
            if not self._active:
                raise RuntimeError("No active discovery session.")
            if not self._awaiting_mark and (self._mode or "") == "flash_test":
                raise RuntimeError("Nothing to mark — pulse a DID first.")
            if self._index >= len(self._queue) and not self._awaiting_mark:
                raise RuntimeError("Queue already finished.")

            did = self._queue[self._index] if self._index < len(self._queue) else None
            if did is None and self._last_pulse:
                did = _parse_did(self._last_pulse["did_hex"])
            if did is None:
                raise RuntimeError("No current DID to mark.")

            if req.result == "hit":
                if not req.channel:
                    raise ValueError("channel is required when marking a hit.")
                self._hits.append(
                    DiscoveryHit(
                        did=did,
                        did_hex=f"{did:04X}",
                        channel=req.channel,
                        notes=req.notes or "User confirmed lamp flash",
                        at=datetime.now(timezone.utc),
                        response=(self._last_pulse or {}).get("response"),
                    )
                )
                self._message = f"Hit: 0x{did:04X} → {req.channel}"
            elif req.result == "miss":
                self._misses.append(f"{did:04X}")
                self._message = f"Miss: 0x{did:04X}"
            else:
                self._message = f"Skipped: 0x{did:04X}"

            self._awaiting_mark = False
            self._index += 1
            self._set_current_from_index()
            if self._current:
                self._message += f" — next 0x{self._current['did_hex']}"
            else:
                self._message += " — queue complete. Stop to save, or Assign hits to the map."
            self._persist()
            auto = bool(getattr(req, "auto_pulse_next", False))
            if (
                auto
                and self._mode == "flash_test"
                and self._current is not None
                and not self._awaiting_mark
            ):
                # Release lock before pulse (pulse_next takes the lock)
                pass
            else:
                return self.status()

        if bool(getattr(req, "auto_pulse_next", False)):
            try:
                reps = int((self._last_pulse or {}).get("repeats") or 1)
                return self.pulse_next(repeats=reps)
            except RuntimeError:
                return self.status()
        return self.status()

    # ------------------------------------------------------------------ assign
    def assign_hit(self, req: DiscoveryAssignRequest) -> dict[str, Any]:
        """Promote a confirmed DID into the vehicle lighting UDS map."""
        updated = self._vehicle.assign_uds_did(
            channel=req.channel,
            did_hex=req.did_hex,
            enable=req.enable,
        )
        # Also write into bcm_lighting_dids assignments
        path = self._did_path()
        doc: dict[str, Any] = {}
        if path.exists():
            try:
                doc = json.loads(path.read_text(encoding="utf-8"))
            except Exception:
                doc = {}
        assignments = dict(doc.get("assignments") or {})
        assignments[req.channel] = {
            "did_hex": req.did_hex.upper(),
            "enabled": req.enable,
            "confirmed_by": "light_discovery",
            "at": datetime.now(timezone.utc).isoformat(),
        }
        doc["assignments"] = assignments
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(doc, indent=2), encoding="utf-8")
        return {
            "map": updated.model_dump(mode="json"),
            "discovery": self.status().model_dump(mode="json"),
        }

    def run_batch(self, *, max_steps: int = 80) -> DiscoveryStatus:
        """Auto-advance return_control probes (safe — does not energize lamps)."""
        with self._lock:
            if not self._active:
                raise RuntimeError("Start discovery first.")
            if self._mode != "return_control":
                raise RuntimeError("Batch scan is only for return_control mode (safe support sweep).")
        steps = 0
        while steps < max_steps:
            st = self.status()
            if not st.active or st.queue_index >= st.queue_total:
                break
            self.pulse_next()
            steps += 1
        with self._lock:
            self._message = (
                f"Batch scanned {steps} DIDs. Support hits so far: "
                f"{sum(1 for h in self._hits if 'returnControl' in (h.notes or ''))}."
            )
            return self.status()

    # -------------------------------------------------------------------- stop
    def stop(self) -> DiscoveryStatus:
        with self._lock:
            if self._bcm and self._last_pulse:
                try:
                    did = _parse_did(self._last_pulse["did_hex"])
                    self._bcm.io_control(did, on=False, vehicle_session=True)
                    self._bcm.return_control(did, vehicle_session=True)
                except Exception:
                    logger.exception("Failed releasing last discovery DID")

            self._persist()
            adapter = getattr(self._vehicle, "_adapter", None)
            # Only drop TX allow if vehicle lighting is not armed
            try:
                arm = self._vehicle.status().get("arm") or {}
                still_armed = bool(arm.get("armed") and arm.get("lighting_tx_enabled"))
            except Exception:
                still_armed = False
            if adapter and hasattr(adapter, "set_vehicle_tx_allowed") and not still_armed:
                adapter.set_vehicle_tx_allowed(False)

            self._active = False
            self._armed = False
            self._awaiting_mark = False
            self._bcm = None
            self._message = (
                f"Discovery stopped. Hits={len(self._hits)} misses={len(self._misses)}. "
                "Assign hits to channels when ready."
            )
            safety.info(
                "LIGHT DISCOVERY STOPPED hits=%s misses=%s",
                len(self._hits),
                len(self._misses),
            )
            return self.status()

    def _persist(self) -> None:
        path = self._did_path()
        doc: dict[str, Any] = {}
        if path.exists():
            try:
                doc = json.loads(path.read_text(encoding="utf-8"))
            except Exception:
                doc = {}
        # Keep prior discovered support hits; merge flash confirmations separately
        support_hits = [
            {"did": h.did, "did_hex": h.did_hex, "supported": True, "response": h.response}
            for h in self._hits
            if "returnControl" in (h.notes or "")
        ]
        if support_hits:
            existing = {x.get("did_hex"): x for x in (doc.get("discovered") or []) if x.get("did_hex")}
            for h in support_hits:
                existing[h["did_hex"]] = h
            doc["discovered"] = list(existing.values())

        doc["flash_confirmed"] = [
            h.model_dump(mode="json") for h in self._hits if "returnControl" not in (h.notes or "")
        ]
        doc["last_discovery_at"] = datetime.now(timezone.utc).isoformat()
        doc["last_discovery_mode"] = self._mode
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(doc, indent=2), encoding="utf-8")
