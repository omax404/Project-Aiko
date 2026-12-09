"""Authenticated session CRUD, history, export, and reminder REST endpoints."""

from __future__ import annotations

import json
from json import JSONDecodeError

from aiohttp import web
from pydantic import ValidationError

from aiko_hub.api.keys import CONTAINER_KEY
from aiko_hub.api.middleware import get_request_claim, json_error
from aiko_hub.contracts.api import (
    ReminderCreateRequest,
    SessionCreateRequest,
    SessionPatchRequest,
)
from aiko_hub.persistence.repositories import SessionAccessError


def _parse_int_query(request: web.Request, name: str, default: int) -> int:
    raw = request.query.get(name)
    if raw is None:
        return default
    return int(raw)


async def handle_list_sessions(request: web.Request) -> web.Response:
    """GET /api/sessions: List owned sessions sorted pinned-first, newest updated."""
    claim = get_request_claim(request)
    container = request.app[CONTAINER_KEY]
    try:
        limit = _parse_int_query(request, "limit", 100)
    except ValueError:
        return json_error("validation_error", "Invalid limit query parameter.", status=400)
    items = await container.sessions.list_by_owner(claim.sub, limit=limit)
    return web.Response(
        text=json.dumps([item.model_dump() for item in items]),
        content_type="application/json",
    )


async def handle_create_session(request: web.Request) -> web.Response:
    """POST /api/sessions: Create a new owned session thread."""
    claim = get_request_claim(request)
    container = request.app[CONTAINER_KEY]
    try:
        raw = await request.text()
        body = SessionCreateRequest.model_validate_json(raw or "{}")
    except (JSONDecodeError, ValidationError):
        return json_error("validation_error", "Invalid session creation payload.", status=400)

    try:
        summary = await container.sessions.create(
            owner_sub=claim.sub,
            title=body.title,
            session_id=body.id,
        )
    except SessionAccessError:
        return json_error(
            "forbidden", "Session identifier is already owned by another user.", status=403
        )
    return web.Response(text=summary.model_dump_json(), status=201, content_type="application/json")


async def handle_patch_session(request: web.Request) -> web.Response:
    """PATCH /api/sessions/{session_id}: Rename or toggle pin state."""
    claim = get_request_claim(request)
    container = request.app[CONTAINER_KEY]
    session_id = request.match_info.get("session_id", "")
    try:
        raw = await request.text()
        body = SessionPatchRequest.model_validate_json(raw)
    except (JSONDecodeError, ValidationError):
        return json_error("validation_error", "Invalid session update payload.", status=400)

    try:
        updated = await container.sessions.update(
            owner_sub=claim.sub,
            session_id=session_id,
            title=body.title,
            pinned=body.pinned,
        )
    except SessionAccessError:
        return json_error("not_found", "Session not found or inaccessible.", status=404)
    return web.Response(text=updated.model_dump_json(), content_type="application/json")


async def handle_delete_session(request: web.Request) -> web.Response:
    """DELETE /api/sessions/{session_id}: Delete session and cascade messages."""
    claim = get_request_claim(request)
    container = request.app[CONTAINER_KEY]
    session_id = request.match_info.get("session_id", "")
    try:
        deleted = await container.sessions.delete(claim.sub, session_id)
    except SessionAccessError:
        return json_error("forbidden", "Session belongs to another user.", status=403)
    if not deleted:
        return json_error("not_found", "Session not found.", status=404)
    return web.Response(
        text=json.dumps({"deleted": True, "id": session_id}), content_type="application/json"
    )


async def handle_list_messages(request: web.Request) -> web.Response:
    """GET /api/sessions/{session_id}/messages: Retrieve ordered message history."""
    claim = get_request_claim(request)
    container = request.app[CONTAINER_KEY]
    session_id = request.match_info.get("session_id", "")
    try:
        limit = _parse_int_query(request, "limit", 200)
        offset = _parse_int_query(request, "offset", 0)
        msgs = await container.messages.list_for_session(
            claim.sub, session_id, limit=limit, offset=offset
        )
    except ValueError:
        return json_error("validation_error", "Invalid pagination query parameters.", status=400)
    except SessionAccessError:
        return json_error("not_found", "Session not found or inaccessible.", status=404)
    return web.Response(
        text=json.dumps([msg.model_dump() for msg in msgs]),
        content_type="application/json",
    )


async def handle_export_session(request: web.Request) -> web.Response:
    """GET /api/sessions/{session_id}/export: Export full ordered session JSON."""
    claim = get_request_claim(request)
    container = request.app[CONTAINER_KEY]
    session_id = request.match_info.get("session_id", "")
    try:
        summary, msgs = await container.messages.export_session(claim.sub, session_id)
    except SessionAccessError:
        return json_error("not_found", "Session not found or inaccessible.", status=404)
    payload = {
        "session": summary.model_dump(),
        "messages": [msg.model_dump() for msg in msgs],
    }
    return web.Response(text=json.dumps(payload), content_type="application/json")


async def handle_list_reminders(request: web.Request) -> web.Response:
    """GET /api/reminders: List owned reminders ordered by due_at."""
    claim = get_request_claim(request)
    container = request.app[CONTAINER_KEY]
    items = await container.reminders.list_by_owner(claim.sub)
    return web.Response(
        text=json.dumps([item.model_dump() for item in items]),
        content_type="application/json",
    )


async def handle_create_reminder(request: web.Request) -> web.Response:
    """POST /api/reminders: Persist a new scheduled reminder."""
    claim = get_request_claim(request)
    container = request.app[CONTAINER_KEY]
    try:
        body = ReminderCreateRequest.model_validate_json(await request.text())
    except (JSONDecodeError, ValidationError):
        return json_error("validation_error", "Invalid reminder payload.", status=400)
    try:
        record = await container.reminders.create(
            owner_sub=claim.sub,
            text=body.text,
            due_at=body.due_at,
            session_id=body.session_id,
        )
    except SessionAccessError:
        return json_error("not_found", "Referenced session not found or inaccessible.", status=404)
    return web.Response(text=record.model_dump_json(), status=201, content_type="application/json")


async def handle_delete_reminder(request: web.Request) -> web.Response:
    """DELETE /api/reminders/{reminder_id}: Remove an owned reminder."""
    claim = get_request_claim(request)
    container = request.app[CONTAINER_KEY]
    reminder_id = request.match_info.get("reminder_id", "")
    try:
        deleted = await container.reminders.delete(claim.sub, reminder_id)
    except SessionAccessError:
        return json_error("forbidden", "Reminder belongs to another user.", status=403)
    if not deleted:
        return json_error("not_found", "Reminder not found.", status=404)
    return web.Response(
        text=json.dumps({"deleted": True, "id": reminder_id}), content_type="application/json"
    )


def register_session_routes(app: web.Application) -> None:
    """Attach session and reminder endpoints to app router."""
    app.router.add_get("/api/sessions", handle_list_sessions)
    app.router.add_post("/api/sessions", handle_create_session)
    app.router.add_patch("/api/sessions/{session_id}", handle_patch_session)
    app.router.add_delete("/api/sessions/{session_id}", handle_delete_session)
    app.router.add_get("/api/sessions/{session_id}/messages", handle_list_messages)
    app.router.add_get("/api/sessions/{session_id}/export", handle_export_session)
    app.router.add_get("/api/reminders", handle_list_reminders)
    app.router.add_post("/api/reminders", handle_create_reminder)
    app.router.add_delete("/api/reminders/{reminder_id}", handle_delete_reminder)
