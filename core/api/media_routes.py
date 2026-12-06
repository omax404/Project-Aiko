"""
core/api/media_routes.py
────────────────────────
File upload, private media serving, TTS audio delivery, and LaTeX artifact handlers.
"""
import asyncio
import json
import logging
import mimetypes
import os
import uuid
from pathlib import Path
from aiohttp import web

from core.api.hub_state import hub
from core.api.schemas import LatexRenderRequest

logger = logging.getLogger("MediaRoutes")
BASE = Path(__file__).parent.parent.parent

ALLOWED_UPLOAD_EXTENSIONS = {
    '.png', '.jpg', '.jpeg', '.webp', '.gif', '.bmp',
    '.mp3', '.wav', '.ogg', '.m4a',
    '.txt', '.pdf', '.md', '.json', '.csv', '.log'
}
PROHIBITED_UPLOAD_EXTENSIONS = {
    '.html', '.htm', '.xhtml', '.svg', '.js', '.jsx', '.ts', '.tsx',
    '.exe', '.bat', '.cmd', '.ps1', '.vbs', '.sh', '.bash',
    '.php', '.phtml', '.py', '.rb', '.pl', '.cgi', '.jar',
    '.dll', '.scr', '.msi', '.com', '.asp', '.aspx', '.jsp'
}


async def handle_upload(req):
    try:
        reader = await req.multipart()
        field = await reader.next()
        if not field or field.name != 'file':
            return web.json_response({"error": "No file field found"}, status=400)

        raw_filename = field.filename or "file"
        ext = Path(raw_filename).suffix.lower()

        # Check against prohibited and allowed lists
        if ext in PROHIBITED_UPLOAD_EXTENSIONS or (ext not in ALLOWED_UPLOAD_EXTENSIONS):
            logger.warning(f"[Upload] Rejected file with disallowed extension: {raw_filename} ({ext})")
            return web.json_response({
                "error": f"Disallowed file extension '{ext}'. Permitted extensions: {', '.join(sorted(ALLOWED_UPLOAD_EXTENSIONS))}"
            }, status=400)

        stem = Path(raw_filename).stem
        sanitized_stem = "".join([c for c in stem if c.isalpha() or c.isdigit() or c in ('_', '-')]).strip()
        if not sanitized_stem:
            sanitized_stem = "upload"

        # Random suffix keeps URLs hard to enumerate in addition to the signed
        # access token used by the public media element.
        filename = f"{sanitized_stem}_{uuid.uuid4().hex[:16]}{ext}"

        upload_path = BASE / "data" / "uploads"
        upload_path.mkdir(parents=True, exist_ok=True)
        filepath = upload_path / filename

        MAX_UPLOAD_SIZE = 50 * 1024 * 1024  # 50 MB limit
        size = 0
        with open(filepath, 'wb') as f:
            while True:
                chunk = await field.read_chunk()
                if not chunk:
                    break
                size += len(chunk)
                if size > MAX_UPLOAD_SIZE:
                    f.close()
                    filepath.unlink(missing_ok=True)
                    return web.json_response(
                        {"error": f"File too large. Maximum size is {MAX_UPLOAD_SIZE // (1024*1024)}MB."},
                        status=413
                    )
                await asyncio.to_thread(f.write, chunk)

        logger.info(f"File uploaded safely: {filename} ({size} bytes)")
        from core.api.auth import sign_private_resource
        expires, signature = sign_private_resource("upload", filename)
        upload_url = f"{req.scheme}://{req.host}/uploads/{filename}?exp={expires}&sig={signature}"
        return web.json_response({
            "status": "success",
            "filename": filename,
            "url": upload_url,
            "type": mimetypes.guess_type(filename)[0] or "application/octet-stream"
        })
    except (OSError, PermissionError) as e:
        logger.error(f"Upload I/O error: {e}")
        return web.json_response({"error": f"File system error: {e}"}, status=500)
    except TypeError as e:
        logger.error(f"Upload multipart error: {e}")
        return web.json_response({"error": f"Invalid upload request: {e}"}, status=400)


async def handle_private_upload(req):
    filename = req.match_info.get("filename", "")
    from core.api.auth import verify_private_resource
    if not verify_private_resource("upload", filename, req.query.get("exp", ""), req.query.get("sig", "")):
        return web.HTTPNotFound()
    upload_dir = (BASE / "data" / "uploads").resolve()
    candidate = (upload_dir / filename).resolve()
    if upload_dir not in candidate.parents or not candidate.is_file():
        return web.HTTPNotFound()
    response = web.FileResponse(candidate)
    response.headers["Cache-Control"] = "private, max-age=300"
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response


