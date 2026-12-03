"""Connection manager — owns adapter lifecycle and safety gates."""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import TYPE_CHECKING

from openflash.hardware.base import BaseAdapter, BusMode
from openflash.hardware.discovery import (
    discover_ports,
    identify_elm_candidates,
    identify_vlinker_candidates,
    infer_adapter_kind,
)
from openflash.hardware.factory import create_adapter
from openflash.models.connection import (
    ConnectionRequest,
    ConnectionState,
    ConnectionStatus,
)

if TYPE_CHECKING:
    from openflash.services.monitor import MonitorService
    from openflash.services.recorder import RecorderService

logger = logging.getLogger("openflash.services.connection")
safety = logging.getLogger("openflash.safety")


class ConnectionService:
    def __init__(
        self,
        monitor: MonitorService,
        recorder: RecorderService,
    ) -> None:
        self.monitor = monitor
        self.recorder = recorder
        self.adapter: BaseAdapter | None = None
        self.state = ConnectionState()

    def list_ports(self):
        ports = discover_ports()
        vlinker = identify_vlinker_candidates(ports)
        return {
            "ports": [p.model_dump() for p in ports],
            "elm_candidates": [p.model_dump() for p in identify_elm_candidates(ports)],
            "vlinker_candidates": [p.model_dump() for p in vlinker],
            "bluetooth_spp_hint": (
                "Pair Vgate vLinker FD BT 3.0 in Windows/Android Bluetooth settings "
                "first; it appears as a serial COM / rfcomm port. Browsers cannot open "
                "Classic Bluetooth SPP directly — use the phone PWA over Wi‑Fi to this host."
            ),
            "count": len(ports),
        }

    def _on_message(self, msg) -> None:
        self.monitor.ingest(msg)
        self.recorder.ingest(msg)
        self.state.total_messages = self.monitor.total_messages
        self.state.message_rate_hz = self.monitor.message_rate_hz()

    async def connect(self, req: ConnectionRequest) -> ConnectionState:
        # Hard clamp — never honor a write-enabled vehicle session
        if not req.read_only:
            safety.warning("Client requested read_only=False; forcing True")
            req.read_only = True

        await self.disconnect()

        kind = req.adapter
        if req.use_simulation or kind == "mock":
            kind = "mock"

        # Auto: prefer VLinker / ELM port if present, else mock for development
        ports = discover_ports()
        if kind == "auto":
            by_device = {p.device: p for p in ports}
            vlinker = identify_vlinker_candidates(ports)
            candidates = identify_elm_candidates(ports)
            if req.port and req.port in by_device:
                kind = infer_adapter_kind(by_device[req.port])
            elif vlinker:
                kind = "vlinker_fd"
                req.port = vlinker[0].device
            elif candidates:
                kind = infer_adapter_kind(candidates[0])
                req.port = candidates[0].device
            elif ports:
                kind = infer_adapter_kind(ports[0])
                req.port = ports[0].device
            else:
                logger.warning("No serial ports found — falling back to mock adapter")
                kind = "mock"
        elif kind in {"vlinker_fd", "vlinker", "vgate"} and not req.port:
            vlinker = identify_vlinker_candidates(ports)
            if vlinker:
                req.port = vlinker[0].device
            elif ports:
                req.port = ports[0].device

        self.state.status = ConnectionStatus.PROBING
        self.state.last_error = None
        self.adapter = create_adapter(kind)

        try:
            info = self.adapter.connect(port=req.port, baud_rate=req.baud_rate)
            bus = BusMode.HS_CAN if req.can_bus.value == "HS-CAN" else BusMode.MS_CAN
            self.adapter.set_bus(bus)

            if req.verify_before_connect and kind != "mock":
                ok, notes = self.adapter.verify_monitor_safe()
                info.monitor_supported = ok
                info.monitor_notes = notes
                if not ok:
                    safety.warning("Monitor verification failed: %s", notes)
                    # Still allow connect for identify/voltage, but do not auto-monitor

            self.adapter.on_message(self._on_message)
            self.state = ConnectionState(
                status=ConnectionStatus.SIMULATION if kind == "mock" else ConnectionStatus.CONNECTED,
                adapter=info,
                can_bus=req.can_bus,
                read_only=True,
                connected_at=datetime.now(timezone.utc),
                safety_flags={
                    "vehicle_tx_blocked": True,
                    "module_config_blocked": True,
                    "gateway_bypass_blocked": True,
                    "lighting_isolated": True,
                },
            )
            safety.info(
                "Connected adapter=%s port=%s bus=%s read_only=True",
                info.adapter_type,
                info.port,
                req.can_bus.value,
            )
            return self.state
        except Exception as exc:
            self.state.status = ConnectionStatus.ERROR
            self.state.last_error = str(exc)
            logger.exception("Connection failed")
            if self.adapter:
                try:
                    self.adapter.disconnect()
                except Exception:
                    pass
                self.adapter = None
            raise

    async def disconnect(self) -> ConnectionState:
        if self.adapter:
            try:
                self.adapter.stop_monitor()
            except Exception:
                logger.exception("stop_monitor during disconnect")
            try:
                self.adapter.clear_callbacks()
                self.adapter.disconnect()
            except Exception:
                logger.exception("disconnect error")
            self.adapter = None
        self.state = ConnectionState(status=ConnectionStatus.DISCONNECTED, read_only=True)
        safety.info("Disconnected")
        return self.state

    def start_monitor(self) -> ConnectionState:
        if not self.adapter or not self.adapter.connected:
            raise RuntimeError("Not connected")
        self.monitor.clear()
        self.adapter.start_monitor()
        if self.state.adapter and self.state.adapter.adapter_type == "mock":
            self.state.status = ConnectionStatus.SIMULATION
        else:
            self.state.status = ConnectionStatus.MONITORING
        safety.info("Monitor started (read-only)")
        return self.state

    def stop_monitor(self) -> ConnectionState:
        if self.adapter:
            self.adapter.stop_monitor()
        if self.state.status == ConnectionStatus.MONITORING:
            self.state.status = ConnectionStatus.CONNECTED
        elif self.state.status == ConnectionStatus.SIMULATION:
            pass
        return self.state

    def set_bus(self, bus: str) -> ConnectionState:
        if not self.adapter:
            raise RuntimeError("Not connected")
        mode = BusMode.HS_CAN if bus.upper().startswith("HS") else BusMode.MS_CAN
        self.adapter.set_bus(mode)
        from openflash.models.connection import CANBusSelect

        self.state.can_bus = CANBusSelect.HS_CAN if mode == BusMode.HS_CAN else CANBusSelect.MS_CAN
        return self.state

    def refresh_state(self) -> ConnectionState:
        self.state.message_rate_hz = self.monitor.message_rate_hz()
        self.state.total_messages = self.monitor.total_messages
        return self.state
