"""Unit tests for unified SQLite WAL + FTS5 MemoryStore."""

from __future__ import annotations

import pytest

from aiko_hub.memory.store import MemoryAccessError, MemoryStore, extract_candidate_facts
from aiko_hub.paths import AppPaths
from aiko_hub.persistence.database import Database


async def test_memory_store_remember_dedup_fts_recall_and_owner_isolation(
    tmp_paths: AppPaths,
) -> None:
    tmp_paths.ensure_directories()
    db = Database(tmp_paths.database_file)
    await db.connect()
    try:
        store = MemoryStore(db)
        m1 = await store.remember(
            owner_sub="owner_a",
            content="User loves drinking matcha latte while coding in Rust.",
            category="preference",
            importance=0.9,
        )
        # Exact/normalized duplicate updates existing row instead of duplicating
        m1_dup = await store.remember(
            owner_sub="owner_a",
            content="  user loves drinking matcha latte while coding in rust. ",
            category="preference",
            importance=0.95,
        )
        assert m1_dup.id == m1.id
        assert m1_dup.importance == pytest.approx(0.95)

        await store.remember(
            owner_sub="owner_a",
            content="User has a cat named Mochi.",
            category="fact",
            importance=0.7,
        )
        await store.remember(
            owner_sub="owner_b",
            content="Secret owner B matcha recipe.",
            category="fact",
            importance=1.0,
        )

        # FTS5 hybrid recall ranks matcha preference first and never leaks owner_b
        recalled = await store.recall("owner_a", "matcha Rust", limit=5)
        assert len(recalled) >= 1
        assert recalled[0].id == m1.id
        assert all(item.owner_sub == "owner_a" for item in recalled)

        # Cross-owner delete blocked
        with pytest.raises(MemoryAccessError):
            await store.delete("owner_b", m1.id)

        assert await store.delete("owner_a", m1.id) is True
        remaining = await store.list_by_owner("owner_a")
        assert len(remaining) == 1
        assert "Mochi" in remaining[0].content
    finally:
        await db.close()


def test_extract_candidate_facts_identifies_user_preferences_and_name() -> None:
    facts = extract_candidate_facts(
        "My name is Ousmo and I prefer concise TypeScript answers. I live in Tokyo."
    )
    assert len(facts) >= 2
    assert any("Ousmo" in text for text, _cat, _imp in facts)
    assert any("prefer" in text.lower() for text, _cat, _imp in facts)
