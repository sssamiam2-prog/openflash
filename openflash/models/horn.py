"""Horn / siren simulation models — simulation only, never live vehicle TX."""

from __future__ import annotations

from typing import Literal
from uuid import uuid4

from pydantic import BaseModel, Field


class HornStep(BaseModel):
    duration_ms: int = Field(ge=20, le=60_000, default=200)
    level: float = Field(ge=0.0, le=1.0, default=1.0)
    # Fixed tone (honk) OR sweep (siren)
    frequency_hz: float | None = Field(default=None, ge=40, le=4000)
    sweep_from_hz: float | None = Field(default=None, ge=40, le=4000)
    sweep_to_hz: float | None = Field(default=None, ge=40, le=4000)
    label: str = ""


class HornPattern(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid4()))
    name: str
    description: str = ""
    loop: bool = True
    steps: list[HornStep] = Field(default_factory=list)
    execution_mode: Literal["simulation_only"] = "simulation_only"


class HornPreview(BaseModel):
    playing: bool = False
    pattern_id: str | None = None
    pattern_name: str | None = None
    step_index: int = 0
    level: float = 0.0
    frequency_hz: float = 0.0
    muted: bool = False
    live_vehicle_linked: bool = False  # always False by design
