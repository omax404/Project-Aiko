"""Unit tests for Session, Message, Reminder repositories and WriteQueue durability."""

from __future__ import annotations

import asyncio

import pytest

from aiko_hub.paths import AppPaths
from aiko_hub.persistence.database import Database
from aiko_hub.persistence.repositories import (
    MessageRepository,
    ReminderRepository,
    SessionAccessError,
    SessionRepository,
)
from aiko_hub.persistence.write_queue import WriteQueue


async def test_session_message_and_reminder_repositories_crud(tmp_paths: AppPaths) -> None:
    tmp_paths.ensure_directories()
    db = Database(tmp_paths.database_file)
    await db.connect()
    try:
        sessions = SessionRepository(db)
        messages = MessageRepository(db)
        reminders = ReminderRepository(db)

        s1 = await sessions.create(owner_sub="owner_a", title="First Thread")
        await asyncio.sleep(0.01)
        s2 = await sessions.create(owner_sub="owner_a", title="Second Thread")
        await sessions.update(
            owner_sub="owner_a", session_id=s1.id, pinned=True, title="Pinned First"
        )

        ordered = await sessions.list_by_owner("owner_a")
        assert [s.id for s in ordered] == [s1.id, s2.id]
        assert ordered[0].title == "Pinned First"
        assert ordered[0].pinned is True

        # Cross-owner access blocked cleanly
        with pytest.raises(SessionAccessError):
            await sessions.update(owner_sub="intruder", session_id=s1.id, title="Hijacked")

        # Auto-session assignment when session_id omitted
        auto_sess, m1 = await messages.append_message(
            owner_sub="owner_a",
            session_id=None,
            role="user",
            content="Hello Aiko!",
            attachments=["/uploads/a.png"],
        )
        assert auto_sess.id
        assert m1.seq == 1
        assert m1.attachments == ["/uploads/a.png"]

        _, m2 = await messages.append_message(
            owner_sub="owner_a",
            session_id=auto_sess.id,
            role="assistant",
            content="Hi there!",
            emotion="happy",
        )
        assert m2.seq == 2

        exported_sess, exported_msgs = await messages.export_session("owner_a", auto_sess.id)
        assert exported_sess.id == auto_sess.id
        assert [m.seq for m in exported_msgs] == [1, 2]

        # Cascade delete wipes messages
        deleted = await sessions.delete("owner_a", auto_sess.id)
        assert deleted is True
        with pytest.raises(SessionAccessError):
            await messages.list_for_session("owner_a", auto_sess.id)

        # Reminders lifecycle
        rem = await reminders.create(
            owner_sub="owner_a",
            text="Drink water",
            due_at=9999999999.0,
            session_id=s1.id,
        )
        listed_rem = await reminders.list_by_owner("owner_a")
        assert len(listed_rem) == 1
        assert listed_rem[0].id == rem.id
        await reminders.mark_delivered(rem.id)
        assert (await reminders.list_by_owner("owner_a"))[0].delivered is True
        assert await reminders.delete("owner_a", rem.id) is True
        assert await reminders.list_by_owner("owner_a") == []
    finally:
        await db.close()


async def test_write_queue_drains_all_queued_messages_before_shutdown(
    tmp_paths: AppPaths,
) -> None:
    tmp_paths.ensure_directories()
    db = Database(tmp_paths.database_file)
    await db.connect()
    queue = WriteQueue(maxsize=32)
    queue.start()
    try:
        sessions = SessionRepository(db)
        messages = MessageRepository(db)
        sess = await sessions.create(owner_sub="owner_q", title="Queued Session")

        async def _enqueue_write(idx: int) -> None:
            await queue.enqueue(
                lambda: _write_msg(messages, sess.id, idx),
            )

        await asyncio.gather(*(_enqueue_write(i) for i in range(15)))
        await queue.stop()

        stored = await messages.list_for_session("owner_q", sess.id, limit=50)
        assert [m.seq for m in stored] == list(range(1, 16))
    finally:
        await db.close()


async def _write_msg(repo: MessageRepository, session_id: str, idx: int) -> None:
    await repo.append_message(
        owner_sub="owner_q",
        session_id=session_id,
        role="user",
        content=f"msg-{idx}",
    )
