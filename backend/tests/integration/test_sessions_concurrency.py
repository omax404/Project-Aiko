"""Integration tests for concurrent session ops, 1,000+ messages, and restart durability."""

from __future__ import annotations

import asyncio

from aiko_hub.paths import AppPaths
from aiko_hub.persistence.database import Database
from aiko_hub.persistence.repositories import MessageRepository, SessionRepository


async def test_concurrent_session_writes_and_restart_durability(tmp_paths: AppPaths) -> None:
    tmp_paths.ensure_directories()
    db = Database(tmp_paths.database_file)
    await db.connect()
    try:
        sessions = SessionRepository(db)
        messages = MessageRepository(db)

        # 24 concurrent session creations
        created = await asyncio.gather(
            *(sessions.create(owner_sub="owner_conc", title=f"Thread {i}") for i in range(24))
        )
        assert len({s.id for s in created}) == 24

        # 25 concurrent appends into one target session keep contiguous monotonic seq
        target = created[0]
        await asyncio.gather(
            *(
                messages.append_message(
                    owner_sub="owner_conc",
                    session_id=target.id,
                    role="user",
                    content=f"concurrent-{i}",
                )
                for i in range(25)
            )
        )
        history = await messages.list_for_session("owner_conc", target.id, limit=100)
        assert [m.seq for m in history] == list(range(1, 26))
    finally:
        await db.close()

    # Reopen SQLite DB from disk and verify durability
    db2 = Database(tmp_paths.database_file)
    await db2.connect()
    try:
        sessions2 = SessionRepository(db2)
        messages2 = MessageRepository(db2)
        all_threads = await sessions2.list_by_owner("owner_conc", limit=50)
        assert len(all_threads) == 24
        persisted = await messages2.list_for_session("owner_conc", all_threads[0].id, limit=100)
        # Pinned=False, updated_at DESC puts target (updated by 25 messages) at index 0
        assert len(persisted) == 25
    finally:
        await db2.close()


async def test_thousand_plus_message_scalability_and_paging(tmp_paths: AppPaths) -> None:
    tmp_paths.ensure_directories()
    db = Database(tmp_paths.database_file)
    await db.connect()
    try:
        sessions = SessionRepository(db)
        messages = MessageRepository(db)
        sess = await sessions.create(owner_sub="owner_scale", title="Large History")

        await messages.append_batch(
            owner_sub="owner_scale",
            session_id=sess.id,
            items=[
                ("user" if i % 2 == 0 else "assistant", f"turn-{i}", "neutral") for i in range(1100)
            ],
        )

        page_one = await messages.list_for_session("owner_scale", sess.id, limit=250, offset=0)
        page_last = await messages.list_for_session("owner_scale", sess.id, limit=250, offset=1000)
        assert len(page_one) == 250
        assert page_one[0].seq == 1
        assert len(page_last) == 100
        assert page_last[-1].seq == 1100
    finally:
        await db.close()
