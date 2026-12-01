"""Session recording, export, and comparison helpers."""

from __future__ import annotations

import csv
import json
import logging
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4

from openflash.config import settings
from openflash.database import db
from openflash.models.can_message import CANMessage, RecordingStats

logger = logging.getLogger("openflash.services.recorder")


class RecorderService:
    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._active = False
        self._messages: list[CANMessage] = []
        self._started_at: datetime | None = None
        self._name: str = ""
        self._bus: str = "UNKNOWN"
        self._recording_id: str | None = None
        self._max_messages = 100_000

    @property
    def active(self) -> bool:
        return self._active

    def status(self) -> dict[str, Any]:
        with self._lock:
            return {
                "active": self._active,
                "recording_id": self._recording_id,
                "name": self._name,
                "message_count": len(self._messages),
                "started_at": self._started_at.isoformat() if self._started_at else None,
                "bus": self._bus,
            }

    def start(self, name: str | None = None, bus: str = "UNKNOWN", max_messages: int = 100_000) -> dict:
        with self._lock:
            if self._active:
                raise RuntimeError("Recording already active")
            self._active = True
            self._messages = []
            self._started_at = datetime.now(timezone.utc)
            self._name = name or f"session_{self._started_at.strftime('%Y%m%d_%H%M%S')}"
            self._bus = bus
            self._recording_id = str(uuid4())
            self._max_messages = max_messages
            logger.info("Recording started: %s", self._name)
            return self.status()

    def ingest(self, msg: CANMessage) -> None:
        if not self._active:
            return
        with self._lock:
            if len(self._messages) >= self._max_messages:
                return
            self._messages.append(msg)

    async def stop(self) -> dict[str, Any]:
        with self._lock:
            if not self._active:
                raise RuntimeError("No active recording")
            self._active = False
            ended = datetime.now(timezone.utc)
            started = self._started_at or ended
            duration = (ended - started).total_seconds()
            rid = self._recording_id or str(uuid4())
            path = settings.recordings_dir / f"{rid}.json"
            payload = {
                "id": rid,
                "name": self._name,
                "bus": self._bus,
                "started_at": started.isoformat(),
                "ended_at": ended.isoformat(),
                "duration_s": duration,
                "message_count": len(self._messages),
                "messages": [m.model_dump(mode="json") for m in self._messages],
            }
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
            count = len(self._messages)
            name = self._name
            bus = self._bus
            # reset working set but keep last id for response
            self._messages = []
            self._recording_id = None

        await db.add_recording(
            name=name,
            path=str(path),
            bus=bus,
            message_count=count,
            duration_s=duration,
            recording_id=rid,
        )
        logger.info("Recording saved: %s (%d msgs) -> %s", name, count, path)
        return {
            "id": rid,
            "name": name,
            "path": str(path),
            "message_count": count,
            "duration_s": duration,
            "bus": bus,
        }

    async def list_recordings(self) -> list[dict[str, Any]]:
        return await db.list_recordings()

    def load_messages(self, recording_id: str) -> list[dict[str, Any]]:
        meta_path = settings.recordings_dir / f"{recording_id}.json"
        if not meta_path.exists():
            # try DB path
            raise FileNotFoundError(f"Recording file not found: {recording_id}")
        data = json.loads(meta_path.read_text(encoding="utf-8"))
        return data.get("messages", [])

    def stats_for(self, recording_id: str) -> RecordingStats:
        messages = self.load_messages(recording_id)
        hist: dict[str, int] = {}
        first = last = None
        for m in messages:
            key = m.get("can_id_hex") or f"{m.get('can_id', 0):X}"
            hist[key] = hist.get(key, 0) + 1
            ts = m.get("timestamp")
            if ts:
                if first is None:
                    first = ts
                last = ts
        return RecordingStats(
            recording_id=recording_id,
            unique_ids=len(hist),
            message_count=len(messages),
            id_histogram=dict(sorted(hist.items(), key=lambda kv: (-kv[1], kv[0]))),
            first_ts=first,
            last_ts=last,
        )

    def export(self, recording_id: str, fmt: str = "json") -> Path:
        src = settings.recordings_dir / f"{recording_id}.json"
        if not src.exists():
            raise FileNotFoundError(recording_id)
        data = json.loads(src.read_text(encoding="utf-8"))
        settings.exports_dir.mkdir(parents=True, exist_ok=True)
        if fmt == "json":
            dest = settings.exports_dir / f"{recording_id}.json"
            dest.write_text(json.dumps(data, indent=2), encoding="utf-8")
            return dest
        if fmt == "csv":
            dest = settings.exports_dir / f"{recording_id}.csv"
            with dest.open("w", newline="", encoding="utf-8") as f:
                w = csv.writer(f)
                w.writerow(["timestamp", "can_id_hex", "dlc", "data_hex", "bus", "source"])
                for m in data.get("messages", []):
                    w.writerow(
                        [
                            m.get("timestamp"),
                            m.get("can_id_hex"),
                            m.get("dlc"),
                            m.get("data_hex"),
                            m.get("bus"),
                            m.get("source"),
                        ]
                    )
            return dest
        raise ValueError(f"Unsupported export format: {fmt}")

    def compare(self, a_id: str, b_id: str) -> dict[str, Any]:
        a_stats = self.stats_for(a_id)
        b_stats = self.stats_for(b_id)
        a_ids = set(a_stats.id_histogram)
        b_ids = set(b_stats.id_histogram)
        return {
            "a": a_stats.model_dump(mode="json"),
            "b": b_stats.model_dump(mode="json"),
            "only_in_a": sorted(a_ids - b_ids),
            "only_in_b": sorted(b_ids - a_ids),
            "common_ids": sorted(a_ids & b_ids),
            "count_delta": {
                cid: {
                    "a": a_stats.id_histogram.get(cid, 0),
                    "b": b_stats.id_histogram.get(cid, 0),
                    "delta": b_stats.id_histogram.get(cid, 0) - a_stats.id_histogram.get(cid, 0),
                }
                for cid in sorted(a_ids | b_ids)
            },
        }
