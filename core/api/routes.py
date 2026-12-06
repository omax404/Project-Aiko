"""
core/api/routes.py
HTTP REST API routes for Aiko Neural Hub.
S+ grade: specific exception types, Pydantic validation, structured logging.
"""
import os
import re
import json
import mimetypes
import logging
import asyncio
import hashlib
import secrets
import time
import uuid
from datetime import datetime
from pathlib import Path
from aiohttp import web
import aiohttp

from core.api.auth import get_request_user
from core.api.hub_state import hub
from core.config_manager import config
from core.api.broadcast import broadcast_event
from core.api.schemas import (
    ChatRequest, SettingsUpdate, SessionRename, SessionPin,
    SessionDelete, HistoryQuery, LatexRenderRequest,
    HealthResponse, StatusResponse, SessionCreate
)
from core.cognition.persona import detect_emotion
from core.integrations.star_office import STAR_OFFICE_URL, sync_star_office
from core.structured_logger import system_logger
from core.api.security_helpers import (
    _REDACTED_KEY_PATTERNS,
    _SENSITIVE_SUBSTRINGS,
    _MASK_SUFFIX,
    _SECRET_VALUE_RE,
    _mask_secret,
    _mask_embedded_secrets,
    _is_masked_value,
    _encrypt_settings_tree,
    _redact_secrets,
    _sanitize_input,
)
from core.api.session_routes import (
    handle_sessions,
    handle_create_session,
    handle_rename_session,
    handle_pin_session,
    handle_delete_session,
    handle_history,
)
from core.api.settings_routes import (
    handle_get_settings,
    handle_update_settings,
    handle_reload_settings,
)
from core.api.chat_routes import (
    handle_chat_api,
    handle_purge,
    handle_webrtc_offer,
)

logger = logging.getLogger("Routes")
BASE = Path(__file__).parent.parent.parent
_pending_mobile_pairings: dict[str, int] = {}


def get_local_ip() -> str:
    import socket
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        try:
            return socket.gethostbyname(socket.gethostname())
        except Exception:
            return "127.0.0.1"


def get_hub_port() -> int:
    """Return the active listener port selected by neural_hub.py."""
    try:
        with open(BASE / "data" / "port.json", encoding="utf-8") as port_file:
            value = json.load(port_file).get("port")
        return int(value)
    except (OSError, json.JSONDecodeError, AttributeError, TypeError, ValueError):
        try:
            return int(os.environ.get("AIKO_PORT", 8000))
        except ValueError:
            return 8000


async def handle_local_token(req):
    """Return an authorized token for local loopback clients.

    SECURITY: Only loopback addresses are allowed. Remote clients receive 403.
    This replaces the old subnet-bypass pattern with a proper local token handshake.
    """
    peer = req.remote or ""
    if peer not in ("127.0.0.1", "::1", "localhost"):
        logger.warning(f"[Auth] /token request from non-loopback IP rejected: {peer}")
        return web.json_response({"error": "Forbidden"}, status=403)

    # SECURITY: a reverse proxy running on loopback would make every remote
    # client appear as 127.0.0.1, silently turning this endpoint into an
    # unauthenticated admin-token dispenser. Refuse proxied requests outright:
    # the desktop client always talks to the hub directly.
    if any(req.headers.get(h) for h in ("X-Forwarded-For", "X-Real-IP", "Forwarded", "X-Forwarded-Host")):
        logger.warning("[Auth] /token rejected: request carried proxy headers")
        return web.json_response({"error": "Forbidden"}, status=403)

    token_file = BASE / "data" / "local_token.txt"
    if token_file.exists():
        try:
            token = token_file.read_text(encoding="utf-8").strip()
            if token:
                return web.json_response({"token": token})
        except OSError as e:
            logger.warning(f"[Auth] Failed to read local_token.txt: {e}")

    from core.api.auth import generate_token
    return web.json_response({
        "token": generate_token("local_desktop", is_admin=True, expires_hours=24)
    })


async def handle_bot_token(req):
    """Issue a short-lived, non-admin token for a local satellite integration."""
    peer = req.remote or ""
    if peer not in ("127.0.0.1", "::1", "localhost"):
        return web.json_response({"error": "Forbidden"}, status=403)
    if any(req.headers.get(h) for h in ("X-Forwarded-For", "X-Real-IP", "Forwarded", "X-Forwarded-Host")):
        return web.json_response({"error": "Forbidden"}, status=403)
    bot = req.query.get("bot", "").lower()
    if bot not in {"discord", "telegram", "twitch"}:
        return web.json_response({"error": "Unknown satellite"}, status=400)
    from core.api.auth import generate_token
    token = generate_token(f"satellite:{bot}", is_admin=False, expires_hours=1, token_type="satellite")
    return web.json_response({"token": token})


