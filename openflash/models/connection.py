"""Connection / adapter models."""

from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Any

from pydantic import BaseModel, Field


class ConnectionStatus(str, Enum):
    DISCONNECTED = "disconnected"
    PROBING = "probing"
    CONNECTED = "connected"
    MONITORING = "monitoring"
    ERROR = "error"
    SIMULATION = "simulation"


class CANBusSelect(str, Enum):
    HS_CAN = "HS-CAN"
    MS_CAN = "MS-CAN"


class PortInfo(BaseModel):
    device: str
    description: str = ""
    hwid: str = ""
    manufacturer: str | None = None
    vid: int | None = None
    pid: int | None = None
    serial_number: str | None = None
    likely_elm327: bool = False
    notes: str = ""


class ProtocolInfo(BaseModel):
    code: str
    name: str
    supported: bool = True
    notes: str = ""


class AdapterInfo(BaseModel):
    adapter_type: str = "unknown"
    port: str | None = None
    firmware: str | None = None
    device_description: str | None = None
    voltage: str | None = None
    protocols: list[ProtocolInfo] = Field(default_factory=list)
    baud_rates: list[int] = Field(default_factory=lambda: [9600, 38400, 115200])
    monitor_supported: bool | None = None
    monitor_notes: str = ""
    read_only_verified: bool = False
    raw_probe: dict[str, Any] = Field(default_factory=dict)


class ConnectionRequest(BaseModel):
    port: str | None = None
    adapter: str = "auto"  # auto | elm327 | mock | future:*
    baud_rate: int = 38400
    can_bus: CANBusSelect = CANBusSelect.HS_CAN
    protocol: str = "auto"
    read_only: bool = True
    verify_before_connect: bool = True
    use_simulation: bool = False


class ConnectionState(BaseModel):
    status: ConnectionStatus = ConnectionStatus.DISCONNECTED
    adapter: AdapterInfo | None = None
    can_bus: CANBusSelect | None = None
    read_only: bool = True
    connected_at: datetime | None = None
    last_error: str | None = None
    message_rate_hz: float = 0.0
    total_messages: int = 0
    safety_flags: dict[str, bool] = Field(
        default_factory=lambda: {
            "vehicle_tx_blocked": True,
            "module_config_blocked": True,
            "gateway_bypass_blocked": True,
            "lighting_isolated": True,
        }
    )
