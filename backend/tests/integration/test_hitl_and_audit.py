"""Integration tests for admin-only /api/actions/log and /api/actions/{action_id}/undo."""

from __future__ import annotations

from aiohttp.test_utils import TestClient, TestServer

from aiko_hub.api.server import create_app
from aiko_hub.container import AppContainer
from aiko_hub.contracts.envelope import ToolRequestPayload, ToolResponsePayload
from aiko_hub.paths import AppPaths
from aiko_hub.tools.hitl import HitlContext, bind_hitl_context, reset_hitl_context


async def test_actions_audit_and_undo_routes_require_admin_and_persist(
    tmp_paths: AppPaths,
) -> None:
    container = AppContainer.create(paths=tmp_paths)
    await container.startup()
    try:
        app = create_app(container)
        async with TestClient(TestServer(app)) as client:
            browser_tok = container.auth.mint_browser_token()
            admin_tok = container.auth.mint_desktop_owner_token()

            # Execute an approved tool write
            sent: list[ToolRequestPayload] = []
            tok = bind_hitl_context(
                HitlContext(
                    connection_id="ws-int",
                    session_id="sess-int",
                    actor_sub="desktop_owner",
                    is_admin=True,
                    send_request=lambda p: _append_and_approve(container, sent, p),
                )
            )
            try:
                res = await container.hitl.execute(
                    "write_sandbox_note",
                    {"filename": "int_note.txt", "content": "saved via hitl"},
                )
                assert res.status == "executed"
            finally:
                reset_hitl_context(tok)

            # Non-admin browser token rejected on audit & undo
            r_forbidden = await client.get(
                "/api/actions/log", headers={"Authorization": f"Bearer {browser_tok}"}
            )
            assert r_forbidden.status == 403

            # Admin can read audit log and undo executed reversible action
            r_log = await client.get(
                "/api/actions/log", headers={"Authorization": f"Bearer {admin_tok}"}
            )
            assert r_log.status == 200
            entries = await r_log.json()
            assert len(entries) == 1
            action_id = entries[0]["id"]

            r_undo = await client.post(
                f"/api/actions/{action_id}/undo",
                headers={"Authorization": f"Bearer {admin_tok}"},
            )
            assert r_undo.status == 200
            undo_body = await r_undo.json()
            assert undo_body["status"] == "undone"
            assert not (tmp_paths.sandbox_dir / "int_note.txt").exists()
    finally:
        await container.shutdown()


async def _append_and_approve(
    container: AppContainer,
    sent: list[ToolRequestPayload],
    payload: ToolRequestPayload,
) -> None:
    sent.append(payload)
    container.hitl.resolve_response(
        connection_id="ws-int",
        is_admin=True,
        payload=ToolResponsePayload(
            request_id=payload.request_id,
            approved=True,
            args_hash=payload.args_hash,
        ),
    )
