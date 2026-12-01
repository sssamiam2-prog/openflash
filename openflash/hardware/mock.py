"""Simulated adapter for development when no ELM327 is connected."""

from __future__ import annotations

import logging
import random
import threading
import time

from openflash.hardware.base import AdapterCapabilities, BaseAdapter, BusMode
from openflash.models.can_message import CANBus, CANMessage
from openflash.models.connection import AdapterInfo, ProtocolInfo

logger = logging.getLogger("openflash.hardware.mock")

# Plausible Ford HS-CAN-ish IDs for UI/dev (simulation only — not live vehicle traffic)
_SIM_IDS = [
    0x020,  # cluster / status-ish
    0x085,
    0x201,
    0x217,
    0x3B3,
    0x4E0,
    0x7E0,  # tester present style
    0x7E8,
]


class MockAdapter(BaseAdapter):
    adapter_type = "mock"
    supports_tx = False

    def __init__(self, rate_hz: float = 40.0) -> None:
        super().__init__()
        self._rate_hz = rate_hz
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()

    def capabilities(self) -> set[AdapterCapabilities]:
        return {
            AdapterCapabilities.IDENTIFY,
            AdapterCapabilities.VOLTAGE,
            AdapterCapabilities.PROTOCOL_DETECT,
            AdapterCapabilities.MONITOR_RX,
            AdapterCapabilities.FILTER,
        }

    def connect(self, port: str | None = None, baud_rate: int = 38400, **kwargs) -> AdapterInfo:
        self._port = port or "MOCK"
        self._connected = True
        self._read_only = True
        info = self.identify()
        self._info = info
        logger.info("Mock adapter connected (dev/simulation)")
        return info

    def disconnect(self) -> None:
        self.stop_monitor()
        self._connected = False
        logger.info("Mock adapter disconnected")

    def identify(self) -> AdapterInfo:
        info = AdapterInfo(
            adapter_type="mock",
            port=getattr(self, "_port", "MOCK"),
            firmware="OpenFlash MockAdapter 0.1",
            device_description="Software simulated vehicle network",
            voltage="12.4V (simulated)",
            protocols=[
                ProtocolInfo(code="6", name="ISO 15765-4 CAN (11-bit, 500 kbit/s)", supported=True),
                ProtocolInfo(code="8", name="ISO 15765-4 CAN (11-bit, 250 kbit/s)", supported=True),
            ],
            baud_rates=[9600, 38400, 115200],
            monitor_supported=True,
            monitor_notes="Mock adapter generates synthetic frames for UI and recorder testing.",
            read_only_verified=True,
            raw_probe={"mode": "simulation"},
        )
        self._info = info
        return info

    def set_bus(self, bus: BusMode) -> None:
        self._bus = bus
        logger.info("Mock bus set to %s", bus.value)

    def verify_monitor_safe(self) -> tuple[bool, str]:
        return True, "Mock monitor is always safe (no hardware TX path)."

    def start_monitor(self) -> None:
        if self._monitoring:
            return
        if not self._connected:
            raise RuntimeError("Connect mock adapter first")
        self._stop.clear()
        self._monitoring = True

        def _loop() -> None:
            bus = CANBus.SIMULATED
            interval = 1.0 / max(self._rate_hz, 1.0)
            while not self._stop.is_set():
                can_id = random.choice(_SIM_IDS)
                dlc = random.choice([2, 4, 8])
                data = [random.randint(0, 255) for _ in range(dlc)]
                # Occasionally emit a patterned lighting-related sim frame
                if can_id == 0x285:
                    data = [0x00, random.randint(0, 3), 0x00, 0x00]
                msg = CANMessage(
                    can_id=can_id,
                    dlc=dlc,
                    data=data,
                    bus=bus,
                    source="simulated",
                )
                self._emit(msg)
                time.sleep(interval)
            self._monitoring = False

        self._thread = threading.Thread(target=_loop, name="mock-monitor", daemon=True)
        self._thread.start()

    def stop_monitor(self) -> None:
        self._stop.set()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=2.0)
        self._thread = None
        self._monitoring = False
