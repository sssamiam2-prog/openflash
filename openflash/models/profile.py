"""JSON configuration profile model."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class ConnectionProfile(BaseModel):
    adapter: str = "auto"
    port: str | None = None
    baud_rate: int = 38400
    can_bus: str = "HS-CAN"
    protocol: str = "auto"
    read_only: bool = True
    verify_before_connect: bool = True


class MonitorProfile(BaseModel):
    buffer_size: int = 5000
    auto_scroll: bool = True
    group_by_id: bool = False
    filters: dict[str, Any] = Field(default_factory=dict)


class RecordingProfile(BaseModel):
    auto_start: bool = False
    max_messages: int = 100_000
    export_format: str = "json"


class SimulationProfile(BaseModel):
    enabled: bool = True
    vehicle: str = "2019_f150_lariat"
    tick_ms: int = 50
    lighting_isolated: bool = True


class LightingProfile(BaseModel):
    mode: str = "simulation_only"
    patterns: list[dict[str, Any]] = Field(default_factory=list)


class SafetyProfile(BaseModel):
    allow_vehicle_tx: bool = False
    allow_module_config: bool = False
    allow_gateway_bypass: bool = False
    require_bench_for_tx: bool = True


class UIProfile(BaseModel):
    theme: str = "dark-industrial"
    refresh_ms: int = 100


class AppProfile(BaseModel):
    name: str
    description: str = ""
    version: int = 1
    connection: ConnectionProfile = Field(default_factory=ConnectionProfile)
    monitor: MonitorProfile = Field(default_factory=MonitorProfile)
    recording: RecordingProfile = Field(default_factory=RecordingProfile)
    simulation: SimulationProfile = Field(default_factory=SimulationProfile)
    lighting: LightingProfile = Field(default_factory=LightingProfile)
    ui: UIProfile = Field(default_factory=UIProfile)
    safety: SafetyProfile = Field(default_factory=SafetyProfile)
