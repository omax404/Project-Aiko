"""Voice transcription route backed by Groq Whisper (whisper-large-v3-turbo)."""

from __future__ import annotations

import json
import logging
import os

from aiohttp import ClientTimeout, FormData, web

from aiko_hub.api.keys import CONTAINER_KEY

logger = logging.getLogger(__name__)

_GROQ_TRANSCRIBE_URL = "https://api.groq.com/openai/v1/audio/transcriptions"
_GROQ_WHISPER_MODEL = "whisper-large-v3-turbo"
_MAX_AUDIO_BYTES = 10 * 1024 * 1024  # 10 MB


def _resolve_groq_api_key(container: object) -> str:
    env_key = os.environ.get("GROQ_API_KEY", "").strip()
    if env_key:
        return env_key
    settings_store = getattr(container, "settings", None)
    if settings_store is not None:
        runtime = settings_store.get_runtime_settings()
        if "api.groq.com" in runtime.llm.url.lower() and runtime.llm.api_key:
            return str(runtime.llm.api_key).strip()
    return ""


async def handle_transcribe(request: web.Request) -> web.Response:
    """POST /api/voice/transcribe: Transcribe an uploaded audio clip using Groq Whisper."""
    container = request.app[CONTAINER_KEY]
    api_key = _resolve_groq_api_key(container)
    if not api_key:
        return web.Response(
            status=400,
            text=json.dumps(
                {
                    "code": "missing_groq_key",
                    "message": "GROQ_API_KEY is not configured. Add it in Settings or as an environment variable.",
                }
            ),
            content_type="application/json",
        )

    if not request.content_type.startswith("multipart/"):
        return web.Response(
            status=400,
            text=json.dumps({"code": "invalid_request", "message": "Expected multipart/form-data."}),
            content_type="application/json",
        )

    reader = await request.multipart()
    audio_bytes = b""
    filename = "audio.webm"
    content_type = "audio/webm"
    language = ""

    async for part in reader:
        if part.name == "file":
            filename = part.filename or "audio.webm"
            content_type = part.headers.get("Content-Type", "audio/webm")
            chunks: list[bytes] = []
            total = 0
            while True:
                chunk = await part.read_chunk(64 * 1024)
                if not chunk:
                    break
                total += len(chunk)
                if total > _MAX_AUDIO_BYTES:
                    return web.Response(
                        status=413,
                        text=json.dumps(
                            {"code": "payload_too_large", "message": "Audio clip exceeds 10 MB limit."}
                        ),
                        content_type="application/json",
                    )
                chunks.append(chunk)
            audio_bytes = b"".join(chunks)
        elif part.name == "language":
            language = (await part.text()).strip()

    if not audio_bytes:
        return web.Response(
            status=400,
            text=json.dumps({"code": "empty_audio", "message": "No audio data received."}),
            content_type="application/json",
        )

    import aiohttp

    form = FormData()
    form.add_field("file", audio_bytes, filename=filename, content_type=content_type)
    form.add_field("model", _GROQ_WHISPER_MODEL)
    form.add_field("response_format", "json")
    if language:
        form.add_field("language", language)

    headers = {"Authorization": f"Bearer {api_key}"}
    timeout = ClientTimeout(total=30.0)
    try:
        async with (
            aiohttp.ClientSession(timeout=timeout) as session,
            session.post(_GROQ_TRANSCRIBE_URL, data=form, headers=headers) as resp,
        ):
            raw = await resp.text()
            if resp.status >= 400:
                logger.warning("Groq Whisper HTTP %s: %s", resp.status, raw[:300])
                return web.Response(
                    status=502,
                    text=json.dumps(
                        {
                            "code": "transcription_failed",
                            "message": f"Groq Whisper returned HTTP {resp.status}.",
                        }
                    ),
                    content_type="application/json",
                )
            data = json.loads(raw)
            text = str(data.get("text", "")).strip()
            return web.Response(
                text=json.dumps({"text": text, "model": _GROQ_WHISPER_MODEL}),
                content_type="application/json",
            )
    except Exception as exc:
        logger.warning("Groq Whisper request failed: %s", type(exc).__name__)
        return web.Response(
            status=502,
            text=json.dumps(
                {"code": "transcription_failed", "message": "Failed to reach Groq Whisper API."}
            ),
            content_type="application/json",
        )


def register_voice_routes(app: web.Application) -> None:
    """Attach voice transcription endpoints to the aiohttp router."""
    app.router.add_post("/api/voice/transcribe", handle_transcribe)
