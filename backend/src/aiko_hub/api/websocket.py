"""Authenticated real-time WebSocket hub with first-frame auth and per-session turns."""

from __future__ import annotations

import asyncio
import contextlib
import logging
import time
import uuid
from collections import deque
from dataclasses import dataclass, field
from typing import Any

from aiohttp import WSMsgType, web
from pydantic import ValidationError

from aiko_hub.api.keys import CONTAINER_KEY
from aiko_hub.container import AppContainer
from aiko_hub.contracts.envelope import (
    AuthOkPayload,
    AuthPayload,
    BranchPayload,
    ChatEndPayload,
    ChatPayload,
    ChatStartPayload,
    ChatTokenPayload,
    EmptyPayload,
    EnvelopeType,
    ErrorPayload,
    RealtimeEnvelope,
    SystemPayload,
    ToolRequestPayload,
    ToolResponsePayload,
    make_envelope,
)
from aiko_hub.contracts.settings import AppSettingsPatch, MemorySettingsPatch
from aiko_hub.security.injection import detect_prompt_injection, sanitize_user_text
from aiko_hub.security.jwt_auth import AuthError, AuthSessionClaim
from aiko_hub.tools.hitl import HitlContext, bind_hitl_context, reset_hitl_context

logger = logging.getLogger(__name__)

_RATE_LIMIT_MAX_FRAMES = 5
_RATE_LIMIT_WINDOW_SECONDS = 2.0


@dataclass(slots=True)
class _ClientConn:
    conn_id: str
    ws: web.WebSocketResponse
    claim: AuthSessionClaim
    timestamps: deque[float] = field(default_factory=deque)
    active_turns: dict[str, asyncio.Task[None]] = field(default_factory=dict)


