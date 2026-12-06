"""
core/api/session_routes.py
──────────────────────────
Session management and history handlers for Aiko Neural Hub.
"""
import json
import logging
import uuid
from aiohttp import web

from core.api.auth import get_request_user
from core.api.hub_state import hub
from core.api.schemas import (
    SessionCreate,
    SessionRename,
    SessionPin,
    SessionDelete,
)

logger = logging.getLogger("SessionRoutes")


async def handle_sessions(req):
    try:
        sessions = hub.memory.get_recent_sessions()
        return web.json_response({"sessions": sessions})
    except AttributeError as e:
        logger.error(f"Sessions endpoint memory error: {e}")
        return web.json_response({"error": "Memory not initialized"}, status=503)
    except (OSError, json.JSONDecodeError) as e:
        logger.error(f"Sessions endpoint I/O error: {e}")
        return web.json_response({"error": f"Failed to load sessions: {e}"}, status=500)


async def handle_create_session(req):
    try:
        data = await req.json()
        validated = SessionCreate(**data)
    except json.JSONDecodeError as e:
        return web.json_response({"error": f"Invalid JSON: {e}"}, status=400)
    except (TypeError, ValueError) as e:
        return web.json_response({"error": f"Validation error: {e}"}, status=400)
    except KeyError as e:
        return web.json_response({"error": f"Missing field: {e}"}, status=400)

    try:
        # Session IDs are client-supplied and optional; generate one so we never
        # create a history partition keyed by `None` (which serializes to "null"
        # and collides across all anonymous sessions).
        uid = validated.id or str(uuid.uuid4())
        hub.memory.history[uid] = []
        profile = hub.memory.get_profile(uid)
        profile["name"] = validated.title
        hub.memory._dirty_history = True
        hub.memory._dirty_profiles = True
        hub.memory._schedule_or_save()
        return web.json_response({"status": "success", "id": uid, "title": validated.title})
    except AttributeError as e:
        logger.error(f"Create session memory error: {e}")
        return web.json_response({"error": "Memory not initialized"}, status=503)
    except (OSError, json.JSONDecodeError) as e:
        logger.error(f"Create session I/O error: {e}")
        return web.json_response({"error": f"Failed to create session: {e}"}, status=500)


async def handle_rename_session(req):
    try:
        data = await req.json()
        validated = SessionRename(**data)
    except json.JSONDecodeError as e:
        return web.json_response({"error": f"Invalid JSON: {e}"}, status=400)
    except (TypeError, ValueError) as e:
        return web.json_response({"error": f"Validation error: {e}"}, status=400)
    except KeyError as e:
        return web.json_response({"error": f"Missing field: {e}"}, status=400)

    try:
        if hub.memory.rename_session(validated.id, validated.name):
            return web.json_response({"status": "success"})
        return web.json_response({"error": "Session not found"}, status=404)
    except AttributeError as e:
        logger.error(f"Rename session memory error: {e}")
        return web.json_response({"error": "Memory not initialized"}, status=503)
    except (OSError, json.JSONDecodeError) as e:
        logger.error(f"Rename session I/O error: {e}")
        return web.json_response({"error": f"Failed to rename session: {e}"}, status=500)


async def handle_pin_session(req):
    try:
        data = await req.json()
        validated = SessionPin(**data)
    except json.JSONDecodeError as e:
        return web.json_response({"error": f"Invalid JSON: {e}"}, status=400)
    except (TypeError, ValueError) as e:
        return web.json_response({"error": f"Validation error: {e}"}, status=400)
    except KeyError as e:
        return web.json_response({"error": f"Missing field: {e}"}, status=400)

    try:
        if hub.memory.pin_session(validated.id):
            return web.json_response({"status": "success"})
        return web.json_response({"error": "Session not found"}, status=404)
    except AttributeError as e:
        logger.error(f"Pin session memory error: {e}")
        return web.json_response({"error": "Memory not initialized"}, status=503)
    except (OSError, json.JSONDecodeError) as e:
        logger.error(f"Pin session I/O error: {e}")
        return web.json_response({"error": f"Failed to pin session: {e}"}, status=500)


async def handle_delete_session(req):
    sid = req.query.get("id")
    if not sid:
        try:
            data = await req.json()
            validated = SessionDelete(**data)
            sid = validated.id
        except json.JSONDecodeError:
            pass
        except (TypeError, ValueError, KeyError):
            pass

    if not sid:
        return web.json_response({"error": "Missing session id"}, status=400)

    try:
        if hub.memory.delete_session(sid):
            return web.json_response({"status": "success"})
        return web.json_response({"error": "Session not found"}, status=404)
    except AttributeError as e:
        logger.error(f"Delete session memory error: {e}")
        return web.json_response({"error": "Memory not initialized"}, status=503)
    except (OSError, json.JSONDecodeError) as e:
        logger.error(f"Delete session I/O error: {e}")
        return web.json_response({"error": f"Failed to delete session: {e}"}, status=500)


async def handle_history(req):
    try:
        auth_user = ""
        is_admin = False
        user_payload = get_request_user(req)
        if user_payload:
            auth_user = user_payload.get("sub", "")
            is_admin = bool(user_payload.get("is_admin", False))
        
        requested_uid = req.query.get("uid") or req.query.get("id")
        
        # If non-admin requests another user's history, reject with 403 Forbidden
        if requested_uid and requested_uid != auth_user and not is_admin:
            return web.json_response({"error": "Forbidden: Cannot access other users' history"}, status=403)
        
        sid = requested_uid or auth_user or hub.user_id
        mem, uid = hub.memory.get_user_data(sid)
        return web.json_response({"history": mem[uid]["history"]})
    except (KeyError, TypeError) as e:
        logger.error(f"History endpoint key error: {e}")
        return web.json_response({"error": f"User data not found: {e}"}, status=404)
    except AttributeError as e:
        logger.error(f"History endpoint memory error: {e}")
        return web.json_response({"error": "Memory not initialized"}, status=503)
    except (OSError, json.JSONDecodeError) as e:
        logger.error(f"History endpoint I/O error: {e}")
        return web.json_response({"error": f"Failed to load history: {e}"}, status=500)
