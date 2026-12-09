"""Integration tests for /ws first-frame auth, envelopes, rate limits, HITL, and ports."""

from __future__ import annotations

import asyncio
import json
import socket

from aiohttp.test_utils import TestClient, TestServer

from aiko_hub.api.server import create_app, find_available_port, write_port_file
from aiko_hub.container import AppContainer
from aiko_hub.contracts.envelope import RealtimeEnvelope, make_envelope
from aiko_hub.paths import AppPaths


async def test_websocket_rejects_query_token_and_missing_first_frame_auth(
    tmp_paths: AppPaths,
) -> None:
    container = AppContainer.create(paths=tmp_paths)
    await container.startup()
    try:
        app = create_app(container, ws_auth_timeout=0.15)
        async with TestClient(TestServer(app)) as client:
            tok = container.auth.mint_browser_token()
            # Query parameter tokens MUST NOT auto-authenticate
            async with client.ws_connect(f"/ws?token={tok}") as ws:
                msg = await ws.receive(timeout=1.0)
                assert msg.type.name in {"CLOSE", "CLOSING", "CLOSED", "TEXT"}
                if msg.type.name == "TEXT":
                    env = RealtimeEnvelope.model_validate_json(msg.data)
                    assert env.type == "error"
    finally:
        await container.shutdown()


async def test_websocket_auth_streaming_turn_order_rate_limit_and_emotions(
    tmp_paths: AppPaths,
) -> None:
    container = AppContainer.create(paths=tmp_paths)
    await container.startup()
    try:
        app = create_app(container, ws_auth_timeout=2.0)
        async with TestClient(TestServer(app)) as client:
            owner_tok = container.auth.mint_desktop_owner_token()
            async with client.ws_connect("/ws") as ws:
                await ws.send_str(make_envelope("auth", {"token": owner_tok}).model_dump_json())
                auth_raw = await ws.receive_str(timeout=1.0)
                auth_env = RealtimeEnvelope.model_validate_json(auth_raw)
                assert auth_env.type == "auth_ok"
                assert auth_env.payload["is_admin"] is True

                # Ping responds immediately with canonical pong
                await ws.send_str(make_envelope("ping", {}).model_dump_json())
                pong_env = RealtimeEnvelope.model_validate_json(await ws.receive_str(timeout=1.0))
                assert pong_env.type == "pong"

                # Two quick chat turns on auto-created/shared session serialize cleanly
                await ws.send_str(
                    make_envelope(
                        "chat",
                        {"text": "Hello Aiko!", "attachments": []},
                        session_id="sess-ws-1",
                    ).model_dump_json()
                )
                await ws.send_str(
                    make_envelope(
                        "chat",
                        {"text": "Second question", "attachments": []},
                        session_id="sess-ws-1",
                    ).model_dump_json()
                )

                seen_types: list[str] = []
                end_count = 0
                while end_count < 2:
                    raw = await ws.receive_str(timeout=3.0)
                    env = RealtimeEnvelope.model_validate_json(raw)
                    assert env.session_id == "sess-ws-1"
                    seen_types.append(env.type)
                    if env.type == "chat_end":
                        end_count += 1

                assert "chat_start" in seen_types
                assert "chat_token" in seen_types
                assert "emotion_sync" in seen_types

                # Rate limit: 6 rapid pings within <2s triggers error rate_limited
                got_rate_limit = False
                for _ in range(7):
                    await ws.send_str(make_envelope("ping", {}).model_dump_json())
                deadline = asyncio.get_running_loop().time() + 1.5
                while asyncio.get_running_loop().time() < deadline:
                    try:
                        frame = RealtimeEnvelope.model_validate_json(
                            await ws.receive_str(timeout=0.3)
                        )
                    except TimeoutError:
                        break
                    if frame.type == "error" and frame.payload.get("code") == "rate_limited":
                        got_rate_limit = True
                        break
                assert got_rate_limit is True
    finally:
        await container.shutdown()


def test_dynamic_port_scanner_skips_occupied_port_and_publishes_port_json(
    tmp_paths: AppPaths,
) -> None:
    tmp_paths.ensure_directories()
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.bind(("127.0.0.1", 0))
    occupied_port = int(sock.getsockname()[1])
    try:
        chosen = find_available_port(
            host="127.0.0.1", start_port=occupied_port, end_port=occupied_port + 5
        )
        assert chosen > occupied_port
        write_port_file(tmp_paths.port_file, host="127.0.0.1", port=chosen)
        data = json.loads(tmp_paths.port_file.read_text(encoding="utf-8"))
        assert data["port"] == chosen
        assert data["host"] == "127.0.0.1"
    finally:
        sock.close()
