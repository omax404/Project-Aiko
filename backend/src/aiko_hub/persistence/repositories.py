"""SQLite WAL repositories for audit records, sessions, messages, and reminders."""

from __future__ import annotations

import json
import time
import uuid
from dataclasses import dataclass
from typing import Any, Literal

from aiko_hub.contracts.api import (
    ActionAuditRecord,
    MessageRecord,
    ReminderRecord,
    SessionSummary,
)
from aiko_hub.persistence.database import Database

AuditStatus = Literal["pending", "executed", "denied", "blocked", "error", "undone"]
MessageRole = Literal["user", "assistant", "system"]


class SessionAccessError(PermissionError):
    """Raised when a caller attempts to access or modify a session they do not own."""


class SessionNotFoundError(KeyError):
    """Raised when a target session or reminder identifier does not exist."""


@dataclass(frozen=True, slots=True)
class AuditRecordWithSnapshot:
    """Internal audit row pairing public ActionAuditRecord with optional undo snapshot."""

    record: ActionAuditRecord
    undo_snapshot: dict[str, Any] | None


def _row_to_audit_with_snapshot(row: Any) -> AuditRecordWithSnapshot:
    raw_summary = json.loads(row["args_summary"])
    raw_snap = json.loads(row["undo_snapshot"]) if row["undo_snapshot"] else None
    record = ActionAuditRecord(
        id=str(row["id"]),
        session_id=str(row["session_id"]),
        actor_sub=str(row["actor_sub"]),
        tool_name=str(row["tool_name"]),
        args_summary=raw_summary if isinstance(raw_summary, dict) else {},
        args_hash=str(row["args_hash"]),
        status=row["status"],
        detail=str(row["detail"]),
        reversible=bool(row["reversible"]),
        undo_type=row["undo_type"],
        created_at=float(row["created_at"]),
        updated_at=float(row["updated_at"]),
    )
    snap_dict = raw_snap if isinstance(raw_snap, dict) else None
    return AuditRecordWithSnapshot(record=record, undo_snapshot=snap_dict)


