"""
core/api/settings_routes.py
───────────────────────────
Settings query, update, and reload handlers for Aiko Neural Hub.
"""
import asyncio
import json
import logging
import os
from pathlib import Path
from aiohttp import web

from core.api.hub_state import hub
from core.api.schemas import SettingsUpdate
from core.api.security_helpers import (
    _is_masked_value,
    _encrypt_settings_tree,
    _redact_secrets,
)

logger = logging.getLogger("SettingsRoutes")
BASE = Path(__file__).parent.parent.parent


async def handle_update_settings(req):
    try:
        data = await req.json()
        validated = SettingsUpdate(**data)
    except json.JSONDecodeError as e:
        return web.json_response({"error": f"Invalid JSON: {e}"}, status=400)
    except (TypeError, ValueError) as e:
        return web.json_response({"error": f"Validation error: {e}"}, status=400)

    # SECURITY: /api/settings accepts arbitrary nested settings (extra="allow").
    # Validate the LLM endpoint before persisting it: otherwise a compromised
    # client could point `llm.url` at an attacker host and the next chat request
    # would send the user's API key and conversation there. Remote endpoints
    # must be HTTPS (loopback HTTP stays allowed for Ollama/LM Studio).
    _llm = (validated.model_dump(exclude_unset=True).get("llm") or {})
    _llm_url = _llm.get("url") if isinstance(_llm, dict) else None
    if isinstance(_llm_url, str) and _llm_url.strip():
        try:
            from core.utils import SecurityError, verify_connection_safety
            verify_connection_safety(_llm_url.strip())
        except SecurityError as sec_err:
            return web.json_response({"error": str(sec_err)}, status=400)

    try:
        user_settings_path = BASE / "user_settings.json"
        update_data = validated.model_dump(exclude_unset=True)

        def _persist_settings_sync():
            existing = {}
            if user_settings_path.exists():
                try:
                    existing = json.loads(user_settings_path.read_text(encoding="utf-8"))
                except json.JSONDecodeError as e:
                    logger.warning(f"Failed to parse existing settings: {e}")
                except OSError as e:
                    logger.warning(f"Failed to read existing settings: {e}")

            for k, v in update_data.items():
                if isinstance(v, dict) and isinstance(existing.get(k), dict):
                    merged = {**existing[k]}
                    for sub_k, sub_v in v.items():
                        if not (_is_masked_value(sub_v) and sub_k in existing[k]):
                            merged[sub_k] = sub_v
                    existing[k] = merged
                else:
                    if not (_is_masked_value(v) and k in existing):
                        existing[k] = v

            tmp_path = user_settings_path.with_suffix(".json.tmp")
            encrypted = _encrypt_settings_tree(existing)
            tmp_path.write_text(json.dumps(encrypted, indent=2, ensure_ascii=False), encoding="utf-8")
            os.replace(tmp_path, user_settings_path)
            hub.config.load()

        await asyncio.to_thread(_persist_settings_sync)
        logger.info("[Settings] Saved and reloaded user_settings.json")
        return web.json_response({"status": "success"})
    except AttributeError as e:
        logger.error(f"Settings update config error: {e}")
        return web.json_response({"error": "Config not initialized"}, status=503)
    except (OSError, PermissionError) as e:
        logger.error(f"Settings update I/O error: {e}")
        return web.json_response({"error": f"Failed to save settings: {e}"}, status=500)


async def handle_reload_settings(req):
    try:
        hub.config.load()
        hub.voice_engine.enabled = hub.config.get("TTS_ENABLED", True)
        logger.info("[Settings] Config hot-reloaded.")
        return web.json_response({"status": "reloaded"})
    except AttributeError as e:
        logger.error(f"Reload config error: {e}")
        return web.json_response({"error": "Config not initialized"}, status=503)
    except (OSError, json.JSONDecodeError) as e:
        logger.error(f"Reload I/O error: {e}")
        return web.json_response({"error": f"Failed to reload: {e}"}, status=500)


async def handle_get_settings(req):
    try:
        user_settings_path = BASE / "user_settings.json"
        if user_settings_path.exists():
            try:
                raw_text = await asyncio.to_thread(user_settings_path.read_text, "utf-8")
                data = json.loads(raw_text)
                for k, v in hub.config.get_all().items():
                    if k not in data:
                        data[k] = v
                return web.json_response(_redact_secrets(data))
            except json.JSONDecodeError as e:
                logger.warning(f"Failed to parse settings file: {e}")
            except OSError as e:
                logger.warning(f"Failed to read settings file: {e}")
        return web.json_response(_redact_secrets(hub.config.get_all()))
    except AttributeError as e:
        logger.error(f"Get settings config error: {e}")
        return web.json_response({"error": "Config not initialized"}, status=503)
    except (OSError, json.JSONDecodeError) as e:
        logger.error(f"Get settings I/O error: {e}")
        return web.json_response({"error": f"Failed to load settings: {e}"}, status=500)
