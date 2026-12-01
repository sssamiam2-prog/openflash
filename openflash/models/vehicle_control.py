"""Vehicle control arming, gestures, and lighting TX map models."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


class VehicleArmRequest(BaseModel):
    acknowledge_risk: bool = False
    acknowledge_legal: bool = False
    enable_lighting_tx: bool = True
    # Horn TX remains disabled unless explicitly added later
    enable_horn_tx: bool = False


class VehicleArmState(BaseModel):
    armed: bool = False
    lighting_tx_enabled: bool = False
    horn_tx_enabled: bool = False
    armed_at: datetime | None = None
    message: str = "Simulation mode — lighting is preview-only until you arm vehicle control."


class CanFrameSpec(BaseModel):
    can_id: str  # hex string e.g. "0x3B3" or "3B3"
    data_hex: str
    extended: bool = False
    comment: str = ""


class ChannelFrameMap(BaseModel):
    on: list[CanFrameSpec] = Field(default_factory=list)
    off: list[CanFrameSpec] = Field(default_factory=list)


class LightingCanMap(BaseModel):
    vehicle: str = "2019_ford_f150_lariat"
    notes: list[str] = Field(default_factory=list)
    preferred_bus: Literal["HS-CAN", "MS-CAN"] = "MS-CAN"
    tx_interval_ms: int = 40
    channels: dict[str, ChannelFrameMap] = Field(default_factory=dict)


class LearnedButton(BaseModel):
    can_id: int | None = None
    can_id_hex: str | None = None
    data_hex: str | None = None
    match_mode: Literal["id_only", "id_and_data"] = "id_and_data"
    notes: str = ""


class GestureConfig(BaseModel):
    enabled: bool = True
    presses_to_toggle: int = Field(default=3, ge=1, le=10)
    window_ms: int = Field(default=2500, ge=300, le=10000)
    cooldown_ms: int = Field(default=1500, ge=0, le=10000)
    bus: Literal["HS-CAN", "MS-CAN", "ANY"] = "MS-CAN"
    learned: LearnedButton = Field(default_factory=LearnedButton)
    bound_pattern_id: str | None = None
    bound_pattern_name: str | None = None


class GestureStatus(BaseModel):
    learning: bool = False
    press_count: int = 0
    last_press_at: datetime | None = None
    last_event: str = ""
    config: GestureConfig
    recent_candidate: dict[str, Any] | None = None
