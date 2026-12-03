"""Ford BdyCM (BCM) UDS helpers over raw CAN / ISO-TP single frames.

Commercial OBD light flashers drive park / fog / low beam with the same class of
diagnostic IOControl (UDS 0x2F) a dealer tool uses — not by spoofing the LIN
headlamp switch. Exact Ford DIDs are vehicle/firmware specific and are stored
in config/vehicles/.../bcm_lighting_dids.json after discovery or manual entry.
"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from typing import Any, Protocol

logger = logging.getLogger("openflash.services.ford_bcm_uds")
safety = logging.getLogger("openflash.safety")

# Physical addressing used by FORScan / IDS family tools for F-150 BdyCM.
DEFAULT_BCM_REQUEST_ID = 0x726
DEFAULT_BCM_RESPONSE_ID = 0x72E

UDS_SESSION_EXTENDED = 0x03
UDS_TESTER_PRESENT = 0x3E
UDS_IOC_RETURN = 0x00
UDS_IOC_SHORT_TERM = 0x03


class TxRxAdapter(Protocol):
    def transmit(
        self,
        can_id: int,
        data: bytes,
        *,
        bench_isolated: bool = False,
        vehicle_session: bool = False,
        extended: bool = False,
    ) -> None: ...

    def diagnostic_exchange(
        self,
        request_id: int,
        response_id: int,
        payload: bytes,
        *,
        timeout_s: float = 1.0,
        vehicle_session: bool = False,
    ) -> bytes | None: ...


@dataclass
class BcmLampDid:
    channel: str
    did: int | None = None
    enabled: bool = False
    label: str = ""
    notes: str = ""


def isotp_single_frame(uds: bytes) -> bytes:
    if not uds or len(uds) > 7:
        raise ValueError("ISO-TP single frame UDS payload must be 1..7 bytes")
    frame = bytearray(8)
    frame[0] = len(uds) & 0x0F
    frame[1 : 1 + len(uds)] = uds
    return bytes(frame)


def parse_isotp_response(data: bytes) -> bytes | None:
    if not data:
        return None
    pci = data[0]
    frame_type = pci >> 4
    if frame_type == 0:  # single
        length = pci & 0x0F
        if length == 0 or length > 7:
            return None
        return bytes(data[1 : 1 + length])
    return None  # multi-frame not handled in v1


class FordBcmUds:
    def __init__(
        self,
        adapter: TxRxAdapter,
        *,
        request_id: int = DEFAULT_BCM_REQUEST_ID,
        response_id: int = DEFAULT_BCM_RESPONSE_ID,
    ) -> None:
        self.adapter = adapter
        self.request_id = request_id
        self.response_id = response_id
        self._session_open = False
        self._last_tp = 0.0

    def _exchange(self, uds: bytes, *, vehicle_session: bool) -> bytes | None:
        frame = isotp_single_frame(uds)
        raw = self.adapter.diagnostic_exchange(
            self.request_id,
            self.response_id,
            frame,
            timeout_s=1.2,
            vehicle_session=vehicle_session,
        )
        if raw is None:
            return None
        return parse_isotp_response(raw) if len(raw) == 8 or (raw and raw[0] >> 4 == 0) else raw

    def open_extended_session(self, *, vehicle_session: bool = True) -> bool:
        resp = self._exchange(bytes([0x10, UDS_SESSION_EXTENDED]), vehicle_session=vehicle_session)
        ok = bool(resp and resp[0] == 0x50)
        self._session_open = ok
        if ok:
            self._last_tp = time.monotonic()
            safety.info("BCM extended diagnostic session open (0x726)")
        else:
            safety.warning("BCM extended session failed resp=%s", resp.hex(" ") if resp else None)
        return ok

    def tester_present(self, *, vehicle_session: bool = True) -> None:
        now = time.monotonic()
        if now - self._last_tp < 2.0:
            return
        self._exchange(bytes([UDS_TESTER_PRESENT, 0x00]), vehicle_session=vehicle_session)
        self._last_tp = now

    def io_control(self, did: int, *, on: bool, vehicle_session: bool = True) -> bool:
        """Short-term adjustment ON (01) / OFF (00), or return control when off after hold."""
        if not self._session_open:
            if not self.open_extended_session(vehicle_session=vehicle_session):
                return False
        self.tester_present(vehicle_session=vehicle_session)
        did_hi = (did >> 8) & 0xFF
        did_lo = did & 0xFF
        if on:
            uds = bytes([0x2F, did_hi, did_lo, UDS_IOC_SHORT_TERM, 0x01])
        else:
            # Release + force off
            uds = bytes([0x2F, did_hi, did_lo, UDS_IOC_SHORT_TERM, 0x00])
        resp = self._exchange(uds, vehicle_session=vehicle_session)
        ok = bool(resp and resp[0] == 0x6F)
        if not ok and resp and resp[0] == 0x7F:
            safety.warning(
                "BCM IOControl rejected DID=0x%04X NRC=%s",
                did,
                resp.hex(" "),
            )
        return ok

    def return_control(self, did: int, *, vehicle_session: bool = True) -> bool:
        if not self._session_open:
            if not self.open_extended_session(vehicle_session=vehicle_session):
                return False
        did_hi = (did >> 8) & 0xFF
        did_lo = did & 0xFF
        uds = bytes([0x2F, did_hi, did_lo, UDS_IOC_RETURN])
        resp = self._exchange(uds, vehicle_session=vehicle_session)
        return bool(resp and resp[0] == 0x6F)

    def probe_io_support(self, did: int, *, vehicle_session: bool = True) -> dict[str, Any]:
        """Check whether DID accepts 0x2F returnControl (does not energize lamps)."""
        if not self._session_open:
            self.open_extended_session(vehicle_session=vehicle_session)
        did_hi = (did >> 8) & 0xFF
        did_lo = did & 0xFF
        uds = bytes([0x2F, did_hi, did_lo, UDS_IOC_RETURN])
        resp = self._exchange(uds, vehicle_session=vehicle_session)
        supported = bool(resp and resp[0] == 0x6F)
        nrc = None
        if resp and resp[0] == 0x7F and len(resp) >= 3:
            nrc = resp[2]
        return {
            "did": did,
            "did_hex": f"{did:04X}",
            "supported": supported,
            "response": resp.hex(" ") if resp else None,
            "nrc": nrc,
        }


# Candidate DID windows to probe for Ford body lighting IOControl.
# These are starting ranges used by many UDS body controllers; results are
# saved only when the BCM returns a positive 0x6F to returnControl.
DEFAULT_DID_CANDIDATES: list[int] = (
    list(range(0xD000, 0xD080))
    + list(range(0xD0A0, 0xD0C0))
    + list(range(0xD1A0, 0xD1C0))
    + list(range(0xF180, 0xF1C0))
)

CHANNEL_DID_HINTS: dict[str, str] = {
    "headlight_l": "LOW_BEAM_LT / left low beam MODE",
    "headlight_r": "LOW_BEAM_RT / right low beam MODE",
    "fog_l": "FOG_LAMP_LF / front fog MODE",
    "fog_r": "FOG_LAMP_RF / front fog MODE",
    "park_l": "PARK / position lamp MODE",
    "park_r": "PARK / position lamp MODE",
    "brake": "STOP_LMP MODE",
    "reverse": "REVERSE_LAMP MODE",
    "cargo": "CARGO / bed lamp MODE",
}
