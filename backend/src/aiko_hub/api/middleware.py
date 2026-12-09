"""aiohttp middlewares for CORS containment, sanitized errors, and HS256 JWT auth."""

from __future__ import annotations

import logging
import uuid
from urllib.parse import urlsplit

from aiohttp import web
from aiohttp.typedefs import Handler

from aiko_hub.contracts.api import ErrorResponse
from aiko_hub.logging import reset_correlation_id, set_correlation_id
from aiko_hub.security.jwt_auth import (
    OWNER_ROLE,
    AuthError,
    AuthSessionClaim,
    JwtAuthManager,
)

logger = logging.getLogger(__name__)

_PUBLIC_PATHS = frozenset({"/status", "/health", "/token", "/ws"})
_LOOPBACK_ORIGIN_HOSTS = frozenset({"localhost", "127.0.0.1", "::1", "tauri.localhost"})
_ALLOWED_ORIGIN_SCHEMES = frozenset({"http", "https", "tauri"})


def json_error(code: str, message: str, *, status: int) -> web.Response:
    """Serialize a canonical ErrorResponse payload safely."""
    body = ErrorResponse(code=code, message=message).model_dump_json()
    return web.Response(text=body, status=status, content_type="application/json")


def get_request_claim(request: web.Request) -> AuthSessionClaim:
    """Extract verified AuthSessionClaim attached by auth middleware."""
    claim = request.get("auth_claim")
    if not isinstance(claim, AuthSessionClaim):
        raise web.HTTPUnauthorized(
            text=ErrorResponse(
                code="unauthorized", message="Authentication required"
            ).model_dump_json(),
            content_type="application/json",
        )
    return claim


def require_admin(request: web.Request) -> AuthSessionClaim:
    """Enforce desktop_owner administrator privilege on sensitive REST endpoints."""
    claim = get_request_claim(request)
    if not (claim.is_admin and claim.token_type == OWNER_ROLE):
        raise web.HTTPForbidden(
            text=ErrorResponse(
                code="forbidden", message="Administrator privilege required"
            ).model_dump_json(),
            content_type="application/json",
        )
    return claim


def _is_allowed_origin(origin: str) -> bool:
    parsed = urlsplit(origin)
    host = (parsed.hostname or "").lower()
    return parsed.scheme.lower() in _ALLOWED_ORIGIN_SCHEMES and host in _LOOPBACK_ORIGIN_HOSTS


def create_cors_middleware() -> web.Middleware:
    """Allow strict loopback and Tauri origins without wildcard origins."""

    @web.middleware
    async def cors_middleware(request: web.Request, handler: Handler) -> web.StreamResponse:
        origin = request.headers.get("Origin")
        allowed_origin = origin if origin and _is_allowed_origin(origin) else None

        if request.method == "OPTIONS":
            response: web.StreamResponse = web.Response(status=204)
        else:
            response = await handler(request)

        if allowed_origin is not None:
            response.headers["Access-Control-Allow-Origin"] = allowed_origin
            response.headers["Vary"] = "Origin"
            response.headers["Access-Control-Allow-Headers"] = "Authorization, Content-Type"
            response.headers["Access-Control-Allow-Methods"] = "GET, POST, PATCH, DELETE, OPTIONS"
        return response

    return cors_middleware


def create_error_middleware() -> web.Middleware:
    """Attach correlation IDs and catch unhandled errors without leaking details."""

    @web.middleware
    async def error_middleware(request: web.Request, handler: Handler) -> web.StreamResponse:
        cid = request.headers.get("X-Correlation-ID") or uuid.uuid4().hex[:12]
        tok = set_correlation_id(cid)
        try:
            response = await handler(request)
            response.headers["X-Correlation-ID"] = cid
            return response
        except web.HTTPException:
            raise
        except Exception:
            logger.exception("Unhandled HTTP error on %s %s", request.method, request.path)
            resp = json_error(
                "internal_error",
                "An unexpected internal error occurred.",
                status=500,
            )
            resp.headers["X-Correlation-ID"] = cid
            return resp
        finally:
            reset_correlation_id(tok)

    return error_middleware


def create_auth_middleware(auth_manager: JwtAuthManager) -> web.Middleware:
    """Authenticate protected REST requests exclusively via Bearer authorization header."""

    @web.middleware
    async def auth_middleware(request: web.Request, handler: Handler) -> web.StreamResponse:
        if request.method == "OPTIONS":
            return await handler(request)
        if request.path in _PUBLIC_PATHS or (
            request.method == "GET" and request.path.startswith("/uploads/")
        ):
            return await handler(request)

        auth_header = request.headers.get("Authorization", "")
        if not auth_header.startswith("Bearer "):
            return json_error(
                "unauthorized",
                "Missing Bearer authorization header.",
                status=401,
            )
        token = auth_header[7:].strip()
        try:
            claim = auth_manager.verify_token(token)
        except AuthError:
            return json_error(
                "unauthorized",
                "Invalid or expired authentication token.",
                status=401,
            )

        request["auth_claim"] = claim
        return await handler(request)

    return auth_middleware