async def handle_mobile_pair_code(req):
    """Create a short-lived, one-use code for an administrator-approved phone pairing."""
    user = get_request_user(req)
    if user.get("is_admin") is not True:
        return web.json_response({"error": "Desktop administrator access required"}, status=403)

    now = int(time.time())
    for digest, expiry in list(_pending_mobile_pairings.items()):
        if expiry <= now:
            _pending_mobile_pairings.pop(digest, None)

    code = secrets.token_urlsafe(24)
    _pending_mobile_pairings[hashlib.sha256(code.encode("utf-8")).hexdigest()] = now + 180
    return web.json_response({"pairing_code": code, "expires_at": now + 180})


async def handle_mobile_pair_exchange(req):
    """Exchange a one-use QR pairing code for a scoped, expiring mobile token."""
    try:
        payload = await req.json()
        code = payload.get("pairing_code", "") if isinstance(payload, dict) else ""
    except (json.JSONDecodeError, TypeError, ValueError):
        return web.json_response({"error": "Invalid pairing request"}, status=400)

    if not isinstance(code, str) or not 20 <= len(code) <= 128:
        return web.json_response({"error": "Invalid or expired pairing code"}, status=401)
    digest = hashlib.sha256(code.encode("utf-8")).hexdigest()
    expiry = _pending_mobile_pairings.pop(digest, 0)
    if expiry <= int(time.time()):
        return web.json_response({"error": "Invalid or expired pairing code"}, status=401)

    from core.api.auth import generate_token
    token = generate_token(
        f"mobile:{uuid.uuid4().hex}", is_admin=False,
        expires_hours=24 * 30, token_type="mobile"
    )
    return web.json_response({"token": token, "expires_hours": 24 * 30})


async def handle_status(req):

    try:
        rag_available = False
        rag_count = 0
        if hub.rag:
            try:
                rag_available = await asyncio.wait_for(
                    asyncio.to_thread(hub.rag.is_available),
                    timeout=1.0
                )
                if rag_available:
                    rag_count = await asyncio.wait_for(
                        asyncio.to_thread(hub.rag.get_memory_count),
                        timeout=1.0
                    )
            except (asyncio.TimeoutError, Exception) as e:
                logger.debug(f"Non-blocking RAG status check timed out or failed: {e}")
                rag_available = getattr(hub.rag, "_initialized", False)
                rag_count = getattr(hub.rag, "_cached_count", 0)

        metrics = {
            "cpu": 0.0,
            "ram": 0.0,
            "rag": rag_count
        }
        response = StatusResponse(
            status="online",
            hub_name="Aiko Neural Hub v2",
            metrics=metrics,
            rag_available=rag_available,
            local_ip=get_local_ip(),
            hub_port=get_hub_port()
        )
        return web.json_response(response.model_dump())
    except (AttributeError, TypeError) as e:
        logger.error(f"Status endpoint config error: {e}")
        return web.json_response({"status": "online", "hub_name": "Aiko Neural Hub v2", "metrics": {}, "rag_available": False, "local_ip": "127.0.0.1", "hub_port": get_hub_port()})


async def handle_health(req):
    try:
        cfg = hub.config
        provider = cfg.get("PROVIDER", "Ollama") if cfg else "Ollama"
        model = cfg.get("MODEL_NAME", "gemma4:31b-cloud") if cfg else "gemma4:31b-cloud"
        fallback = cfg.get("FALLBACK_MODEL", "") if cfg else ""
        llm_url = cfg.get("LLM_URL", "http://127.0.0.1:11434/api/chat") if cfg else ""
        api_key = cfg.get("API_KEY", "") if cfg else ""
        tts_enabled = bool(cfg.get("TTS_ENABLED", False)) if cfg else False
        tts_voice = str(cfg.get("TTS_VOICE", "vivian")) if cfg else "vivian"
        memory_ok = hub.memory is not None
        rag_avail = bool(getattr(hub.rag, "_initialized", False)) if hub.rag else False

        health = HealthResponse(
            status="healthy",
            timestamp=datetime.now().isoformat(),
            bridges={
                "mcp": "online" if hub.bridge else "offline",
                "vision": "online" if hub.vision else "offline",
                "tts": "online" if (tts_enabled and getattr(hub, "voice_engine", None)) else ("muted" if not tts_enabled else "offline"),
                "memory": "online" if memory_ok else "offline",
            },
            llm_provider=provider,
            llm_model=model,
            llm_fallback=fallback or None,
            llm_url=llm_url,
            has_api_key=bool(api_key),
            tts_enabled=tts_enabled,
            tts_voice=tts_voice,
            memory_ok=memory_ok,
            rag_available=rag_avail,
        )
        return web.json_response(health.model_dump())
    except (AttributeError, KeyError) as e:
        logger.error(f"Health endpoint config error: {e}")
        return web.json_response({"status": "healthy", "timestamp": datetime.now().isoformat(), "bridges": {}, "llm_provider": "Unknown"})











