"""Simulated vehicle network for research without a live bus.

Produces synthetic CAN traffic and can optionally mirror lighting preview
state into simulated frames — never connected to vehicle TX.
"""

from __future__ import annotations

import logging
import random
import threading
import time
from typing import TYPE_CHECKING, Callable

from openflash.models.can_message import CANBus, CANMessage

if TYPE_CHECKING:
    from openflash.services.lighting import LightingService

logger = logging.getLogger("openflash.services.simulator")

MessageCB = Callable[[CANMessage], None]


class VehicleNetworkSimulator:
    def __init__(self, lighting: LightingService | None = None, tick_ms: int = 50) -> None:
        self.lighting = lighting
        self.tick_ms = tick_ms
        self._running = False
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self._callbacks: list[MessageCB] = []
        self.vehicle = "2019_f150_lariat"

    def on_message(self, cb: MessageCB) -> None:
        self._callbacks.append(cb)

    def clear_callbacks(self) -> None:
        self._callbacks.clear()

    @property
    def running(self) -> bool:
        return self._running

    def status(self) -> dict:
        return {
            "running": self._running,
            "vehicle": self.vehicle,
            "tick_ms": self.tick_ms,
            "lighting_isolated": True,
            "live_vehicle_linked": False,
        }

    def start(self) -> dict:
        if self._running:
            return self.status()
        self._stop.clear()
        self._running = True

        def _loop() -> None:
            logger.info("Vehicle network simulator started (%s)", self.vehicle)
            counter = 0
            while not self._stop.is_set():
                counter += 1
                frames = self._tick(counter)
                for msg in frames:
                    for cb in list(self._callbacks):
                        try:
                            cb(msg)
                        except Exception:
                            logger.exception("sim callback error")
                time.sleep(self.tick_ms / 1000.0)
            self._running = False
            logger.info("Vehicle network simulator stopped")

        self._thread = threading.Thread(target=_loop, name="vehicle-sim", daemon=True)
        self._thread.start()
        return self.status()

    def stop(self) -> dict:
        self._stop.set()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=2.0)
        self._thread = None
        self._running = False
        return self.status()

    def _tick(self, counter: int) -> list[CANMessage]:
        msgs: list[CANMessage] = []
        # Heartbeat / gateway-ish simulated frame
        if counter % 2 == 0:
            msgs.append(
                CANMessage(
                    can_id=0x020,
                    data=[counter & 0xFF, 0x01, 0x00, 0x00],
                    bus=CANBus.SIMULATED,
                    source="simulated",
                )
            )
        # Random body traffic
        if random.random() < 0.35:
            cid = random.choice([0x085, 0x201, 0x217, 0x3B3, 0x4E0])
            dlc = 8
            msgs.append(
                CANMessage(
                    can_id=cid,
                    data=[random.randint(0, 255) for _ in range(dlc)],
                    bus=CANBus.SIMULATED,
                    source="simulated",
                )
            )
        # Lighting mirror — encodes preview intensities into a sim-only frame
        if self.lighting and counter % 3 == 0:
            preview = self.lighting.preview()
            bits = 0
            mapping = [
                ("turn_l", 0),
                ("turn_r", 1),
                ("fog_l", 2),
                ("headlight_l", 3),
                ("headlight_r", 4),
                ("brake", 5),
                ("reverse", 6),
                ("fog_r", 7),
            ]
            for name, bit in mapping:
                if preview.lights.get(name, 0) > 0.5:
                    bits |= 1 << bit
            msgs.append(
                CANMessage(
                    can_id=0x2F0,
                    data=[bits & 0xFF, 0x51, 0x4D, 0x00, 0x00, 0x00, 0x00, 0x00],
                    bus=CANBus.SIMULATED,
                    source="simulated",
                )
            )
        return msgs
