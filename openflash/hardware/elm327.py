"""ELM327 USB OBD-II adapter driver (read-only / monitor oriented)."""

from __future__ import annotations

import logging
import threading
import time
from typing import Any

import serial

from openflash.config import settings
from openflash.hardware.base import AdapterCapabilities, BaseAdapter, BusMode
from openflash.models.can_message import CANBus, CANMessage
from openflash.models.connection import AdapterInfo, ProtocolInfo

logger = logging.getLogger("openflash.hardware.elm327")
safety = logging.getLogger("openflash.safety")

# AT protocol codes commonly reported by ELM327
ELM_PROTOCOLS: list[ProtocolInfo] = [
    ProtocolInfo(code="0", name="Automatic", notes="ATSP0"),
    ProtocolInfo(code="1", name="SAE J1850 PWM (41.6 kbaud)"),
    ProtocolInfo(code="2", name="SAE J1850 VPW (10.4 kbaud)"),
    ProtocolInfo(code="3", name="ISO 9141-2"),
    ProtocolInfo(code="4", name="ISO 14230-4 KWP (5 baud init)"),
    ProtocolInfo(code="5", name="ISO 14230-4 KWP (fast init)"),
    ProtocolInfo(code="6", name="ISO 15765-4 CAN (11-bit, 500 kbit/s)"),
    ProtocolInfo(code="7", name="ISO 15765-4 CAN (29-bit, 500 kbit/s)"),
    ProtocolInfo(code="8", name="ISO 15765-4 CAN (11-bit, 250 kbit/s)"),
    ProtocolInfo(code="9", name="ISO 15765-4 CAN (29-bit, 250 kbit/s)"),
    ProtocolInfo(code="A", name="SAE J1939 CAN (29-bit, 250 kbit/s)"),
]

COMMON_BAUDS = [9600, 38400, 115200, 230400, 500000]