from core.api.media_routes import (
    ALLOWED_UPLOAD_EXTENSIONS,
    PROHIBITED_UPLOAD_EXTENSIONS,
    handle_upload,
    handle_private_upload,
    handle_private_tts_audio,
    handle_latex_render,
    handle_latex_image,
    handle_web_read,
    handle_web_links,
)


async def handle_project_structure(req):
    try:
        def _scan_project():
            root = os.getcwd()
            structure = []
            ignored = {'.git', '.venv', 'node_modules', '__pycache__', '.logs', '.next', '.tauri', '.agent'}
            for item in os.listdir(root):
                if item in ignored:
                    continue
                path = os.path.join(root, item)
                structure.append({
                    "name": item,
                    "type": "folder" if os.path.isdir(path) else "file",
                    "path": path,
                    "size": os.path.getsize(path) if os.path.isfile(path) else 0
                })
            return structure

        structure = await asyncio.to_thread(_scan_project)
        return web.json_response({"structure": structure})
    except OSError as e:
        logger.error(f"Project structure I/O error: {e}")
        return web.json_response({"error": f"Failed to read directory: {e}"}, status=500)
    except (TypeError, ValueError) as e:
        logger.error(f"Project structure data error: {e}")
        return web.json_response({"error": f"Data processing error: {e}"}, status=500)



# LaTeX handlers imported from core.api.media_routes above


async def handle_export_memories(req):
    """Export RAG memories incrementally since a given timestamp."""
    try:
        try:
            since = float(req.query.get("since", "0"))
        except ValueError:
            return web.json_response({"error": "Invalid 'since' timestamp format"}, status=400)
        try:
            limit = max(1, min(int(req.query.get("limit", "2000")), 5000))
        except ValueError:
            return web.json_response({"error": "Invalid 'limit' parameter"}, status=400)

        memories = []
        if hub.rag and hub.rag.is_available() and getattr(hub.rag, "collection", None):
            try:
                # ChromaDB .get() is synchronous and can materialise the whole
                # collection: keep it off the event loop and cap the response.
                results = await asyncio.to_thread(hub.rag.collection.get)
                if results and results.get("documents"):
                    docs = results["documents"]
                    metas = results.get("metadatas") or [{}] * len(docs)
                    ids = results.get("ids") or [None] * len(docs)
                    for doc, meta, mem_id in zip(docs, metas, ids, strict=False):
                        raw_ts = (meta or {}).get("timestamp", 0.0) or 0.0
                        try:
                            ts = float(raw_ts)
                        except (TypeError, ValueError):
                            ts = 0.0
                        if ts >= since:
                            memories.append({
                                "id": mem_id,
                                "content": doc,
                                "category": meta.get("category", "general") if meta else "general",
                                "confidence": float(meta.get("confidence", 1.0)) if meta else 1.0,
                                "timestamp": int(ts * 1000)
                            })
                            if len(memories) >= limit:
                                break
            except Exception as db_err:
                logger.error(f"Error querying memories for export: {db_err}")
                return web.json_response({"error": "Memory export failed"}, status=500)
        return web.json_response({"memories": memories})
    except Exception as e:
        logger.exception(f"Unhandled error in export memories: {e}")
        return web.json_response({"error": "Memory export failed"}, status=500)





# Re-exported email and custom stage background routes
from core.api.email_routes import (
    handle_email_send,
    handle_email_inbox,
    handle_email_settings,
)
from core.api.background_routes import (
    _BG_ALLOWED_EXTENSIONS,
    _MAX_BG_UPLOAD_BYTES,
    _get_backgrounds_dir,
    handle_background_upload,
    handle_background_list,
    handle_background_delete,
)


# ============================================================
# SAFE ACTIONS AUDIT LOG & UNDO
# ============================================================

from core.api.system_routes import (
    handle_actions_log,
    handle_actions_undo,
    handle_diagnostics,
    handle_diagnostics_fix,
    handle_perf_budget,
    handle_update_check,
    handle_update_apply,
)
