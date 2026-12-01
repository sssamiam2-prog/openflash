"""Vgate vLinker FD (BT 3.0 / USB / WiFi serial) adapter.

Product target: Vgate vLinker FD BT 3.0 — ELM327/ELM329 AT + STN ST command sets,
software HS-CAN / MS-CAN (no physical switch), Android & Windows Classic Bluetooth SPP.

Phone note
----------
BT 3.0 uses Classic SPP. Browsers cannot open SPP via Web Bluetooth (BLE-only).
Phone control uses the OpenFlash mobile PWA against a Windows/Pi host that holds
the paired Bluetooth serial link. For direct in-browser BLE, use vLinker FD+ BT4.0.
"""

from __future__ import annotations

import logging
import re
import time
from typing import Any

from openflash.hardware.base import AdapterCapabilities, BusMode
from openflash.hardware.elm327 import COMMON_BAUDS, ELM327Adapter, ELM_PROTOCOLS
from openflash.models.connection import AdapterInfo, ProtocolInfo

logger = logging.getLogger("openflash.hardware.vlinker_fd")
safety = logging.getLogger("openflash.safety")

VLINKER_PROTOCOLS = list(ELM_PROTOCOLS) + [
    ProtocolInfo(code="MS-CAN", name="Ford Medium-Speed CAN (STN)", notes="STP 53 / software switch"),
    ProtocolInfo(code="SW-CAN", name="GM Single-Wire CAN (STN)", notes="Where supported by firmware"),
    ProtocolInfo(code="RAW", name="ISO 11898 raw CAN (STN)", notes="STN extended"),
]

# Name heuristics after Windows Bluetooth pairing → virtual COM port
VLINKER_NAME_RE = re.compile(
    r"vlinker|vgate|obdlink|stn|standard serial over bluetooth|bluetooth",
    re.IGNORECASE,
)


class VLinkerFDAdapter(ELM327Adapter):
    """ELM327 subclass with STN identify + software Ford MS-CAN switching."""

    adapter_type = "vlinker_fd"
    supports_tx = True

    def capabilities(self) -> set[AdapterCapabilities]:
        caps = super().capabilities()
        caps.add(AdapterCapabilities.MULTI_BUS)
        caps.add(AdapterCapabilities.TX)
        return caps

    def _transmit_impl(self, can_id: int, data: bytes, *, extended: bool = False) -> None:
        """Prefer STN STPX when available; fall back to ELM ATSH send."""
        if not self._ser or not self._ser.is_open:
            raise RuntimeError("Not connected")
        if len(data) > 8:
            raise ValueError("CAN data max 8 bytes")
        was_monitoring = self._monitoring
        data_hex = data.hex().upper()
        with self._lock:
            if was_monitoring:
                self._ser.write(b"\r")
                time.sleep(0.05)
                self._ser.reset_input_buffer()
            # STPX h:<id>,d:<data>  (STN family / vLinker)
            hdr = f"{can_id:08X}" if extended else f"{can_id:03X}"
            cmd = f"STPX h:{hdr},d:{data_hex}"
            resp = self._at(cmd, timeout=1.2)
            if "?" in resp or "ERROR" in resp.upper():
                logger.warning("STPX failed (%r) — falling back to ELM TX", resp[:100])
                super()._transmit_impl(can_id, data, extended=extended)
                return
            safety.info("VLinker STPX can_id=0x%X data=%s", can_id, data_hex)
            if was_monitoring and not self._stop_event.is_set():
                self._write("ATMA")


    def connect(self, port: str | None = None, baud_rate: int = 38400, **kwargs) -> AdapterInfo:
        # VLinker often prefers 115200 once linked; try requested first
        info = super().connect(port=port, baud_rate=baud_rate, **kwargs)
        info.adapter_type = "vlinker_fd"
        info.protocols = list(VLINKER_PROTOCOLS)
        info.baud_rates = list(COMMON_BAUDS)
        # Enrich with STN identity if available
        stn = self._probe_stn()
        if stn:
            info.raw_probe.update(stn)
            if stn.get("STI"):
                info.firmware = f"{info.firmware} | {stn['STI']}"
            if stn.get("STDI"):
                info.device_description = stn["STDI"]
        info.monitor_notes = (
            (info.monitor_notes + " " if info.monitor_notes else "")
            + "VLinker FD: software MS-CAN supported; prefer this over physical HS/MS switch cables."
        )
        self._info = info
        safety.info("VLinker FD connected port=%s (read_only)", port)
        return info

    def _probe_stn(self) -> dict[str, Any]:
        out: dict[str, Any] = {}
        for cmd in ("STI", "STDI", "STPTO", "STPR"):
            try:
                raw = self._clean_response(self._at(cmd, timeout=1.2), cmd)
                if raw and "?" not in raw and "ERROR" not in raw.upper():
                    out[cmd] = raw
            except Exception:
                logger.debug("STN probe %s failed", cmd, exc_info=True)
        return out

    def set_bus(self, bus: BusMode) -> None:
        """Software HS/MS selection — primary advantage of vLinker FD on Fords."""
        self._bus = bus
        if not self._connected or not self._ser:
            return

        try:
            if bus == BusMode.HS_CAN:
                # ISO 15765-4 CAN 11-bit 500 kbit/s (typical Ford HS)
                self._at("ATSP6")
                # STN explicit HS where supported
                resp = self._at("STP 36", timeout=1.5)
                if "?" in resp:
                    self._at("ATSP6")
                safety.info("VLinker bus -> HS-CAN (ATSP6 / STP 36)")
            else:
                # Ford MS-CAN via STN extended protocol (common on STN/VLinker)
                resp = self._at("STP 53", timeout=1.5)
                if "?" in resp or "ERROR" in resp.upper():
                    # Alternate attempts seen with STN-family adapters
                    alt = self._at("ATSPB", timeout=1.5)
                    logger.warning(
                        "STP 53 not accepted (%r); tried ATSPB (%r). "
                        "Verify firmware supports Ford MS-CAN.",
                        resp[:80],
                        alt[:80],
                    )
                safety.info("VLinker bus -> MS-CAN (software switch)")
        except Exception:
            logger.exception("VLinker set_bus failed for %s", bus)

    def verify_monitor_safe(self) -> tuple[bool, str]:
        ok, notes = super().verify_monitor_safe()
        extra = (
            "VLinker FD has a larger USART buffer than cheap ELM clones; "
            "ATMA is still best-effort vs SocketCAN."
        )
        return ok, f"{notes} {extra}".strip()