class AuditRepository:
    """Persistent HITL tool action audit log stored in SQLite WAL."""

    def __init__(self, db: Database) -> None:
        self._db = db

    async def create_entry(
        self,
        *,
        action_id: str,
        session_id: str,
        actor_sub: str,
        tool_name: str,
        args_summary: dict[str, Any],
        args_hash: str,
        status: AuditStatus,
        detail: str = "",
        reversible: bool = False,
        undo_type: str | None = None,
        undo_snapshot: dict[str, Any] | None = None,
    ) -> ActionAuditRecord:
        """Insert a new durable HITL audit entry."""
        now = time.time()
        summary_json = json.dumps(args_summary, ensure_ascii=False)
        snap_json = (
            json.dumps(undo_snapshot, ensure_ascii=False) if undo_snapshot is not None else None
        )
        async with self._db.write_transaction() as conn:
            await conn.execute(
                """
                INSERT INTO action_audit_log (
                    id, session_id, actor_sub, tool_name, args_summary, args_hash,
                    status, detail, reversible, undo_type, undo_snapshot, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    action_id,
                    session_id,
                    actor_sub,
                    tool_name,
                    summary_json,
                    args_hash,
                    status,
                    detail,
                    int(reversible),
                    undo_type,
                    snap_json,
                    now,
                    now,
                ),
            )
        return ActionAuditRecord(
            id=action_id,
            session_id=session_id,
            actor_sub=actor_sub,
            tool_name=tool_name,
            args_summary=args_summary,
            args_hash=args_hash,
            status=status,
            detail=detail,
            reversible=reversible,
            undo_type=undo_type,
            created_at=now,
            updated_at=now,
        )

    async def update_outcome(
        self,
        action_id: str,
        *,
        status: AuditStatus,
        detail: str,
        reversible: bool | None = None,
        undo_type: str | None = None,
        undo_snapshot: dict[str, Any] | None = None,
    ) -> ActionAuditRecord | None:
        """Update status, sanitized detail, and optional undo snapshot for an audit row."""
        now = time.time()
        existing = await self.get_with_snapshot(action_id)
        if existing is None:
            return None

        next_rev = existing.record.reversible if reversible is None else reversible
        next_type = existing.record.undo_type if undo_type is None else undo_type
        next_snap = existing.undo_snapshot if undo_snapshot is None else undo_snapshot
        snap_json = json.dumps(next_snap, ensure_ascii=False) if next_snap is not None else None

        async with self._db.write_transaction() as conn:
            await conn.execute(
                """
                UPDATE action_audit_log
                SET status = ?, detail = ?, reversible = ?, undo_type = ?,
                    undo_snapshot = ?, updated_at = ?
                WHERE id = ?
                """,
                (status, detail, int(next_rev), next_type, snap_json, now, action_id),
            )
        updated = await self.get_with_snapshot(action_id)
        return updated.record if updated is not None else None

    async def get_with_snapshot(self, action_id: str) -> AuditRecordWithSnapshot | None:
        """Fetch an audit row along with its internal undo snapshot."""
        conn = self._db.require_conn()
        cursor = await conn.execute(
            "SELECT * FROM action_audit_log WHERE id = ?",
            (action_id,),
        )
        row = await cursor.fetchone()
        if row is None:
            return None
        return _row_to_audit_with_snapshot(row)

    async def list_recent(self, *, limit: int = 100) -> list[ActionAuditRecord]:
        """List recent audit log entries ordered newest-first."""
        capped = max(1, min(limit, 500))
        conn = self._db.require_conn()
        cursor = await conn.execute(
            "SELECT * FROM action_audit_log ORDER BY created_at DESC LIMIT ?",
            (capped,),
        )
        rows = await cursor.fetchall()
        return [_row_to_audit_with_snapshot(row).record for row in rows]


def _row_to_session(row: Any) -> SessionSummary:
    return SessionSummary(
        id=str(row["id"]),
        title=str(row["title"]),
        preview=str(row["preview"]),
        pinned=bool(row["pinned"]),
        created_at=float(row["created_at"]),
        updated_at=float(row["updated_at"]),
    )


def _row_to_message(row: Any) -> MessageRecord:
    raw_att = json.loads(row["attachments"])
    return MessageRecord(
        id=str(row["id"]),
        session_id=str(row["session_id"]),
        seq=int(row["seq"]),
        role=row["role"],
        content=str(row["content"]),
        emotion=str(row["emotion"]),
        attachments=[str(x) for x in raw_att] if isinstance(raw_att, list) else [],
        created_at=float(row["created_at"]),
    )


def _row_to_reminder(row: Any) -> ReminderRecord:
    return ReminderRecord(
        id=str(row["id"]),
        owner_sub=str(row["owner_sub"]),
        session_id=row["session_id"],
        text=str(row["text"]),
        due_at=float(row["due_at"]),
        delivered=bool(row["delivered"]),
        created_at=float(row["created_at"]),
    )


async def _ensure_session_in_tx(
    conn: Any,
    *,
    owner_sub: str,
    session_id: str | None,
    title: str = "New Conversation",
) -> SessionSummary:
    """Fetch owned session in active write transaction or create one atomically."""
    resolved_id = session_id or uuid.uuid4().hex
    cursor = await conn.execute("SELECT * FROM sessions WHERE id = ?", (resolved_id,))
    existing = await cursor.fetchone()
    if existing is not None:
        if str(existing["owner_sub"]) != owner_sub:
            raise SessionAccessError("Session belongs to another subject")
        return _row_to_session(existing)

    now = time.time()
    await conn.execute(
        """
        INSERT INTO sessions (id, owner_sub, title, preview, pinned, created_at, updated_at)
        VALUES (?, ?, ?, '', 0, ?, ?)
        """,
        (resolved_id, owner_sub, title, now, now),
    )
    return SessionSummary(
        id=resolved_id,
        title=title,
        preview="",
        pinned=False,
        created_at=now,
        updated_at=now,
    )


class SessionRepository:
    """Owner-scoped conversation session CRUD in SQLite WAL."""

    def __init__(self, db: Database) -> None:
        self._db = db

    async def create(
        self,
        *,
        owner_sub: str,
        title: str = "New Conversation",
        session_id: str | None = None,
    ) -> SessionSummary:
        """Create a new owned session (generating a UUID id if omitted)."""
        async with self._db.write_transaction() as conn:
            return await _ensure_session_in_tx(
                conn,
                owner_sub=owner_sub,
                session_id=session_id,
                title=title,
            )

    async def get_owned(self, owner_sub: str, session_id: str) -> SessionSummary:
        """Return session metadata or raise SessionAccessError / SessionNotFoundError."""
        conn = self._db.require_conn()
        cursor = await conn.execute("SELECT * FROM sessions WHERE id = ?", (session_id,))
        row = await cursor.fetchone()
        if row is None:
            raise SessionAccessError("Session not found or inaccessible")
        if str(row["owner_sub"]) != owner_sub:
            raise SessionAccessError("Session belongs to another subject")
        return _row_to_session(row)

    async def list_by_owner(self, owner_sub: str, *, limit: int = 100) -> list[SessionSummary]:
        """List owned sessions ordered pinned-first, then newest updated_at."""
        capped = max(1, min(limit, 500))
        conn = self._db.require_conn()
        cursor = await conn.execute(
            """
            SELECT * FROM sessions
            WHERE owner_sub = ?
            ORDER BY pinned DESC, updated_at DESC
            LIMIT ?
            """,
            (owner_sub, capped),
        )
        rows = await cursor.fetchall()
        return [_row_to_session(row) for row in rows]

    async def update(
        self,
        *,
        owner_sub: str,
        session_id: str,
        title: str | None = None,
        pinned: bool | None = None,
    ) -> SessionSummary:
        """Update title or pinned flag for an owned session."""
        async with self._db.write_transaction() as conn:
            cursor = await conn.execute("SELECT * FROM sessions WHERE id = ?", (session_id,))
            row = await cursor.fetchone()
            if row is None or str(row["owner_sub"]) != owner_sub:
                raise SessionAccessError("Session not found or owned by another subject")
            next_title = title if title is not None else str(row["title"])
            next_pinned = int(pinned) if pinned is not None else int(row["pinned"])
            now = time.time()
            await conn.execute(
                "UPDATE sessions SET title = ?, pinned = ?, updated_at = ? WHERE id = ?",
                (next_title, next_pinned, now, session_id),
            )
        return SessionSummary(
            id=session_id,
            title=next_title,
            preview=str(row["preview"]),
            pinned=bool(next_pinned),
            created_at=float(row["created_at"]),
            updated_at=now,
        )

    async def delete(self, owner_sub: str, session_id: str) -> bool:
        """Delete an owned session and cascade-delete all messages."""
        async with self._db.write_transaction() as conn:
            cursor = await conn.execute(
                "SELECT owner_sub FROM sessions WHERE id = ?", (session_id,)
            )
            row = await cursor.fetchone()
            if row is None:
                return False
            if str(row["owner_sub"]) != owner_sub:
                raise SessionAccessError("Session belongs to another subject")
            await conn.execute("DELETE FROM sessions WHERE id = ?", (session_id,))
        return True


class MessageRepository:
    """Monotonic per-session chat message history repository."""

    def __init__(self, db: Database) -> None:
        self._db = db

    async def append_message(
        self,
        *,
        owner_sub: str,
        session_id: str | None,
        role: MessageRole,
        content: str,
        emotion: str = "neutral",
        attachments: list[str] | None = None,
        message_id: str | None = None,
    ) -> tuple[SessionSummary, MessageRecord]:
        """Auto-assign session if missing, insert ordered message, and refresh preview."""
        att_list = list(attachments or [])
        att_json = json.dumps(att_list, ensure_ascii=False)
        msg_id = message_id or uuid.uuid4().hex
        now = time.time()
        preview = content.strip().replace("\n", " ")[:120]

        async with self._db.write_transaction() as conn:
            session = await _ensure_session_in_tx(conn, owner_sub=owner_sub, session_id=session_id)
            seq_cur = await conn.execute(
                "SELECT COALESCE(MAX(seq), 0) FROM messages WHERE session_id = ?",
                (session.id,),
            )
            max_seq_row = await seq_cur.fetchone()
            next_seq = int(max_seq_row[0]) + 1 if max_seq_row is not None else 1

            await conn.execute(
                """
                INSERT INTO messages (
                    id, session_id, seq, role, content, emotion, attachments, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (msg_id, session.id, next_seq, role, content, emotion, att_json, now),
            )
            await conn.execute(
                "UPDATE sessions SET preview = ?, updated_at = ? WHERE id = ?",
                (preview, now, session.id),
            )
        updated_session = SessionSummary(
            id=session.id,
            title=session.title,
            preview=preview,
            pinned=session.pinned,
            created_at=session.created_at,
            updated_at=now,
        )
        record = MessageRecord(
            id=msg_id,
            session_id=session.id,
            seq=next_seq,
            role=role,
            content=content,
            emotion=emotion,
            attachments=att_list,
            created_at=now,
        )
        return updated_session, record

    async def append_batch(
        self,
        *,
        owner_sub: str,
        session_id: str,
        items: list[tuple[MessageRole, str, str]],
    ) -> None:
        """Append multiple turns inside a single WAL write transaction."""
        if not items:
            return
        async with self._db.write_transaction() as conn:
            session = await _ensure_session_in_tx(conn, owner_sub=owner_sub, session_id=session_id)
            seq_cur = await conn.execute(
                "SELECT COALESCE(MAX(seq), 0) FROM messages WHERE session_id = ?",
                (session.id,),
            )
            max_row = await seq_cur.fetchone()
            next_seq = int(max_row[0]) + 1 if max_row is not None else 1
            now = time.time()

            rows_to_insert = []
            last_preview = session.preview
            for idx, (role, content, emotion) in enumerate(items):
                seq = next_seq + idx
                rows_to_insert.append(
                    (uuid.uuid4().hex, session.id, seq, role, content, emotion, "[]", now)
                )
                last_preview = content.strip().replace("\n", " ")[:120]

            await conn.executemany(
                """
                INSERT INTO messages (
                    id, session_id, seq, role, content, emotion, attachments, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                rows_to_insert,
            )
            await conn.execute(
                "UPDATE sessions SET preview = ?, updated_at = ? WHERE id = ?",
                (last_preview, now, session.id),
            )

    async def list_for_session(
        self,
        owner_sub: str,
        session_id: str,
        *,
        limit: int = 200,
        offset: int = 0,
    ) -> list[MessageRecord]:
        """Return ordered messages for an owned session."""
        conn = self._db.require_conn()
        sess_cur = await conn.execute("SELECT owner_sub FROM sessions WHERE id = ?", (session_id,))
        sess_row = await sess_cur.fetchone()
        if sess_row is None or str(sess_row["owner_sub"]) != owner_sub:
            raise SessionAccessError("Session not found or inaccessible")

        capped = max(1, min(limit, 1000))
        safe_offset = max(0, offset)
        cursor = await conn.execute(
            """
            SELECT * FROM messages
            WHERE session_id = ?
            ORDER BY seq ASC
            LIMIT ? OFFSET ?
            """,
            (session_id, capped, safe_offset),
        )
        rows = await cursor.fetchall()
        return [_row_to_message(row) for row in rows]

    async def export_session(
        self, owner_sub: str, session_id: str
    ) -> tuple[SessionSummary, list[MessageRecord]]:
        """Export full ordered session metadata and conversation history."""
        conn = self._db.require_conn()
        sess_cur = await conn.execute("SELECT * FROM sessions WHERE id = ?", (session_id,))
        sess_row = await sess_cur.fetchone()
        if sess_row is None or str(sess_row["owner_sub"]) != owner_sub:
            raise SessionAccessError("Session not found or inaccessible")

        msg_cur = await conn.execute(
            "SELECT * FROM messages WHERE session_id = ? ORDER BY seq ASC",
            (session_id,),
        )
        msg_rows = await msg_cur.fetchall()
        return _row_to_session(sess_row), [_row_to_message(row) for row in msg_rows]


class ReminderRepository:
    """Owner-scoped persistent reminder storage repository."""

    def __init__(self, db: Database) -> None:
        self._db = db

    async def create(
        self,
        *,
        owner_sub: str,
        text: str,
        due_at: float,
        session_id: str | None = None,
    ) -> ReminderRecord:
        """Insert a scheduled reminder optionally linked to an owned session."""
        rem_id = uuid.uuid4().hex
        now = time.time()
        async with self._db.write_transaction() as conn:
            if session_id is not None:
                cur = await conn.execute(
                    "SELECT owner_sub FROM sessions WHERE id = ?",
                    (session_id,),
                )
                row = await cur.fetchone()
                if row is None or str(row["owner_sub"]) != owner_sub:
                    raise SessionAccessError("Target session not found or inaccessible")
            await conn.execute(
                """
                INSERT INTO reminders (id, owner_sub, session_id, text, due_at, delivered, created_at)
                VALUES (?, ?, ?, ?, ?, 0, ?)
                """,
                (rem_id, owner_sub, session_id, text, due_at, now),
            )
        return ReminderRecord(
            id=rem_id,
            owner_sub=owner_sub,
            session_id=session_id,
            text=text,
            due_at=due_at,
            delivered=False,
            created_at=now,
        )

    async def list_by_owner(self, owner_sub: str) -> list[ReminderRecord]:
        """List owned reminders ordered by earliest due_at."""
        conn = self._db.require_conn()
        cursor = await conn.execute(
            "SELECT * FROM reminders WHERE owner_sub = ? ORDER BY due_at ASC",
            (owner_sub,),
        )
        rows = await cursor.fetchall()
        return [_row_to_reminder(row) for row in rows]

    async def list_due(self, now: float, *, limit: int = 50) -> list[ReminderRecord]:
        """List undelivered reminders whose due_at <= now."""
        conn = self._db.require_conn()
        cursor = await conn.execute(
            """
            SELECT * FROM reminders
            WHERE delivered = 0 AND due_at <= ?
            ORDER BY due_at ASC
            LIMIT ?
            """,
            (now, max(1, min(limit, 200))),
        )
        rows = await cursor.fetchall()
        return [_row_to_reminder(row) for row in rows]

    async def mark_delivered(self, reminder_id: str) -> bool:
        """Mark a reminder delivered cleanly."""
        async with self._db.write_transaction() as conn:
            cur = await conn.execute(
                "UPDATE reminders SET delivered = 1 WHERE id = ?",
                (reminder_id,),
            )
            return int(cur.rowcount) > 0

    async def delete(self, owner_sub: str, reminder_id: str) -> bool:
        """Delete an owned reminder cleanly."""
        async with self._db.write_transaction() as conn:
            cur = await conn.execute("SELECT owner_sub FROM reminders WHERE id = ?", (reminder_id,))
            row = await cur.fetchone()
            if row is None:
                return False
            if str(row["owner_sub"]) != owner_sub:
                raise SessionAccessError("Reminder belongs to another subject")
            await conn.execute("DELETE FROM reminders WHERE id = ?", (reminder_id,))
        return True
