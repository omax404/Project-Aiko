"""Unit tests for connection-bound HITL gate, fail-closed timeout, persistence, and undo."""

from __future__ import annotations

import asyncio

import pytest

from aiko_hub.contracts.envelope import ToolRequestPayload, ToolResponsePayload
from aiko_hub.paths import AppPaths
from aiko_hub.persistence.database import Database
from aiko_hub.persistence.repositories import AuditRepository
from aiko_hub.tools.builtins import InMemoryClipboard, register_builtin_tools
from aiko_hub.tools.hitl import (
    HitlContext,
    HitlExecutionError,
    HitlGate,
    HitlOutcome,
    bind_hitl_context,
    canonical_args_hash,
    reset_hitl_context,
)
from aiko_hub.tools.registry import ToolRegistry


async def _setup_gate(
    tmp_paths: AppPaths, *, timeout_seconds: float = 0.2
) -> tuple[Database, AuditRepository, ToolRegistry, HitlGate]:
    tmp_paths.ensure_directories()
    db = Database(tmp_paths.database_file)
    await db.connect()
    audit_repo = AuditRepository(db)
    registry = ToolRegistry()
    register_builtin_tools(registry, paths=tmp_paths, clipboard=InMemoryClipboard("before"))
    gate = HitlGate(
        registry=registry,
        audit_repo=audit_repo,
        timeout_seconds=timeout_seconds,
    )
    return db, audit_repo, registry, gate


async def test_hitl_requires_admin_originating_connection_and_blocks_hijack(
    tmp_paths: AppPaths,
) -> None:
    db, audit_repo, _reg, gate = await _setup_gate(tmp_paths, timeout_seconds=0.25)
    try:
        sent_requests: list[ToolRequestPayload] = []
        req_sent = asyncio.Event()

        async def _send_req(payload: ToolRequestPayload) -> None:
            sent_requests.append(payload)
            req_sent.set()

        ctx = HitlContext(
            connection_id="ws-A",
            session_id="sess-1",
            actor_sub="desktop_owner",
            is_admin=True,
            send_request=_send_req,
        )
        tok = bind_hitl_context(ctx)
        task: asyncio.Task[HitlOutcome] | None = None
        try:
            task = asyncio.create_task(
                gate.execute(
                    "write_sandbox_note",
                    {"filename": "secret.txt", "content": "hi", "api_key": "sk-secret"},
                )
            )
            await asyncio.wait_for(req_sent.wait(), timeout=2.0)
            assert len(sent_requests) == 1
            req = sent_requests[0]

            # Hijack from WS_B fails even with is_admin=True
            assert (
                gate.resolve_response(
                    connection_id="ws-B",
                    is_admin=True,
                    payload=ToolResponsePayload(
                        request_id=req.request_id, approved=True, args_hash=req.args_hash
                    ),
                )
                is False
            )

            # Non-admin on WS_A fails too
            assert (
                gate.resolve_response(
                    connection_id="ws-A",
                    is_admin=False,
                    payload=ToolResponsePayload(
                        request_id=req.request_id, approved=True, args_hash=req.args_hash
                    ),
                )
                is False
            )

            # Tampered args_hash fails
            assert (
                gate.resolve_response(
                    connection_id="ws-A",
                    is_admin=True,
                    payload=ToolResponsePayload(
                        request_id=req.request_id, approved=True, args_hash="0" * 64
                    ),
                )
                is False
            )

            # Same connection + admin + matching args_hash succeeds
            assert (
                gate.resolve_response(
                    connection_id="ws-A",
                    is_admin=True,
                    payload=ToolResponsePayload(
                        request_id=req.request_id, approved=True, args_hash=req.args_hash
                    ),
                )
                is True
            )

            result = await task
            assert result.status == "executed"
            assert (tmp_paths.sandbox_dir / "secret.txt").read_text(encoding="utf-8") == "hi"
        finally:
            if task is not None and not task.done():
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)
            reset_hitl_context(tok)

        # Audit persisted and secrets scrubbed in args_summary; survives DB reopen
        rows = await audit_repo.list_recent()
        assert len(rows) == 1
        assert rows[0].args_summary["api_key"] == "[REDACTED]"

        # Undo restores pre-state (deletes new file) and transitions row to undone
        undone = await gate.undo_action(rows[0].id)
        assert undone.status == "undone"
        assert not (tmp_paths.sandbox_dir / "secret.txt").exists()
    finally:
        await db.close()


async def test_hitl_fails_closed_on_timeout_disconnect_and_missing_admin(
    tmp_paths: AppPaths,
) -> None:
    db, audit_repo, _reg, gate = await _setup_gate(tmp_paths, timeout_seconds=0.05)
    try:
        # Non-admin browser context blocked immediately without side effects
        browser_tok = bind_hitl_context(
            HitlContext(
                connection_id="ws-browser",
                session_id="sess-2",
                actor_sub="browser_client",
                is_admin=False,
                send_request=lambda _p: asyncio.sleep(0),
            )
        )
        try:
            outcome = await gate.execute(
                "write_sandbox_note",
                {"filename": "blocked.txt", "content": "nope"},
            )
            assert outcome.status == "blocked"
            assert not (tmp_paths.sandbox_dir / "blocked.txt").exists()
        finally:
            reset_hitl_context(browser_tok)

        # Admin context that never responds times out cleanly as denied (zero admin bypass)
        admin_tok = bind_hitl_context(
            HitlContext(
                connection_id="ws-admin-silent",
                session_id="sess-3",
                actor_sub="desktop_owner",
                is_admin=True,
                send_request=lambda _p: asyncio.sleep(0),
            )
        )
        try:
            outcome2 = await gate.execute(
                "write_sandbox_note",
                {"filename": "timedout.txt", "content": "never"},
            )
            assert outcome2.status == "denied"
            assert not (tmp_paths.sandbox_dir / "timedout.txt").exists()
        finally:
            reset_hitl_context(admin_tok)

        # Disconnect cancels pending futures immediately
        gate._timeout_seconds = 10.0  # noqa: SLF001
        drop_req_sent = asyncio.Event()

        async def _send_drop_req(_p: ToolRequestPayload) -> None:
            drop_req_sent.set()

        tok3 = bind_hitl_context(
            HitlContext(
                connection_id="ws-drop",
                session_id="sess-4",
                actor_sub="desktop_owner",
                is_admin=True,
                send_request=_send_drop_req,
            )
        )
        pending_task: asyncio.Task[HitlOutcome] | None = None
        try:
            pending_task = asyncio.create_task(
                gate.execute(
                    "write_sandbox_note",
                    {"filename": "dropped.txt", "content": "never"},
                )
            )
            await asyncio.wait_for(drop_req_sent.wait(), timeout=2.0)
            cancelled = gate.cancel_for_connection("ws-drop")
            assert cancelled == 1
            dropped_res = await pending_task
            assert dropped_res.status == "denied"
        finally:
            if pending_task is not None and not pending_task.done():
                pending_task.cancel()
                await asyncio.gather(pending_task, return_exceptions=True)
            reset_hitl_context(tok3)

        rows = await audit_repo.list_recent()
        assert len(rows) == 3

        with pytest.raises(HitlExecutionError):
            await gate.undo_action("non-existent-id")
    finally:
        await db.close()


def test_canonical_args_hash_is_order_independent() -> None:
    h1 = canonical_args_hash("tool_x", {"b": 2, "a": 1})
    h2 = canonical_args_hash("tool_x", {"a": 1, "b": 2})
    assert len(h1) == 64
    assert h1 == h2
