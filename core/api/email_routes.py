"""
core/api/email_routes.py
────────────────────────
Email engine HTTP API handlers for Aiko Neural Hub.
"""
import logging
from aiohttp import web

from core.config_manager import config

logger = logging.getLogger("EmailRoutes")


async def handle_email_send(req):
    """Direct email sends are disabled; use the chat approval flow instead."""
    return web.json_response({
        "error": "Direct email sending is disabled. Ask Aiko in the desktop chat so the message can be reviewed and approved."
    }, status=403)


async def handle_email_inbox(req):
    """GET /api/email/inbox - Fetch recent emails via IMAP."""
    try:
        unread_only = req.rel_url.query.get("unread_only", "true").lower() == "true"
        limit = int(req.rel_url.query.get("limit", 10))

        from core.integrations.email_engine import email_engine
        email_engine.reload_config()
        success, result = await email_engine.fetch_inbox(unread_only=unread_only, limit=limit)

        if success:
            return web.json_response({"status": "success", "emails": result})
        return web.json_response({"error": result}, status=500)
    except Exception as e:
        logger.error(f"Email inbox endpoint failed: {e}")
        return web.json_response({"error": str(e)}, status=500)


async def handle_email_settings(req):
    """POST /api/email/settings - Update email credentials."""
    try:
        data = await req.json()
        current_cfg = config.get("email") or {}
        current_cfg.update(data)
        config.set("email", current_cfg)
        config.save()

        from core.integrations.email_engine import email_engine
        email_engine.reload_config()

        return web.json_response({
            "status": "success",
            "message": "Email settings updated successfully.",
            "configured": email_engine.is_configured,
            "address": email_engine.address
        })
    except Exception as e:
        logger.error(f"Email settings endpoint failed: {e}")
        return web.json_response({"error": str(e)}, status=500)
