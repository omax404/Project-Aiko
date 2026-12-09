"""Public system status, health, non-admin token, and emotion snapshot routes."""

from __future__ import annotations

from datetime import UTC, datetime

from aiohttp import web

from aiko_hub.api.keys import CONTAINER_KEY
from aiko_hub.api.middleware import json_error
from aiko_hub.contracts.api import HealthResponse, StatusResponse, TokenResponse
from aiko_hub.security.jwt_auth import (
    BROWSER_ROLE,
    has_proxy_forwarding_headers,
    is_loopback_peer,
)


async def handle_status(request: web.Request) -> web.Response:
    """GET /status: Public service readiness and bound port."""
    container = request.app[CONTAINER_KEY]
    payload = StatusResponse(
        status="online",
        version="3.0.0",
        hub_port=container.hub_port,
    )
    return web.Response(text=payload.model_dump_json(), content_type="application/json")


async def handle_health(request: web.Request) -> web.Response:
    """GET /health: Subsystem health checks without exposing secrets or paths."""
    container = request.app[CONTAINER_KEY]
    db_ok = container.db.is_connected
    queue_ok = container.write_queue.is_running
    overall: str = "healthy" if (db_ok and queue_ok) else "degraded"
    payload = HealthResponse(
        status="healthy" if overall == "healthy" else "degraded",
        timestamp=datetime.now(tz=UTC).isoformat(),
        subsystems={
            "database": "online" if db_ok else "offline",
            "write_queue": "online" if queue_ok else "offline",
            "settings": "online",
        },
    )
    return web.Response(text=payload.model_dump_json(), content_type="application/json")


async def handle_token(request: web.Request) -> web.Response:
    """GET /token: Issue non-admin browser JWT exclusively to direct loopback clients."""
    if not is_loopback_peer(request.remote) or has_proxy_forwarding_headers(request.headers):
        return json_error(
            "forbidden",
            "Token endpoint permits direct local loopback access only.",
            status=403,
        )
    container = request.app[CONTAINER_KEY]
    token = container.auth.mint_browser_token()
    payload = TokenResponse(
        token=token,
        is_admin=False,
        token_type=BROWSER_ROLE,
        expires_hours=1,
    )
    return web.Response(text=payload.model_dump_json(), content_type="application/json")


async def handle_emotions(request: web.Request) -> web.Response:
    """GET /api/emotions: Read current server-authoritative emotion snapshot."""
    container = request.app[CONTAINER_KEY]
    snapshot = container.emotions.snapshot()
    return web.Response(text=snapshot.model_dump_json(), content_type="application/json")


def register_system_routes(app: web.Application) -> None:
    """Attach system, token, and emotion routes to app router."""
    app.router.add_get("/status", handle_status)
    app.router.add_get("/health", handle_health)
    app.router.add_get("/token", handle_token)
    app.router.add_get("/api/emotions", handle_emotions)
