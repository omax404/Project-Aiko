"""Admin-only HITL action audit log and reversible undo REST routes."""

from __future__ import annotations

import json

from aiohttp import web

from aiko_hub.api.keys import CONTAINER_KEY
from aiko_hub.api.middleware import json_error, require_admin
from aiko_hub.contracts.api import UndoResponse
from aiko_hub.tools.hitl import HitlExecutionError


async def handle_list_audit_log(request: web.Request) -> web.Response:
    """GET /api/actions/log: Read recent persisted HITL audit entries (admin only)."""
    require_admin(request)
    container = request.app[CONTAINER_KEY]
    raw_limit = request.query.get("limit", "100")
    try:
        limit = int(raw_limit)
    except ValueError:
        return json_error(
            "validation_error", "Query parameter 'limit' must be an integer.", status=400
        )

    records = await container.audit_repo.list_recent(limit=limit)
    body = json.dumps([item.model_dump() for item in records])
    return web.Response(text=body, content_type="application/json")


async def handle_undo_action(request: web.Request) -> web.Response:
    """POST /api/actions/{action_id}/undo: Revert a reversible executed action (admin only)."""
    require_admin(request)
    container = request.app[CONTAINER_KEY]
    action_id = request.match_info.get("action_id", "")
    try:
        undone = await container.hitl.undo_action(action_id)
    except HitlExecutionError as exc:
        msg = str(exc)
        status = 404 if "not found" in msg.lower() else 409
        return json_error("undo_failed", msg, status=status)

    resp = UndoResponse(status="undone", action_id=undone.id, detail=undone.detail)
    return web.Response(text=resp.model_dump_json(), content_type="application/json")


def register_action_routes(app: web.Application) -> None:
    """Attach admin action audit & undo endpoints to app router."""
    app.router.add_get("/api/actions/log", handle_list_audit_log)
    app.router.add_post("/api/actions/{action_id}/undo", handle_undo_action)
