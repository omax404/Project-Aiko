"""Unit tests for Phase 2 foundational infrastructure (paths, logging, database, write queue)."""

from __future__ import annotations

import asyncio
import json
import logging
from pathlib import Path

import pytest

from aiko_hub.logging import (
    StructuredJsonFormatter,
    TokenRedactionFilter,
    redact_sensitive_text,
    reset_correlation_id,
    set_correlation_id,
)
from aiko_hub.paths import AppPaths
from aiko_hub.persistence import Database, WriteQueue


def test_app_paths_resolves_explicit_or_env_independent_of_cwd(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    target = tmp_path / "custom_aiko"
    paths = AppPaths.resolve(target)
    assert paths.data_dir == target.resolve()
    assert paths.database_file == target.resolve() / "aiko.db"
    paths.ensure_directories()
    assert paths.uploads_dir.is_dir()
    assert paths.sandbox_dir.is_dir()
    assert paths.logs_dir.is_dir()

    env_target = tmp_path / "env_aiko"
    monkeypatch.setenv("AIKO_DATA_DIR", str(env_target))
    env_paths = AppPaths.resolve()
    assert env_paths.data_dir == env_target.resolve()


def test_logging_redacts_tokens_and_emits_structured_json() -> None:
    sample = "ws://127.0.0.1:8765/ws?token=supersecret123 Bearer abc.def.ghi sk-1234567890abcdef"
    scrubbed = redact_sensitive_text(sample)
    assert "supersecret123" not in scrubbed
    assert "abc.def.ghi" not in scrubbed
    assert "sk-1234567890abcdef" not in scrubbed

    redactor = TokenRedactionFilter()
    formatter = StructuredJsonFormatter()
    token = set_correlation_id("corr-42")
    try:
        record = logging.LogRecord(
            name="aiko_hub.test",
            level=logging.INFO,
            pathname=__file__,
            lineno=1,
            msg="auth header Bearer secret-token and ?token=ws-secret",
            args=(),
            exc_info=None,
        )
        assert redactor.filter(record) is True
        parsed = json.loads(formatter.format(record))
        assert parsed["correlation_id"] == "corr-42"
        assert "secret-token" not in parsed["message"]
        assert "ws-secret" not in parsed["message"]
    finally:
        reset_correlation_id(token)


async def test_database_wal_bootstrap_and_write_queue_drain(tmp_paths: AppPaths) -> None:
    tmp_paths.ensure_directories()
    db = Database(tmp_paths.database_file)
    await db.connect()
    try:
        assert db.is_connected is True
        async with db.write_transaction() as conn:
            cursor = await conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"
            )
            tables = [row[0] for row in await cursor.fetchall()]
        assert {"action_audit_log", "messages", "reminders", "sessions"}.issubset(set(tables))

        queue = WriteQueue(maxsize=16)
        queue.start()
        results: list[int] = []

        async def _push(value: int) -> None:
            await asyncio.sleep(0.005)
            results.append(value)

        await queue.enqueue(lambda: _push(1))
        await queue.enqueue(lambda: _push(2), wait=True)
        await queue.stop()
        assert results == [1, 2]
    finally:
        await db.close()
        assert db.is_connected is False
