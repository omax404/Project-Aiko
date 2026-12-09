"""Admin-protected settings read, patch, and reload routes."""

from __future__ import annotations

from json import JSONDecodeError

from aiohttp import web
from pydantic import ValidationError

from aiko_hub.api.keys import CONTAINER_KEY
from aiko_hub.api.middleware import json_error, require_admin
from aiko_hub.config.store import ConfigValidationError
from aiko_hub.contracts.settings import AppSettingsPatch


async def handle_get_settings(request: web.Request) -> web.Response:
    """GET /api/settings: Return redacted configuration for desktop admin."""
    require_admin(request)
    container = request.app[CONTAINER_KEY]
    redacted = container.settings.get_redacted()
    return web.Response(text=redacted.model_dump_json(), content_type="application/json")


async def handle_patch_settings(request: web.Request) -> web.Response:
    """PATCH /api/settings: Validate, preserve masked secrets, and persist atomically."""
    require_admin(request)
    container = request.app[CONTAINER_KEY]
    try:
        raw_body = await request.text()
        patch = AppSettingsPatch.model_validate_json(raw_body)
        updated = await container.settings.patch(patch)
    except (JSONDecodeError, ValidationError, ConfigValidationError):
        return json_error(
            "validation_error",
            "Settings update failed validation or URL security policy.",
            status=400,
        )
    return web.Response(text=updated.model_dump_json(), content_type="application/json")


async def handle_reload_settings(request: web.Request) -> web.Response:
    """POST /api/settings/reload: Reload persisted configuration from disk."""
    require_admin(request)
    container = request.app[CONTAINER_KEY]
    reloaded = await container.settings.reload()
    return web.Response(text=reloaded.model_dump_json(), content_type="application/json")


def register_settings_routes(app: web.Application) -> None:
    """Attach admin settings endpoints to app router."""
    app.router.add_get("/api/settings", handle_get_settings)
    app.router.add_patch("/api/settings", handle_patch_settings)
    app.router.add_post("/api/settings/reload", handle_reload_settings)
