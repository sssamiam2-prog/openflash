"""Light Discovery — find which OBD/BCM commands flash exterior lamps."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


class DiscoveryStartRequest(BaseModel):
    acknowledge_risk: bool = False
    acknowledge_legal: bool = False
    # return_control = safe support sweep; flash_test = brief ON pulses (lamps may light)
    mode: Literal["return_control", "flash_test"] = "flash_test"
    # Where DID list comes from
    source: Literal["discovered", "candidates", "custom"] = "discovered"
    custom_dids: list[str] = Field(default_factory=list)  # hex strings e.g. "D0A8"
    limit: int = Field(default=40, ge=1, le=400)
    hold_ms: int = Field(default=450, ge=100, le=3000)
    settle_ms: int = Field(default=250, ge=50, le=2000)
    # Optional override of BCM IDs (defaults from lighting map / Ford)
    request_id: str | None = None
    response_id: str | None = None


class DiscoveryMarkRequest(BaseModel):
    result: Literal["hit", "miss", "skip"] = "miss"
    channel: str | None = None  # required when result=hit
    notes: str = ""
    # Phone walk-around: after mark, immediately pulse the next DID
    auto_pulse_next: bool = False


class DiscoveryAssignRequest(BaseModel):
    did_hex: str
    channel: str
    enable: bool = True


class DiscoveryHit(BaseModel):
    did: int
    did_hex: str
    channel: str | None = None
    notes: str = ""
    at: datetime | None = None
    response: str | None = None


class DiscoveryStatus(BaseModel):
    active: bool = False
    mode: str | None = None
    armed: bool = False
    queue_total: int = 0
    queue_index: int = 0
    current: dict[str, Any] | None = None
    last_pulse: dict[str, Any] | None = None
    awaiting_mark: bool = False
    hits: list[DiscoveryHit] = Field(default_factory=list)
    misses: list[str] = Field(default_factory=list)
    message: str = ""
    hold_ms: int = 450
    settle_ms: int = 250
