"""Vehicle lighting simulation models — simulation / bench only."""

from __future__ import annotations

from enum import Enum
from typing import Literal
from uuid import uuid4

from pydantic import BaseModel, Field


class LightChannel(str, Enum):
    HEADLIGHT_L = "headlight_l"
    HEADLIGHT_R = "headlight_r"
    HIGH_BEAM_L = "high_beam_l"
    HIGH_BEAM_R = "high_beam_r"
    TURN_L = "turn_l"
    TURN_R = "turn_r"
    FOG_L = "fog_l"
    FOG_R = "fog_r"
    FOG_REAR = "fog_rear"
    BRAKE = "brake"
    REVERSE = "reverse"
    BACKUP_CAMERA = "backup_camera"  # tailgate / camera illumination (w/ reverse on many F-150s)
    DRL_L = "drl_l"
    DRL_R = "drl_r"
    PARK_L = "park_l"
    PARK_R = "park_r"
    SIDE_MARKER_L = "side_marker_l"
    SIDE_MARKER_R = "side_marker_r"
    CARGO = "cargo"
    BED = "bed"
    LIGHTBAR = "lightbar"


class PatternStep(BaseModel):
    duration_ms: int = Field(ge=10, le=60_000, default=200)
    channels: dict[str, float] = Field(default_factory=dict)  # 0.0–1.0 intensity
    label: str = ""


class FlashPattern(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid4()))
    name: str
    description: str = ""
    loop: bool = True
    steps: list[PatternStep] = Field(default_factory=list)
    # Hard constraint: patterns never target live vehicle
    execution_mode: Literal["simulation_only", "bench_isolated"] = "simulation_only"


class LightState(BaseModel):
    channel: LightChannel
    intensity: float = Field(ge=0.0, le=1.0, default=0.0)
    active: bool = False


class LightingPreview(BaseModel):
    vehicle: str = "2019_f150_lariat"
    mode: Literal["simulation_only", "bench_isolated"] = "simulation_only"
    pattern_id: str | None = None
    pattern_name: str | None = None
    playing: bool = False
    step_index: int = 0
    lights: dict[str, float] = Field(default_factory=dict)
    live_vehicle_linked: bool = False  # always False by design