class WsSessionHub:
    """Explicitly owned WebSocket session hub coordinating turns and emotion broadcasts."""

    def __init__(self, *, auth_timeout_seconds: float = 5.0) -> None:
        self._auth_timeout = auth_timeout_seconds
        self._clients: dict[str, _ClientConn] = {}
        self._session_locks: dict[str, asyncio.Lock] = {}

    def _get_session_lock(self, session_id: str) -> asyncio.Lock:
        lock = self._session_locks.get(session_id)
        if lock is None:
            lock = asyncio.Lock()
            self._session_locks[session_id] = lock
        return lock

    async def shutdown_all(self) -> None:
        """Close all connected sockets and cancel active turns cleanly."""
        for client in list(self._clients.values()):
            for task in list(client.active_turns.values()):
                task.cancel()
            if client.active_turns:
                await asyncio.gather(*client.active_turns.values(), return_exceptions=True)
            if not client.ws.closed:
                await client.ws.close(code=1001, message=b"Server shutting down")
        self._clients.clear()

    async def broadcast_envelope(self, envelope: RealtimeEnvelope) -> None:
        """Send a canonical envelope to all active authenticated sockets."""
        raw = envelope.model_dump_json()
        for client in list(self._clients.values()):
            if not client.ws.closed:
                with contextlib.suppress(ConnectionResetError, RuntimeError):
                    await client.ws.send_str(raw)

    async def handle_ws(self, request: web.Request) -> web.WebSocketResponse:
        """GET /ws: Authenticate via first-frame JWT within 5s and process typed frames."""
        container = request.app[CONTAINER_KEY]
        ws = web.WebSocketResponse(heartbeat=30.0)
        await ws.prepare(request)

        claim = await self._authenticate_first_frame(ws, container)
        if claim is None:
            return ws

        conn_id = uuid.uuid4().hex
        client = _ClientConn(conn_id=conn_id, ws=ws, claim=claim)
        self._clients[conn_id] = client

        await self._send(
            ws,
            "auth_ok",
            AuthOkPayload(
                sub=claim.sub,
                is_admin=claim.is_admin,
                token_type=claim.token_type,
            ),
        )

        try:
            async for msg in ws:
                if msg.type != WSMsgType.TEXT:
                    if msg.type in {WSMsgType.CLOSE, WSMsgType.CLOSED, WSMsgType.ERROR}:
                        break
                    continue

                if not self._allow_frame(client):
                    await self._send(
                        ws,
                        "error",
                        ErrorPayload(
                            code="rate_limited",
                            message="Rate limit exceeded (max 5 frames per 2s).",
                        ),
                    )
                    continue

                await self._dispatch_text_frame(client, container, msg.data)
        finally:
            self._clients.pop(conn_id, None)
            container.hitl.cancel_for_connection(conn_id)
            tasks = list(client.active_turns.values())
            for task in tasks:
                task.cancel()
            if tasks:
                await asyncio.gather(*tasks, return_exceptions=True)
            client.active_turns.clear()

        return ws

    async def _authenticate_first_frame(
        self, ws: web.WebSocketResponse, container: AppContainer
    ) -> AuthSessionClaim | None:
        try:
            msg = await asyncio.wait_for(ws.receive(), timeout=self._auth_timeout)
        except TimeoutError:
            await self._send(
                ws,
                "error",
                ErrorPayload(code="auth_timeout", message="Authentication frame timed out."),
            )
            await ws.close(code=4001, message=b"Auth timeout")
            return None

        if msg.type != WSMsgType.TEXT:
            await ws.close(code=4001, message=b"Expected text auth frame")
            return None

        try:
            env = RealtimeEnvelope.model_validate_json(msg.data)
            if env.type != "auth":
                raise AuthError("First frame must have type 'auth'")
            auth_payload = AuthPayload.model_validate(env.payload)
            return container.auth.verify_token(auth_payload.token)
        except (ValidationError, ValueError, AuthError):
            await self._send(
                ws,
                "error",
                ErrorPayload(code="unauthorized", message="Authentication failed."),
            )
            await ws.close(code=4001, message=b"Unauthorized")
            return None

    def _allow_frame(self, client: _ClientConn) -> bool:
        now = time.monotonic()
        cutoff = now - _RATE_LIMIT_WINDOW_SECONDS
        while client.timestamps and client.timestamps[0] < cutoff:
            client.timestamps.popleft()
        if len(client.timestamps) >= _RATE_LIMIT_MAX_FRAMES:
            return False
        client.timestamps.append(now)
        return True

    async def _dispatch_text_frame(
        self, client: _ClientConn, container: AppContainer, raw_text: str
    ) -> None:
        try:
            envelope = RealtimeEnvelope.model_validate_json(raw_text)
        except (ValidationError, ValueError):
            await self._send(
                client.ws,
                "error",
                ErrorPayload(code="invalid_frame", message="Malformed envelope payload."),
            )
            return

        if envelope.type == "ping":
            await self._send(client.ws, "pong", EmptyPayload(), session_id=envelope.session_id)
            return

        if envelope.type == "tool_response":
            resp_payload = ToolResponsePayload.model_validate(envelope.payload)
            accepted = container.hitl.resolve_response(
                connection_id=client.conn_id,
                is_admin=client.claim.is_admin,
                payload=resp_payload,
            )
            if not accepted:
                await self._send(
                    client.ws,
                    "error",
                    ErrorPayload(
                        code="hitl_rejected",
                        message="Tool approval rejected or mismatched connection.",
                    ),
                    session_id=envelope.session_id,
                )
            return

        if envelope.type == "system":
            await self._handle_system_frame(client, container, envelope)
            return

        if envelope.type in {"chat", "branch"}:
            self._spawn_turn_task(client, container, envelope)
            return

        await self._send(
            client.ws,
            "error",
            ErrorPayload(
                code="unsupported_type", message=f"Unsupported frame type: {envelope.type}"
            ),
            session_id=envelope.session_id,
        )

    async def _handle_system_frame(
        self,
        client: _ClientConn,
        container: AppContainer,
        envelope: RealtimeEnvelope,
    ) -> None:
        sys_payload = SystemPayload.model_validate(envelope.payload)
        if sys_payload.action == "cancel_turn":
            for task in list(client.active_turns.values()):
                task.cancel()
            return

        if not client.claim.is_admin:
            await self._send(
                client.ws,
                "error",
                ErrorPayload(code="forbidden", message="Administrator privilege required."),
                session_id=envelope.session_id,
            )
            return

        if sys_payload.action == "reload_config":
            await container.settings.reload()
        elif sys_payload.action == "proactive_toggle":
            patch = AppSettingsPatch(
                memory=MemorySettingsPatch(
                    proactive_enabled=sys_payload.state,
                    proactive_interval_seconds=sys_payload.interval,
                )
            )
            await container.settings.patch(patch)

    def _spawn_turn_task(
        self,
        client: _ClientConn,
        container: AppContainer,
        envelope: RealtimeEnvelope,
    ) -> None:
        turn_id = uuid.uuid4().hex
        task = asyncio.create_task(
            self._run_chat_turn(client, container, envelope, turn_id),
            name=f"aiko:ws_turn:{turn_id[:8]}",
        )
        client.active_turns[turn_id] = task
        task.add_done_callback(lambda _t: client.active_turns.pop(turn_id, None))

    async def _run_chat_turn(
        self,
        client: _ClientConn,
        container: AppContainer,
        envelope: RealtimeEnvelope,
        turn_id: str,
    ) -> None:
        session_id = envelope.session_id or uuid.uuid4().hex
        if envelope.type == "chat":
            chat_p = ChatPayload.model_validate(envelope.payload)
            raw_text = chat_p.text
            attachments = list(chat_p.attachments or [])
        else:
            branch_p = BranchPayload.model_validate(envelope.payload)
            raw_text = branch_p.text
            attachments = list(branch_p.attachments or [])

        clean_text, _ = sanitize_user_text(raw_text)
        injection_hits = detect_prompt_injection(clean_text)
        if injection_hits:
            logger.warning("Prompt injection rules matched (%s)", ",".join(injection_hits))
            await self._send(
                client.ws,
                "error",
                ErrorPayload(
                    code="prompt_injection_blocked",
                    message="Input blocked by safety policy.",
                ),
                session_id=session_id,
            )
            return

        lock = self._get_session_lock(session_id)

        async def _send_hitl_req(req: ToolRequestPayload) -> None:
            await self._send(client.ws, "tool_request", req, session_id=session_id)

        hitl_ctx = HitlContext(
            connection_id=client.conn_id,
            session_id=session_id,
            actor_sub=client.claim.sub,
            is_admin=client.claim.is_admin,
            send_request=_send_hitl_req,
        )
        tok = bind_hitl_context(hitl_ctx)
        try:
            async with lock:
                user_msg_id = uuid.uuid4().hex
                session_summary, _ = await container.messages.append_message(
                    owner_sub=client.claim.sub,
                    session_id=session_id,
                    role="user",
                    content=clean_text,
                    attachments=attachments,
                    message_id=user_msg_id,
                )
                resolved_sid = session_summary.id
                await self._send(
                    client.ws,
                    "chat_start",
                    ChatStartPayload(message_id=user_msg_id, role="user", text=clean_text),
                    session_id=resolved_sid,
                )

                reply_msg_id = uuid.uuid4().hex
                snap = container.emotions.apply_stimulus(clean_text)
                reply_text = f"Acknowledged: {clean_text}" if clean_text else "Ready."
                await self._send(
                    client.ws,
                    "chat_token",
                    ChatTokenPayload(
                        message_id=reply_msg_id,
                        token=reply_text,
                        emotion=snap.dominant_emotion,
                    ),
                    session_id=resolved_sid,
                )
                await container.messages.append_message(
                    owner_sub=client.claim.sub,
                    session_id=resolved_sid,
                    role="assistant",
                    content=reply_text,
                    emotion=snap.dominant_emotion,
                    message_id=reply_msg_id,
                )
                await self._send(
                    client.ws,
                    "chat_end",
                    ChatEndPayload(
                        message_id=reply_msg_id,
                        role="assistant",
                        text=reply_text,
                        emotion=snap.dominant_emotion,
                    ),
                    session_id=resolved_sid,
                )
                await self.broadcast_envelope(
                    make_envelope(
                        "emotion_sync",
                        container.emotions.to_sync_payload(),
                        session_id=resolved_sid,
                    )
                )
        except asyncio.CancelledError:
            logger.info("Cancelled active WebSocket turn %s", turn_id)
            raise
        finally:
            reset_hitl_context(tok)

    async def _send(
        self,
        ws: web.WebSocketResponse,
        msg_type: EnvelopeType,
        payload: Any,
        *,
        session_id: str | None = None,
    ) -> None:
        if ws.closed:
            return
        env = make_envelope(msg_type, payload, session_id=session_id)
        with contextlib.suppress(ConnectionResetError, RuntimeError):
            await ws.send_str(env.model_dump_json())
