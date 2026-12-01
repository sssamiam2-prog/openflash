"""CAN message and recording data models."""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Any
from uuid import uuid4

from pydantic import BaseModel, Field


class CANBus(str, Enum):
    HS_CAN = "HS-CAN"
    MS_CAN = "MS-CAN"
    UNKNOWN = "UNKNOWN"
    SIMULATED = "SIMULATED"


class CANMessage(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid4()))
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    can_id: int
    can_id_hex: str = ""
    dlc: int = 0
    data: list[int] = Field(default_factory=list)
    data_hex: str = ""
    bus: CANBus = CANBus.UNKNOWN
    extended: bool = False
    is_rx: bool = True
    raw: str = ""
    source: str = "live"  # live | simulated | recording

    def model_post_init(self, __context: Any) -> None:
        if not self.can_id_hex:
            width = 8 if self.extended else 3
            self.can_id_hex = f"{self.can_id:0{width}X}"
        if self.dlc == 0 and self.data:
            self.dlc = len(self.data)
        if not self.data_hex and self.data is not None:
            self.data_hex = " ".join(f"{b:02X}" for b in self.data)

    @classmethod
    def from_elm_line(cls, line: str, bus: CANBus = CANBus.UNKNOWN) -> CANMessage | None:
        """Parse a typical ELM327 CAN monitor line: '7E8 08 41 00 BE 3F A8 13 00 00 00'."""
        text = line.strip()
        if not text or text.startswith(">") or text in {"OK", "SEARCHING...", "STOPPED"}:
            return None
        # Drop trailing spaces / CR artifacts
        parts = text.replace("\r", " ").split()
        if len(parts) < 2:
            return None
        try:
            can_id = int(parts[0], 16)
        except ValueError:
            return None

        # ELM may include DLC as second field or go straight to data
        idx = 1
        dlc: int | None = None
        if len(parts) > 2:
            try:
                maybe_dlc = int(parts[1], 16)
                if maybe_dlc <= 8 and len(parts) >= maybe_dlc + 2:
                    dlc = maybe_dlc
                    idx = 2
            except ValueError:
                pass

        data_bytes: list[int] = []
        for p in parts[idx:]:
            if len(p) > 2:
                # Sometimes concatenated hex
                for i in range(0, len(p), 2):
                    data_bytes.append(int(p[i : i + 2], 16))
            else:
                try:
                    data_bytes.append(int(p, 16))
                except ValueError:
                    break

        if dlc is not None:
            data_bytes = data_bytes[:dlc]
        extended = can_id > 0x7FF
        return cls(
            can_id=can_id,
            dlc=dlc if dlc is not None else len(data_bytes),
            data=data_bytes,
            bus=bus,
            extended=extended,
            raw=text,
            source="live",
        )


class RecordingMeta(BaseModel):
    id: str
    name: str
    created_at: datetime
    bus: CANBus = CANBus.UNKNOWN
    message_count: int = 0
    duration_s: float = 0.0
    notes: str = ""
    path: str = ""


class RecordingStats(BaseModel):
    recording_id: str
    unique_ids: int
    message_count: int
    id_histogram: dict[str, int] = Field(default_factory=dict)
    bus: CANBus = CANBus.UNKNOWN
    first_ts: datetime | None = None
    last_ts: datetime | None = None
