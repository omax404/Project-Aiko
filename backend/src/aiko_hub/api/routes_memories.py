"""Authenticated CRUD and FTS5 recall routes for unified MemoryStore."""

from __future__ import annotations

import json
from json import JSONDecodeError

from aiohttp import web
from pydantic import ValidationError

from aiko_hub.api.keys import CONTAINER_KEY
from aiko_hub.api.middleware import get_request_claim, json_error
from aiko_hub.contracts.api import MemoryCreateRequest
from aiko_hub.memory.store import MemoryAccessError


async def handle_list_memories(request: web.Request) -> web.Response:
    """GET /api/memories: List or FTS5-search owned semantic memories."""
    claim = get_request_claim(request)
    container = request.app[CONTAINER_KEY]
    query = request.query.get("q", "").strip()
    raw_limit = request.query.get("limit", "50")
    try:
        limit = int(raw_limit)
    except ValueError:
        return json_error(
            "validation_error", "Query parameter 'limit' must be an integer.", status=400
        )

    if query:
        items = await container.memories.recall(claim.sub, query, limit=limit)
    else:
        items = await container.memories.list_by_owner(claim.sub, limit=limit)
    return web.Response(
        text=json.dumps([item.model_dump() for item in items]),
        content_type="application/json",
    )


async def handle_create_memory(request: web.Request) -> web.Response:
    """POST /api/memories: Store or update an owned memory entry."""
    claim = get_request_claim(request)
    container = request.app[CONTAINER_KEY]
    try:
        body = MemoryCreateRequest.model_validate_json(await request.text())
    except (JSONDecodeError, ValidationError):
        return json_error("validation_error", "Invalid memory creation payload.", status=400)

    record = await container.memories.remember(
        owner_sub=claim.sub,
        content=body.content,
        category=body.category,
        importance=body.importance,
    )
    return web.Response(text=record.model_dump_json(), status=201, content_type="application/json")


async def handle_delete_memory(request: web.Request) -> web.Response:
    """DELETE /api/memories/{memory_id}: Delete an owned memory entry."""
    claim = get_request_claim(request)
    container = request.app[CONTAINER_KEY]
    memory_id = request.match_info.get("memory_id", "")
    try:
        deleted = await container.memories.delete(claim.sub, memory_id)
    except MemoryAccessError:
        return json_error("forbidden", "Memory belongs to another user.", status=403)
    if not deleted:
        return json_error("not_found", "Memory not found.", status=404)
    return web.Response(
        text=json.dumps({"deleted": True, "id": memory_id}), content_type="application/json"
    )


def register_memory_routes(app: web.Application) -> None:
    """Attach memory routes to app router."""
    app.router.add_get("/api/memories", handle_list_memories)
    app.router.add_post("/api/memories", handle_create_memory)
    app.router.add_delete("/api/memories/{memory_id}", handle_delete_memory)
