"""Abstract adapter interface — ELM327 today; ESP32 / SocketCAN / OBDLink later."""

from __future__ import annotations

import abc
import logging
from enum import Enum
from typing import Callable, Iterable

from openflash.models.can_message import CANBus, CANMessage
from openflash.models.connection import AdapterInfo, ProtocolInfo

logger = logging.getLogger("openflash.hardware")

MessageCallback = Callable[[CANMessage], None]


class BusMode(str, Enum):
    HS_CAN = "HS-CAN"
    MS_CAN = "MS-CAN"


class AdapterCapabilities(str, Enum):
    IDENTIFY = "identify"
    VOLTAGE = "voltage"
    PROTOCOL_DETECT = "protocol_detect"
    MONITOR_RX = "monitor_rx"
    FILTER = "filter"
    TX = "tx"  # gated behind explicit vehicle-arm session
    SOCKETCAN = "socketcan"
    MULTI_BUS = "multi_bus"


class BaseAdapter(abc.ABC):
    """Common interface for all hardware / virtual adapters."""

    adapter_type: str = "base"
    supports_tx: bool = False

    def __init__(self) -> None:
        self._connected = False
        self._monitoring = False
        self._read_only = True
        self._vehicle_tx_allowed = False
        self._bus = BusMode.HS_CAN
        self._callbacks: list[MessageCallback] = []
        self._info = AdapterInfo(adapter_type=self.adapter_type)

    @property
    def connected(self) -> bool:
        return self._connected

    @property
    def monitoring(self) -> bool:
        return self._monitoring

    @property
    def read_only(self) -> bool:
        return self._read_only

    @property
    def info(self) -> AdapterInfo:
        return self._info

    def on_message(self, callback: MessageCallback) -> None:
        self._callbacks.append(callback)

    def clear_callbacks(self) -> None:
        self._callbacks.clear()

    def _emit(self, msg: CANMessage) -> None:
        for cb in list(self._callbacks):
            try:
                cb(msg)
            except Exception:
                logger.exception("Message callback failed")

    @abc.abstractmethod
    def capabilities(self) -> set[AdapterCapabilities]:
        ...

    @abc.abstractmethod
    def connect(self, port: str | None = None, baud_rate: int = 38400, **kwargs) -> AdapterInfo:
        ...

    @abc.abstractmethod
    def disconnect(self) -> None:
        ...

    @abc.abstractmethod
    def identify(self) -> AdapterInfo:
        ...

    @abc.abstractmethod
    def set_bus(self, bus: BusMode) -> None:
        """Select HS-CAN or MS-CAN.

        Physical Ford HS/MS selection is typically a hardware switch on the
        OBD splitter / adapter cable. Software records the operator choice.
        """

    @abc.abstractmethod
    def verify_monitor_safe(self) -> tuple[bool, str]:
        """Probe whether passive/monitor mode is available without TX."""

    @abc.abstractmethod
    def start_monitor(self) -> None:
        ...

    @abc.abstractmethod
    def stop_monitor(self) -> None:
        ...

    def set_vehicle_tx_allowed(self, allowed: bool) -> None:
        """Gate for armed vehicle lighting sessions (still requires subclass TX impl)."""
        self._vehicle_tx_allowed = bool(allowed)
        self._read_only = not self._vehicle_tx_allowed
        safety = logging.getLogger("openflash.safety")
        safety.warning(
            "Adapter %s vehicle_tx_allowed=%s",
            self.adapter_type,
            self._vehicle_tx_allowed,
        )

    def transmit(
        self,
        can_id: int,
        data: bytes,
        *,
        bench_isolated: bool = False,
        vehicle_session: bool = False,
        extended: bool = False,
    ) -> None:
        """Blocked unless vehicle session is armed or bench_isolated is set."""
        safety = logging.getLogger("openflash.safety")
        if vehicle_session and self._vehicle_tx_allowed:
            self._transmit_impl(can_id, data, extended=extended)
            return
        if bench_isolated:
            self._transmit_impl(can_id, data, extended=extended)
            return
        safety.error(
            "TX blocked | adapter=%s can_id=0x%X vehicle_session=%s armed=%s",
            self.adapter_type,
            can_id,
            vehicle_session,
            self._vehicle_tx_allowed,
        )
        raise PermissionError(
            "CAN TX blocked. Arm Vehicle Control in the UI (with acknowledgements) "
            "or use simulation preview."
        )

    def _transmit_impl(self, can_id: int, data: bytes, *, extended: bool = False) -> None:
        raise NotImplementedError(f"{self.adapter_type} does not implement CAN TX yet")

    def diagnostic_exchange(
        self,
        request_id: int,
        response_id: int,
        payload: bytes,
        *,
        timeout_s: float = 1.0,
        vehicle_session: bool = False,
    ) -> bytes | None:
        """Send one raw CAN diagnostic frame and wait for a response ID (optional)."""
        safety = logging.getLogger("openflash.safety")
        if not (vehicle_session and self._vehicle_tx_allowed):
            safety.error("Diagnostic TX blocked — arm vehicle control first")
            raise PermissionError("Diagnostic TX blocked. Arm Vehicle Control first.")
        return self._diagnostic_exchange_impl(
            request_id, response_id, payload, timeout_s=timeout_s
        )

    def _diagnostic_exchange_impl(
        self,
        request_id: int,
        response_id: int,
        payload: bytes,
        *,
        timeout_s: float = 1.0,
    ) -> bytes | None:
        raise NotImplementedError(f"{self.adapter_type} does not implement diagnostic exchange")

    def supported_protocols(self) -> list[ProtocolInfo]:
        return self._info.protocols

    def supported_baud_rates(self) -> list[int]:
        return self._info.baud_rates

    def drain_messages(self) -> Iterable[CANMessage]:
        return []
