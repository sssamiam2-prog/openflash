"""In-memory CAN monitor buffer with filter / search / group."""

from __future__ import annotations

import logging
import threading
import time
from collections import deque
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

from openflash.config import settings
from openflash.models.can_message import CANMessage

logger = logging.getLogger("openflash.services.monitor")


@dataclass
class MonitorFilter:
    ids: set[int] = field(default_factory=set)
    search: str = ""
    group_by_id: bool = False

    def match(self, msg: CANMessage) -> bool:
        if self.ids and msg.can_id not in self.ids:
            return False
        if self.search:
            q = self.search.lower()
            hay = f"{msg.can_id_hex} {msg.data_hex} {msg.raw}".lower()
            if q not in hay:
                return False
        return True


class MonitorService:
    def __init__(self, buffer_size: int | None = None) -> None:
        self.buffer_size = buffer_size or settings.monitor_buffer_size
        self._buffer: deque[CANMessage] = deque(maxlen=self.buffer_size)
        self._lock = threading.RLock()
        self.filter = MonitorFilter()
        self._total = 0
        self._window: deque[float] = deque(maxlen=200)
        self._listeners: list = []

    def add_listener(self, cb) -> None:
        self._listeners.append(cb)

    def clear_listeners(self) -> None:
        self._listeners.clear()

    def ingest(self, msg: CANMessage) -> None:
        with self._lock:
            self._buffer.append(msg)
            self._total += 1
            self._window.append(time.monotonic())
        for cb in list(self._listeners):
            try:
                cb(msg)
            except Exception:
                logger.exception("Monitor listener error")

    def clear(self) -> None:
        with self._lock:
            self._buffer.clear()

    def set_filter(
        self,
        ids: list[str | int] | None = None,
        search: str | None = None,
        group_by_id: bool | None = None,
    ) -> MonitorFilter:
        if ids is not None:
            parsed: set[int] = set()
            for i in ids:
                if isinstance(i, int):
                    parsed.add(i)
                else:
                    parsed.add(int(str(i), 0 if str(i).lower().startswith("0x") else 16))
            self.filter.ids = parsed
        if search is not None:
            self.filter.search = search
        if group_by_id is not None:
            self.filter.group_by_id = group_by_id
        return self.filter

    def message_rate_hz(self) -> float:
        with self._lock:
            if len(self._window) < 2:
                return 0.0
            dt = self._window[-1] - self._window[0]
            if dt <= 0:
                return 0.0
            return (len(self._window) - 1) / dt

    @property
    def total_messages(self) -> int:
        return self._total

    def snapshot(self, limit: int = 200) -> list[dict[str, Any]]:
        with self._lock:
            msgs = [m for m in self._buffer if self.filter.match(m)]
        if self.filter.group_by_id:
            latest: dict[int, CANMessage] = {}
            for m in msgs:
                latest[m.can_id] = m
            msgs = sorted(latest.values(), key=lambda m: m.timestamp)
        return [m.model_dump(mode="json") for m in list(msgs)[-limit:]]

    def grouped(self) -> dict[str, dict[str, Any]]:
        with self._lock:
            msgs = [m for m in self._buffer if self.filter.match(m)]
        groups: dict[str, dict[str, Any]] = {}
        for m in msgs:
            key = m.can_id_hex
            g = groups.setdefault(
                key,
                {"can_id": m.can_id, "can_id_hex": key, "count": 0, "last": None},
            )
            g["count"] += 1
            g["last"] = m.model_dump(mode="json")
        return groups

    def stats(self) -> dict[str, Any]:
        return {
            "buffer_size": self.buffer_size,
            "buffered": len(self._buffer),
            "total_messages": self._total,
            "message_rate_hz": round(self.message_rate_hz(), 2),
            "filter": {
                "ids": sorted(self.filter.ids),
                "search": self.filter.search,
                "group_by_id": self.filter.group_by_id,
            },
            "updated_at": datetime.now(timezone.utc).isoformat(),
        }
