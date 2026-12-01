"""SQLite persistence for recordings metadata, profiles index, diagnostics."""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4

import aiosqlite

from openflash.config import settings

logger = logging.getLogger("openflash.database")

SCHEMA = """
CREATE TABLE IF NOT EXISTS recordings (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    created_at TEXT NOT NULL,
    bus TEXT,
    message_count INTEGER DEFAULT 0,
    duration_s REAL DEFAULT 0,
    notes TEXT DEFAULT '',
    path TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS profile_index (
    name TEXT PRIMARY KEY,
    description TEXT,
    updated_at TEXT NOT NULL,
    path TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS diagnostics (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts TEXT NOT NULL,
    level TEXT NOT NULL,
    component TEXT,
    message TEXT NOT NULL,
    detail TEXT
);

CREATE TABLE IF NOT EXISTS session_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts TEXT NOT NULL,
    event TEXT NOT NULL,
    payload TEXT
);
"""


class Database:
    def __init__(self, path: Path | None = None) -> None:
        self.path = path or settings.db_path

    async def connect(self) -> aiosqlite.Connection:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        db = await aiosqlite.connect(self.path)
        db.row_factory = aiosqlite.Row
        await db.executescript(SCHEMA)
        await db.commit()
        return db

    async def init(self) -> None:
        db = await self.connect()
        await db.close()
        logger.info("SQLite ready at %s", self.path)

    async def add_recording(
        self,
        name: str,
        path: str,
        bus: str = "UNKNOWN",
        message_count: int = 0,
        duration_s: float = 0.0,
        notes: str = "",
        recording_id: str | None = None,
    ) -> str:
        rid = recording_id or str(uuid4())
        db = await self.connect()
        try:
            await db.execute(
                """
                INSERT INTO recordings (id, name, created_at, bus, message_count, duration_s, notes, path)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    rid,
                    name,
                    datetime.now(timezone.utc).isoformat(),
                    bus,
                    message_count,
                    duration_s,
                    notes,
                    path,
                ),
            )
            await db.commit()
        finally:
            await db.close()
        return rid

    async def list_recordings(self) -> list[dict[str, Any]]:
        db = await self.connect()
        try:
            cur = await db.execute("SELECT * FROM recordings ORDER BY created_at DESC")
            rows = await cur.fetchall()
            return [dict(r) for r in rows]
        finally:
            await db.close()

    async def get_recording(self, recording_id: str) -> dict[str, Any] | None:
        db = await self.connect()
        try:
            cur = await db.execute("SELECT * FROM recordings WHERE id = ?", (recording_id,))
            row = await cur.fetchone()
            return dict(row) if row else None
        finally:
            await db.close()

    async def log_diagnostic(
        self, level: str, message: str, component: str = "app", detail: str | None = None
    ) -> None:
        db = await self.connect()
        try:
            await db.execute(
                "INSERT INTO diagnostics (ts, level, component, message, detail) VALUES (?, ?, ?, ?, ?)",
                (datetime.now(timezone.utc).isoformat(), level, component, message, detail),
            )
            await db.commit()
        finally:
            await db.close()

    async def recent_diagnostics(self, limit: int = 50) -> list[dict[str, Any]]:
        db = await self.connect()
        try:
            cur = await db.execute(
                "SELECT * FROM diagnostics ORDER BY id DESC LIMIT ?", (limit,)
            )
            rows = await cur.fetchall()
            return [dict(r) for r in rows]
        finally:
            await db.close()

    async def log_event(self, event: str, payload: dict[str, Any] | None = None) -> None:
        db = await self.connect()
        try:
            await db.execute(
                "INSERT INTO session_events (ts, event, payload) VALUES (?, ?, ?)",
                (
                    datetime.now(timezone.utc).isoformat(),
                    event,
                    json.dumps(payload or {}),
                ),
            )
            await db.commit()
        finally:
            await db.close()


db = Database()
