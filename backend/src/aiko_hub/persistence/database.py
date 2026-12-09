"""SQLite WAL async connection manager and DDL schema bootstrap."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

import aiosqlite

_DDL_SCRIPT = """
PRAGMA journal_mode = WAL;
PRAGMA foreign_keys = ON;
PRAGMA synchronous = NORMAL;

CREATE TABLE IF NOT EXISTS sessions (
    id          TEXT PRIMARY KEY,
    owner_sub   TEXT NOT NULL,
    title       TEXT NOT NULL,
    preview     TEXT NOT NULL DEFAULT '',
    pinned      INTEGER NOT NULL DEFAULT 0,
    created_at  REAL NOT NULL,
    updated_at  REAL NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_sessions_owner_sort
    ON sessions (owner_sub, pinned DESC, updated_at DESC);

CREATE TABLE IF NOT EXISTS messages (
    id           TEXT PRIMARY KEY,
    session_id   TEXT NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
    seq          INTEGER NOT NULL,
    role         TEXT NOT NULL CHECK (role IN ('user', 'assistant', 'system')),
    content      TEXT NOT NULL,
    emotion      TEXT NOT NULL DEFAULT 'neutral',
    attachments  TEXT NOT NULL DEFAULT '[]',
    created_at   REAL NOT NULL,
    UNIQUE (session_id, seq)
);

CREATE INDEX IF NOT EXISTS idx_messages_session_seq
    ON messages (session_id, seq ASC);

CREATE TABLE IF NOT EXISTS reminders (
    id           TEXT PRIMARY KEY,
    owner_sub    TEXT NOT NULL,
    session_id   TEXT REFERENCES sessions(id) ON DELETE SET NULL,
    text         TEXT NOT NULL,
    due_at       REAL NOT NULL,
    delivered    INTEGER NOT NULL DEFAULT 0,
    created_at   REAL NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_reminders_due
    ON reminders (delivered, due_at ASC);

CREATE TABLE IF NOT EXISTS action_audit_log (
    id            TEXT PRIMARY KEY,
    session_id    TEXT NOT NULL,
    actor_sub     TEXT NOT NULL,
    tool_name     TEXT NOT NULL,
    args_summary  TEXT NOT NULL,
    args_hash     TEXT NOT NULL,
    status        TEXT NOT NULL CHECK (status IN ('pending', 'executed', 'denied', 'blocked', 'error', 'undone')),
    detail        TEXT NOT NULL DEFAULT '',
    reversible    INTEGER NOT NULL DEFAULT 0,
    undo_type     TEXT,
    undo_snapshot TEXT,
    created_at    REAL NOT NULL,
    updated_at    REAL NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_audit_created
    ON action_audit_log (created_at DESC);

CREATE TABLE IF NOT EXISTS memories (
    id                 TEXT PRIMARY KEY,
    owner_sub          TEXT NOT NULL,
    content            TEXT NOT NULL,
    normalized_content TEXT NOT NULL,
    category           TEXT NOT NULL CHECK (category IN ('fact', 'preference', 'episode', 'instruction')),
    importance         REAL NOT NULL DEFAULT 0.5,
    created_at         REAL NOT NULL,
    updated_at         REAL NOT NULL,
    UNIQUE (owner_sub, normalized_content)
);

CREATE INDEX IF NOT EXISTS idx_memories_owner_updated
    ON memories (owner_sub, importance DESC, updated_at DESC);

CREATE VIRTUAL TABLE IF NOT EXISTS memories_fts USING fts5(
    memory_id UNINDEXED,
    owner_sub UNINDEXED,
    content,
    tokenize='porter unicode61'
);
"""


class Database:
    """Thread-safe async SQLite WAL connection owner."""

    def __init__(self, db_path: Path) -> None:
        self._db_path = db_path
        self._conn: aiosqlite.Connection | None = None
        self._write_lock = asyncio.Lock()

    @property
    def is_connected(self) -> bool:
        return self._conn is not None

    async def connect(self) -> None:
        """Open SQLite connection, apply WAL pragmas, and ensure schema exists."""
        if self._conn is not None:
            return
        self._db_path.parent.mkdir(parents=True, exist_ok=True)
        conn = await aiosqlite.connect(str(self._db_path))
        conn.row_factory = aiosqlite.Row
        await conn.executescript(_DDL_SCRIPT)
        await conn.commit()
        self._conn = conn

    async def close(self) -> None:
        """Close the SQLite connection gracefully."""
        if self._conn is not None:
            await self._conn.close()
            self._conn = None

    def require_conn(self) -> aiosqlite.Connection:
        if self._conn is None:
            raise RuntimeError("Database is not connected")
        return self._conn

    @asynccontextmanager
    async def write_transaction(self) -> AsyncIterator[aiosqlite.Connection]:
        """Serialize write transactions cleanly so concurrent tasks never hit SQLITE_BUSY."""
        conn = self.require_conn()
        async with self._write_lock:
            yield conn
            await conn.commit()
