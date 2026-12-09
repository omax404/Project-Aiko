"""Integration tests for US1 & US3 HTTP routes (/status, /token, /settings, /uploads, /sessions)."""

from __future__ import annotations

from aiohttp import FormData
from aiohttp.test_utils import TestClient, TestServer

from aiko_hub.api.server import create_app
from aiko_hub.container import AppContainer
from aiko_hub.paths import AppPaths


async def test_system_token_settings_media_and_sessions_routes(tmp_paths: AppPaths) -> None:
    container = AppContainer.create(paths=tmp_paths, hub_port=8007)
    await container.startup()
    try:
        app = create_app(container)
        async with TestClient(TestServer(app)) as client:
            # 1. Public /status & /health
            res_status = await client.get("/status")
            assert res_status.status == 200
            status_body = await res_status.json()
            assert status_body["hub_port"] == 8007

            res_health = await client.get("/health")
            assert res_health.status == 200
            assert (await res_health.json())["status"] == "healthy"

            # 2. /token refuses proxy headers & never issues is_admin=True
            res_proxied = await client.get("/token", headers={"X-Forwarded-For": "203.0.113.5"})
            assert res_proxied.status == 403

            res_tok = await client.get("/token")
            assert res_tok.status == 200
            tok_body = await res_tok.json()
            assert tok_body["is_admin"] is False
            assert tok_body["token_type"] == "browser"
            browser_tok = tok_body["token"]
            admin_tok = container.auth.mint_desktop_owner_token()

            # 3. Settings admin gate & secret masking
            res_forbidden = await client.get(
                "/api/settings", headers={"Authorization": f"Bearer {browser_tok}"}
            )
            assert res_forbidden.status == 403

            res_patch = await client.patch(
                "/api/settings",
                headers={"Authorization": f"Bearer {admin_tok}"},
                json={
                    "llm": {
                        "api_key": "sk-integration-key-1234",
                        "url": "https://api.openai.com/v1/chat",
                    }
                },
            )
            assert res_patch.status == 200
            patched = await res_patch.json()
            assert patched["llm"]["api_key"] == "sk-i...***"

            res_bad_url = await client.patch(
                "/api/settings",
                headers={"Authorization": f"Bearer {admin_tok}"},
                json={"llm": {"url": "http://api.openai.com/v1/chat"}},
            )
            assert res_bad_url.status == 400

            res_reload = await client.post(
                "/api/settings/reload",
                headers={"Authorization": f"Bearer {admin_tok}"},
            )
            assert res_reload.status == 200
            assert (await res_reload.json())["llm"]["api_key"] == "sk-i...***"

            # 4. Upload & signed retrieval
            form = FormData()
            form.add_field(
                "file",
                b"hello upload bytes",
                filename="../escape.txt",
                content_type="text/plain",
            )
            res_up = await client.post(
                "/api/uploads",
                headers={"Authorization": f"Bearer {browser_tok}"},
                data=form,
            )
            assert res_up.status == 201
            up_body = await res_up.json()
            assert ".." not in up_body["filename"]

            res_dl = await client.get(up_body["signed_url"])
            assert res_dl.status == 200
            assert await res_dl.read() == b"hello upload bytes"

            res_forged_dl = await client.get(
                f"/uploads/{up_body['filename']}?exp=9999999999&sig=bad"
            )
            assert res_forged_dl.status == 403

            # 5. Session CRUD, export, reminders & /api/emotions
            res_sess = await client.post(
                "/api/sessions",
                headers={"Authorization": f"Bearer {browser_tok}"},
                json={"title": "API Thread"},
            )
            assert res_sess.status == 201
            sid = (await res_sess.json())["id"]

            res_exp = await client.get(
                f"/api/sessions/{sid}/export",
                headers={"Authorization": f"Bearer {browser_tok}"},
            )
            assert res_exp.status == 200
            assert (await res_exp.json())["session"]["title"] == "API Thread"

            res_rem = await client.post(
                "/api/reminders",
                headers={"Authorization": f"Bearer {browser_tok}"},
                json={"session_id": sid, "text": "Stretch break", "due_at": 9999999999.0},
            )
            assert res_rem.status == 201
            rid = (await res_rem.json())["id"]

            res_rem_del = await client.delete(
                f"/api/reminders/{rid}",
                headers={"Authorization": f"Bearer {browser_tok}"},
            )
            assert res_rem_del.status == 200

            res_emo = await client.get(
                "/api/emotions",
                headers={"Authorization": f"Bearer {browser_tok}"},
            )
            assert res_emo.status == 200
            assert "dominant_emotion" in await res_emo.json()
    finally:
        await container.shutdown()