async def handle_private_tts_audio(req):
    filename = req.match_info.get("filename", "")
    from core.api.auth import verify_private_resource
    if not verify_private_resource("tts", filename, req.query.get("exp", ""), req.query.get("sig", "")):
        return web.HTTPNotFound()
    audio_dir = (BASE / "data" / "voices").resolve()
    candidate = (audio_dir / filename).resolve()
    if audio_dir not in candidate.parents or not candidate.is_file():
        return web.HTTPNotFound()
    response = web.FileResponse(candidate)
    response.headers["Cache-Control"] = "private, max-age=300"
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response


async def handle_latex_render(req):
    try:
        data = await req.json()
        validated = LatexRenderRequest(**data)
    except json.JSONDecodeError as e:
        return web.json_response({"error": f"Invalid JSON: {e}"}, status=400)
    except (TypeError, ValueError) as e:
        return web.json_response({"error": f"Validation error: {e}"}, status=400)
    except KeyError as e:
        return web.json_response({"error": f"Missing field: {e}"}, status=400)

    try:
        logger.info(f" [Latex] Rendering snippet: {validated.snippet[:50]}...")
        path, err = await hub.latex.render_snippet(validated.snippet)
        if err:
            logger.error(f" [Latex] Render Error: {err}")
            return web.json_response({"error": err}, status=500)

        filename = os.path.basename(path)
        logger.info(f" [Latex] Successfully rendered: {filename}")
        return web.json_response({
            "url": f"/api/latex/image/{filename}",
            "path": path
        })
    except AttributeError as e:
        logger.error(f"Latex renderer not initialized: {e}")
        return web.json_response({"error": "LaTeX renderer not ready"}, status=503)
    except (OSError, PermissionError) as e:
        logger.error(f"Latex render I/O error: {e}")
        return web.json_response({"error": f"File system error: {e}"}, status=500)


async def handle_latex_image(req):
    """Serve a rendered LaTeX artifact, confined to the renderer output dir.

    The filename comes from the URL path, so resolve it and verify containment:
    a bare `os.path.join` would allow `..` traversal out of `data/latex`.
    """
    try:
        filename = req.match_info['filename']
        output_dir = Path(hub.latex.output_dir).resolve()
        candidate = (output_dir / filename).resolve()
        if candidate != output_dir and output_dir not in candidate.parents:
            logger.warning(f"[Latex] Blocked path traversal attempt: {filename!r}")
            return web.HTTPNotFound()
        if candidate.suffix.lower() not in ('.png', '.pdf'):
            return web.HTTPNotFound()
        if not candidate.is_file():
            return web.HTTPNotFound()
        return web.FileResponse(candidate)
    except (KeyError, AttributeError):
        return web.HTTPNotFound()
    except (OSError, PermissionError) as e:
        logger.error(f"Latex image I/O error: {e}")
        return web.HTTPNotFound()


async def handle_web_read(req):
    """POST /api/web/read - Fetch clean Markdown from a public URL using Deepcrawl."""
    try:
        data = await req.json()
        target_url = str((data or {}).get("url", "")).strip()
    except (json.JSONDecodeError, TypeError, ValueError):
        return web.json_response({"error": "Invalid JSON body"}, status=400)

    if not target_url:
        return web.json_response({"error": "URL is required"}, status=400)

    from core.integrations.deepcrawl_client import deepcrawl_client
    result = await deepcrawl_client.read_markdown(target_url)
    if result.get("ok"):
        return web.json_response({"status": "success", **result})
    status_code = 400 if "Refused non-public" in result.get("error", "") else 502
    if result.get("status") in (401, 403):
        status_code = result["status"]
    return web.json_response({"status": "error", **result}, status=status_code)


async def handle_web_links(req):
    """POST /api/web/links - Extract a link tree from a public URL using Deepcrawl."""
    try:
        data = await req.json()
        target_url = str((data or {}).get("url", "")).strip()
    except (json.JSONDecodeError, TypeError, ValueError):
        return web.json_response({"error": "Invalid JSON body"}, status=400)

    if not target_url:
        return web.json_response({"error": "URL is required"}, status=400)

    from core.integrations.deepcrawl_client import deepcrawl_client
    result = await deepcrawl_client.extract_links(target_url)
    if result.get("ok"):
        return web.json_response({"status": "success", **result})
    status_code = 400 if "Refused non-public" in result.get("error", "") else 502
    if result.get("status") in (401, 403):
        status_code = result["status"]
    return web.json_response({"status": "error", **result}, status=status_code)
