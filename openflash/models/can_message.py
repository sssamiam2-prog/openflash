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
        """Parse ELM327 CAN monitor lines (spaced or compact ATS0).

        Examples:
          '7E8 08 41 00 BE 3F A8 13 00'
          '7E8084100BE3FA81300'
        """
        text = line.strip()
        if not text or text.startswith(">"):
            return None
        upper = text.upper()
        if (
            upper in {"OK", "SEARCHING...", "STOPPED", "BUSY", "NO DATA", "?", "CAN ERROR"}
            or "BUFFER FULL" in upper
            or "RTR" in upper
            or "DATA ERROR" in upper
            or "ERR" in upper
            or "SEARCHING" in upper
        ):
            return None
        # Drop trailing spaces / CR artifacts
        parts = text.replace("\r", " ").split()
        if len(parts) == 1 and len(parts[0]) >= 5 and all(c in "0123456789abcdefABCDEF" for c in parts[0]):
            # Compact (spaces-off) 11-bit: ID(3) + DLC(1 nibble or 2) + data…
            compact = parts[0]
            try:
                if len(compact) >= 6:
                    can_id = int(compact[0:3], 16)
                    rest = compact[3:]
                    # ATH1+ATS0: 11-bit ID + 2-hex DLC + data bytes
                    dlc = int(rest[0:2], 16)
                    payload = rest[2:]
                    if not (1 <= dlc <= 8) or len(payload) < 2:
                        dlc = int(rest[0], 16)
                        payload = rest[1:]
                    if not (1 <= dlc <= 8) or len(payload) < 2:
                        return None
                    take = min(len(payload), dlc * 2)
                    take -= take % 2
                    data_bytes = [int(payload[i : i + 2], 16) for i in range(0, take, 2)]
                    return cls(
                        can_id=can_id,
                        dlc=dlc,
                        data=data_bytes,
                        bus=bus,
                        extended=can_id > 0x7FF,
                        raw=text,
                        source="live",
                    )
            except ValueError:
                return None
            return None
        if len(parts) < 2:
            return None
        try:
            can_id = int(parts[0], 16)
        except ValueError:
            return None

        # ELM ATMA with CAF0 is usually: ID + 8 data bytes (NO DLC).
        # With formatting on it may be: ID + DLC + data. Only treat as DLC when exact.
        idx = 1
        dlc: int | None = None
        if len(parts) >= 3:
            try:
                maybe_dlc = int(parts[1], 16)
                if 1 <= maybe_dlc <= 8 and len(parts) == maybe_dlc + 2:
                    dlc = maybe_dlc
                    idx = 2
            except ValueError:
                pass

        data_bytes: list[int] = []
        for p in parts[idx:]:
            # Skip ASCII noise (STOPPED, ERROR, SEARCHING fragments, etc.)
            if not all(c in "0123456789abcdefABCDEF" for c in p):
                if data_bytes:
                    break
                return None
            if len(p) > 2:
                # Sometimes concatenated hex
                try:
                    for i in range(0, len(p), 2):
                        data_bytes.append(int(p[i : i + 2], 16))
                except ValueError:
                    break
            else:
                try:
                    data_bytes.append(int(p, 16))
                except ValueError:
                    break

        if not data_bytes:
            return None
        if dlc is not None:
            data_bytes = data_bytes[:dlc]
        elif len(data_bytes) > 8:
            data_bytes = data_bytes[:8]
        # Drop null/RTR leftovers common on cheap ELM MS-CAN captures
        if can_id == 0 and all(b == 0 for b in data_bytes):
            return None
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
