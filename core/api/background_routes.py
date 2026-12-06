"""
core/api/background_routes.py
─────────────────────────────
Custom stage background upload, listing, and deletion handlers for Aiko Neural Hub.
"""
import logging
import os
import re
import secrets
import time
from pathlib import Path
from aiohttp import web

from core.api.auth import get_request_user
from core.paths import DATA_DIR

logger = logging.getLogger("BackgroundRoutes")

_BG_ALLOWED_EXTENSIONS = {
    ".png": "image",
    ".jpg": "image",
    ".jpeg": "image",
    ".webp": "image",
    ".avif": "image",
    ".gif": "gif",
    ".mp4": "video",
    ".webm": "video",
    ".mov": "video",
}
_MAX_BG_UPLOAD_BYTES = 100 * 1024 * 1024  # 100 MB


def _get_backgrounds_dir() -> Path:
    bg_dir = DATA_DIR / "backgrounds"
    bg_dir.mkdir(parents=True, exist_ok=True)
    return bg_dir


async def handle_background_upload(req):
    """POST /api/background/upload - Upload custom image, animated GIF, or video background."""
    user = get_request_user(req)
    if user.get("is_admin") is not True:
        return web.json_response({"error": "Desktop administrator access required"}, status=403)

    try:
        reader = await req.multipart()
        field = await reader.next()
        if not field or field.name != "file":
            return web.json_response({"error": "Multipart 'file' field required"}, status=400)

        raw_name = os.path.basename(field.filename or "background.png")
        ext = os.path.splitext(raw_name)[1].lower()
        if ext not in _BG_ALLOWED_EXTENSIONS:
            return web.json_response({
                "error": f"Unsupported file extension '{ext}'. Allowed: PNG, JPG, WEBP, GIF, MP4, WEBM, MOV."
            }, status=400)

        safe_stem = re.sub(r"[^a-zA-Z0-9_\-]", "_", os.path.splitext(raw_name)[0])[:40] or "bg"
        unique_name = f"{safe_stem}_{int(time.time())}_{secrets.token_hex(3)}{ext}"
        dest = _get_backgrounds_dir() / unique_name

        total_bytes = 0
        with open(dest, "wb") as f:
            while True:
                chunk = await field.read_chunk(65536)
                if not chunk:
                    break
                total_bytes += len(chunk)
                if total_bytes > _MAX_BG_UPLOAD_BYTES:
                    f.close()
                    try:
                        dest.unlink()
                    except OSError:
                        pass
                    return web.json_response({"error": "Background file exceeds 100 MB limit."}, status=413)
                f.write(chunk)

        media_kind = _BG_ALLOWED_EXTENSIONS[ext]
        return web.json_response({
            "status": "success",
            "filename": unique_name,
            "url": f"/backgrounds/{unique_name}",
            "kind": media_kind,
            "size": total_bytes,
        })
    except Exception as exc:
        logger.error(f"Background upload error: {exc}")
        return web.json_response({"error": f"Failed to upload background: {exc}"}, status=500)


async def handle_background_list(req):
    """GET /api/background/list - List all uploaded custom stage backgrounds."""
    try:
        bg_dir = _get_backgrounds_dir()
        items = []
        for entry in sorted(bg_dir.iterdir(), key=lambda p: p.stat().st_mtime, reverse=True):
            if not entry.is_file():
                continue
            ext = entry.suffix.lower()
            if ext not in _BG_ALLOWED_EXTENSIONS:
                continue
            stat = entry.stat()
            items.append({
                "filename": entry.name,
                "url": f"/backgrounds/{entry.name}",
                "kind": _BG_ALLOWED_EXTENSIONS[ext],
                "size": stat.st_size,
                "modified": int(stat.st_mtime),
            })
        return web.json_response({"status": "success", "backgrounds": items})
    except Exception as exc:
        logger.error(f"Background list error: {exc}")
        return web.json_response({"error": str(exc)}, status=500)


async def handle_background_delete(req):
    """DELETE /api/background/{filename} - Remove an uploaded background."""
    user = get_request_user(req)
    if user.get("is_admin") is not True:
        return web.json_response({"error": "Desktop administrator access required"}, status=403)

    filename = os.path.basename(req.match_info.get("filename", ""))
    if not filename or ".." in filename or "/" in filename or "\\" in filename:
        return web.json_response({"error": "Invalid filename"}, status=400)

    target = (_get_backgrounds_dir() / filename).resolve()
    if not target.is_relative_to(_get_backgrounds_dir().resolve()) or not target.is_file():
        return web.json_response({"error": "Background not found"}, status=404)

    try:
        target.unlink()
        return web.json_response({"status": "success", "deleted": filename})
    except OSError as exc:
        return web.json_response({"error": str(exc)}, status=500)