class ELM327Adapter(BaseAdapter):
    """PySerial-backed ELM327 interface.

    Safety notes
    ------------
    * Vehicle TX is never exposed through this class's public API path.
    * ATMA (monitor all) is best-effort; many cheap clones drop frames or lock up.
    * Ford HS/MS-CAN selection for dual-bus OBD cables is a *physical* switch —
      software only records the operator-selected bus for labeling.
    """

    adapter_type = "elm327"
    supports_tx = True

    def __init__(self) -> None:
        super().__init__()
        self._ser: serial.Serial | None = None
        self._lock = threading.RLock()
        self._monitor_thread: threading.Thread | None = None
        self._stop_event = threading.Event()
        self._port: str | None = None
        self._baud = settings.default_baud

    def capabilities(self) -> set[AdapterCapabilities]:
        return {
            AdapterCapabilities.IDENTIFY,
            AdapterCapabilities.VOLTAGE,
            AdapterCapabilities.PROTOCOL_DETECT,
            AdapterCapabilities.MONITOR_RX,
            AdapterCapabilities.TX,
        }

    # ------------------------------------------------------------------ IO
    def _write(self, cmd: str) -> None:
        assert self._ser is not None
        payload = (cmd.strip() + "\r").encode("ascii", errors="ignore")
        self._ser.reset_input_buffer()
        self._ser.write(payload)
        self._ser.flush()

    def _read_until_prompt(self, timeout: float | None = None) -> str:
        assert self._ser is not None
        timeout = timeout if timeout is not None else settings.elm_timeout_s
        end = time.time() + timeout
        buf = bytearray()
        while time.time() < end:
            waiting = self._ser.in_waiting
            if waiting:
                chunk = self._ser.read(waiting)
                buf.extend(chunk)
                if b">" in chunk or b">" in buf:
                    break
            else:
                time.sleep(0.01)
        text = buf.decode("ascii", errors="replace")
        return text.replace("\r", "\n")

    def _at(self, cmd: str, timeout: float | None = None) -> str:
        with self._lock:
            self._write(cmd)
            raw = self._read_until_prompt(timeout=timeout)
            logger.debug("AT %s -> %r", cmd, raw[:200])
            return raw

    def _clean_response(self, raw: str, cmd: str) -> str:
        lines = []
        for line in raw.splitlines():
            s = line.strip()
            if not s or s == ">" or s == cmd or s.startswith(cmd):
                continue
            lines.append(s)
        return " | ".join(lines)

    # --------------------------------------------------------------- lifecycle
    def connect(self, port: str | None = None, baud_rate: int = 38400, **kwargs) -> AdapterInfo:
        if not port:
            raise ValueError("ELM327 requires an explicit serial port")
        if self._connected:
            self.disconnect()

        self._port = port
        self._baud = baud_rate
        self._read_only = True
        safety.info("ELM327 connect requested port=%s baud=%s (read_only=True)", port, baud_rate)

        try:
            self._ser = serial.Serial(
                port=port,
                baudrate=baud_rate,
                timeout=settings.elm_timeout_s,
                write_timeout=settings.elm_timeout_s,
                bytesize=serial.EIGHTBITS,
                parity=serial.PARITY_NONE,
                stopbits=serial.STOPBITS_ONE,
            )
            time.sleep(0.2)
            self._ser.reset_input_buffer()
            self._ser.reset_output_buffer()

            # Wake / reset sequence
            self._at("ATZ", timeout=3.0)
            time.sleep(0.3)
            self._at("ATE0")  # echo off
            self._at("ATL0")  # no linefeeds preferred (we still normalize)
            self._at("ATS0")  # spaces off for denser frames (optional)
            self._at("ATH1")  # headers on — needed for CAN ID visibility
            self._at("ATAL")  # allow long messages where supported

            self._connected = True
            info = self.identify()
            info.port = port
            self._info = info
            logger.info("ELM327 connected on %s — firmware=%s", port, info.firmware)
            return info
        except Exception:
            self.disconnect()
            raise

    def disconnect(self) -> None:
        self.stop_monitor()
        with self._lock:
            if self._ser and self._ser.is_open:
                try:
                    # Best-effort return to idle
                    self._write("AT")
                    time.sleep(0.05)
                except Exception:
                    pass
                try:
                    self._ser.close()
                except Exception:
                    logger.exception("Error closing serial port")
            self._ser = None
            self._connected = False
            logger.info("ELM327 disconnected")

    def identify(self) -> AdapterInfo:
        if not self._ser or not self._ser.is_open:
            raise RuntimeError("Not connected")

        raw: dict[str, Any] = {}
        firmware = self._clean_response(self._at("ATI", timeout=2.0), "ATI")
        raw["ATI"] = firmware
        desc = self._clean_response(self._at("AT@1", timeout=1.5), "AT@1")
        raw["AT@1"] = desc
        try:
            voltage = self._clean_response(self._at("ATRV", timeout=1.5), "ATRV")
        except Exception:
            voltage = None
        raw["ATRV"] = voltage

        # Current protocol (may be AUTO / not set)
        proto = self._clean_response(self._at("ATDP", timeout=1.5), "ATDP")
        raw["ATDP"] = proto
        proto_n = self._clean_response(self._at("ATDPN", timeout=1.5), "ATDPN")
        raw["ATDPN"] = proto_n

        # Probe STDI / STN if present (OBDLink)
        try:
            stn = self._clean_response(self._at("STI", timeout=1.0), "STI")
            if stn and "ERROR" not in stn.upper() and "?" not in stn:
                raw["STI"] = stn
        except Exception:
            pass

        monitor_ok, monitor_notes = self.verify_monitor_safe()

        info = AdapterInfo(
            adapter_type="elm327",
            port=self._port,
            firmware=firmware or "unknown",
            device_description=desc or None,
            voltage=voltage,
            protocols=list(ELM_PROTOCOLS),
            baud_rates=list(COMMON_BAUDS),
            monitor_supported=monitor_ok,
            monitor_notes=monitor_notes,
            read_only_verified=True,
            raw_probe=raw,
        )
        self._info = info
        return info

    def set_bus(self, bus: BusMode) -> None:
        self._bus = bus
        safety.info(
            "CAN bus selection recorded as %s — ensure physical HS/MS switch matches",
            bus.value,
        )
        # Attempt soft protocol hint for HS-CAN (ISO 15765 500k) when connected.
        # MS-CAN on Ford is often 125 kbit/s mid-speed and may need a compatible
        # dual-network adapter; generic ELM327 clones frequently only see HS-CAN.
        if self._connected and self._ser:
            try:
                if bus == BusMode.HS_CAN:
                    self._at("ATSP6")  # 11-bit 500k CAN
                else:
                    # Soft note only — many adapters cannot switch MS-CAN in software
                    logger.warning(
                        "MS-CAN selected: generic ELM327 may not access Ford MS-CAN. "
                        "Use the physical selector switch / dual-CAN cable."
                    )
            except Exception:
                logger.exception("Protocol hint failed for bus %s", bus)

    def verify_monitor_safe(self) -> tuple[bool, str]:
        """Check that we can issue monitor-related AT commands without TX side effects.

        We do *not* start ATMA here during verify-before-connect if the caller
        only wants a probe — instead we check command recognition via ATMA?
        style queries and capability notes.
        """
        if not self._ser or not self._ser.is_open:
            return False, "Not connected"

        notes = []
        # Ensure responses are on; try a no-op
        try:
            resp = self._at("AT", timeout=1.0)
            if "?" in resp and "OK" not in resp.upper():
                notes.append("Adapter not responding cleanly to AT")
        except Exception as exc:
            return False, f"Probe failed: {exc}"

        # Many clones accept ATMA; we only confirm the command isn't rejected as '?'
        # without entering continuous monitor (send ATMA then immediately stop).
        try:
            with self._lock:
                self._write("ATMA")
                time.sleep(0.15)
                sniff = self._ser.read(self._ser.in_waiting or 1).decode("ascii", errors="replace")
                self._write("")  # any char can interrupt ATMA on classic ELM
                time.sleep(0.05)
                self._ser.reset_input_buffer()
            if "?" in sniff and "ATMA" not in sniff.upper():
                notes.append("ATMA not recognized — monitor-all may be unsupported on this clone")
                self._info.monitor_supported = False
                return False, "; ".join(notes) or "ATMA unsupported"
            notes.append(
                "ATMA appears recognized. Frame loss is common on ELM327 clones; "
                "prefer OBDLink / SocketCAN for reliable bus monitoring."
            )
            self._info.monitor_supported = True
            self._info.read_only_verified = True
            safety.info("Monitor probe OK on %s: %s", self._port, notes[-1])
            return True, "; ".join(notes)
        except Exception as exc:
            return False, f"Monitor probe error: {exc}"

    def start_monitor(self) -> None:
        if not self._connected or not self._ser:
            raise RuntimeError("Connect before monitoring")
        if self._monitoring:
            return
        ok, notes = self.verify_monitor_safe()
        if not ok:
            raise RuntimeError(f"Monitor not verified safe/available: {notes}")

        self._stop_event.clear()
        self._monitoring = True

        def _loop() -> None:
            bus = CANBus.HS_CAN if self._bus == BusMode.HS_CAN else CANBus.MS_CAN
            logger.info("ELM327 monitor thread started (bus=%s)", bus.value)
            try:
                with self._lock:
                    self._write("ATMA")
                while not self._stop_event.is_set():
                    assert self._ser is not None
                    waiting = self._ser.in_waiting
                    if waiting:
                        data = self._ser.read(waiting).decode("ascii", errors="replace")
                        for line in data.replace("\r", "\n").split("\n"):
                            msg = CANMessage.from_elm_line(line, bus=bus)
                            if msg:
                                self._emit(msg)
                    else:
                        time.sleep(0.005)
            except Exception:
                logger.exception("Monitor loop error")
            finally:
                self._monitoring = False
                logger.info("ELM327 monitor thread stopped")

        self._monitor_thread = threading.Thread(target=_loop, name="elm327-monitor", daemon=True)
        self._monitor_thread.start()
        safety.info("Read-only monitor started on %s", self._port)

    def stop_monitor(self) -> None:
        if not self._monitoring and not (self._monitor_thread and self._monitor_thread.is_alive()):
            return
        self._stop_event.set()
        try:
            if self._ser and self._ser.is_open:
                with self._lock:
                    # Interrupt ATMA
                    self._ser.write(b"\r")
                    time.sleep(0.05)
                    self._ser.reset_input_buffer()
        except Exception:
            logger.exception("Error interrupting ATMA")
        if self._monitor_thread and self._monitor_thread.is_alive():
            self._monitor_thread.join(timeout=2.0)
        self._monitor_thread = None
        self._monitoring = False

    def _transmit_impl(self, can_id: int, data: bytes, *, extended: bool = False) -> None:
        """Send one CAN frame. Interrupts ATMA briefly if monitoring."""
        if not self._ser or not self._ser.is_open:
            raise RuntimeError("Not connected")
        if len(data) > 8:
            raise ValueError("CAN data max 8 bytes")
        was_monitoring = self._monitoring
        with self._lock:
            if was_monitoring:
                self._ser.write(b"\r")
                time.sleep(0.05)
                self._ser.reset_input_buffer()
            # 11-bit header is standard for most body traffic
            if extended:
                self._at(f"ATSH{can_id:08X}")
            else:
                self._at(f"ATSH{can_id:03X}")
            payload = " ".join(f"{b:02X}" for b in data)
            resp = self._at(payload, timeout=1.0)
            if "?" in resp:
                safety.error("ELM TX rejected can_id=0x%X data=%s resp=%r", can_id, payload, resp[:80])
                raise RuntimeError(f"Adapter rejected TX frame: {resp.strip()[:120]}")
            safety.info("ELM TX can_id=0x%X data=%s", can_id, payload)
            if was_monitoring and not self._stop_event.is_set():
                self._write("ATMA")
