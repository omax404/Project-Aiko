"""Authenticated media upload containment and HMAC-signed download routes."""

from __future__ import annotations

import mimetypes
import re
import uuid
from pathlib import Path

from aiohttp import web

from aiko_hub.api.keys import CONTAINER_KEY
from aiko_hub.api.middleware import get_request_claim, json_error
from aiko_hub.contracts.api import UploadResponse
from aiko_hub.security.ssrf import MAX_DOWNLOAD_BYTES, PathContainmentError, contain_path

_SAFE_UPLOAD_CHARS = re.compile(r"[^A-Za-z0-9._-]")
_ALLOWED_UPLOAD_MIMES = frozenset(
    {
        "image/png",
        "image/jpeg",
        "image/webp",
        "image/gif",
        "text/plain",
        "text/markdown",
        "application/pdf",
        "application/json",
    }
)


def _sanitize_upload_filename(raw_name: str | None) -> str:
    base = Path(raw_name or "upload.bin").name
    cleaned = _SAFE_UPLOAD_CHARS.sub("_", base).lstrip(".")
    if not cleaned:
        cleaned = "upload.bin"
    suffix = cleaned[-80:]
    return f"{uuid.uuid4().hex[:8]}_{suffix}"


async def handle_upload(request: web.Request) -> web.Response:
    """POST /api/uploads: Store validated file strictly in uploads_dir and sign URL."""
    get_request_claim(request)
    container = request.app[CONTAINER_KEY]

    reader = await request.multipart()
    field = await reader.next()
    if field is None or getattr(field, "name", None) != "file":
        return json_error("validation_error", "Expected multipart 'file' field.", status=400)

    filename = _sanitize_upload_filename(getattr(field, "filename", None))
    raw_content_type = getattr(field, "headers", {}).get("Content-Type")
    guessed_type, _ = mimetypes.guess_type(filename)
    content_type = (
        (raw_content_type or guessed_type or "application/octet-stream").split(";")[0].strip()
    )
    if content_type not in _ALLOWED_UPLOAD_MIMES:
        return json_error("unsupported_media_type", "Unsupported upload content type.", status=415)

    try:
        dest = contain_path(container.paths.uploads_dir, filename)
    except PathContainmentError:
        return json_error("validation_error", "Invalid upload filename.", status=400)

    chunks: list[bytes] = []
    total = 0
    while True:
        chunk = await field.read_chunk(65536)  # type: ignore[union-attr]
        if not chunk:
            break
        total += len(chunk)
        if total > MAX_DOWNLOAD_BYTES:
            return json_error("payload_too_large", "Upload exceeds 20 MB limit.", status=413)
        chunks.append(chunk)

    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(b"".join(chunks))

    signed_url = container.auth.sign_media_path(dest.name)
    payload = UploadResponse(
        filename=dest.name,
        signed_url=signed_url,
        size_bytes=total,
        content_type=content_type,
    )
    return web.Response(text=payload.model_dump_json(), status=201, content_type="application/json")


async def handle_get_upload(request: web.Request) -> web.StreamResponse:
    """GET /uploads/{filename}: Verify signed HMAC exp+sig and serve contained file."""
    filename = request.match_info.get("filename", "")
    exp_raw = request.query.get("exp")
    sig_raw = request.query.get("sig")
    container = request.app[CONTAINER_KEY]

    if not container.auth.verify_media_signature(filename, exp_raw, sig_raw):
        return json_error("forbidden", "Invalid or expired media signature.", status=403)

    try:
        target = contain_path(container.paths.uploads_dir, filename)
    except PathContainmentError:
        return json_error("validation_error", "Invalid media path.", status=400)

    if not target.is_file():
        return json_error("not_found", "Uploaded media file not found.", status=404)

    return web.FileResponse(target)


def register_media_routes(app: web.Application) -> None:
    """Attach authenticated upload and signed media retrieval routes."""
    app.router.add_post("/api/uploads", handle_upload)
    app.router.add_get("/uploads/{filename}", handle_get_upload)
