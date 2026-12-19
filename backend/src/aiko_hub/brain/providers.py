"""Streaming LLM provider protocol with Ollama/OpenAI HTTP and offline fallback."""

from __future__ import annotations

import json
import logging
import os
from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Any, Protocol

from aiko_hub.contracts.settings import AppSettings

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class LlmChunk:
    """Single streamed token or tool invocation request yielded by an LlmProvider."""

    text: str = ""
    tool_name: str | None = None
    tool_args: dict[str, Any] | None = None


class LlmProvider(Protocol):
    """Streaming chat completion provider interface."""

    def stream_chat(
        self,
        messages: list[dict[str, str]],
        *,
        settings: AppSettings,
    ) -> AsyncIterator[LlmChunk]: ...


class EchoFallbackProvider:
    """Deterministic offline companion provider used when no live LLM endpoint is active."""

    async def stream_chat(
        self,
        messages: list[dict[str, str]],
        *,
        settings: AppSettings,
    ) -> AsyncIterator[LlmChunk]:
        _ = settings
        user_msg = next((m["content"] for m in reversed(messages) if m["role"] == "user"), "")
        reply = (
            f"I heard you say: {user_msg.strip()}. Everything in the v3 spine is online and ready."
            if user_msg.strip()
            else "I am online and ready whenever you are."
        )
        words = reply.split(" ")
        for idx, word in enumerate(words):
            suffix = " " if idx < len(words) - 1 else ""
            yield LlmChunk(text=word + suffix)


class HttpLlmProvider:
    """Async Ollama/OpenAI-compatible streaming provider with graceful offline fallback."""

    def __init__(self, *, fallback: LlmProvider | None = None) -> None:
        self._fallback: LlmProvider = fallback or EchoFallbackProvider()

    async def stream_chat(
        self,
        messages: list[dict[str, str]],
        *,
        settings: AppSettings,
    ) -> AsyncIterator[LlmChunk]:
        url = settings.llm.url.strip()
        if not url:
            async for chunk in self._fallback.stream_chat(messages, settings=settings):
                yield chunk
            return

        try:
            import aiohttp
        except Exception:
            logger.warning("aiohttp unavailable; falling back to local offline provider")
            async for chunk in self._fallback.stream_chat(messages, settings=settings):
                yield chunk
            return

        headers: dict[str, str] = {"Content-Type": "application/json"}
        api_key = settings.llm.api_key or (
            os.environ.get("GROQ_API_KEY", "") if "api.groq.com" in url.lower() else ""
        )
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"

        payload: dict[str, Any] = {
            "model": settings.llm.model,
            "messages": messages,
            "stream": True,
        }
        timeout = aiohttp.ClientTimeout(total=float(settings.llm.timeout_seconds))
        try:
            async with (
                aiohttp.ClientSession(timeout=timeout) as session,
                session.post(url, json=payload, headers=headers) as resp,
            ):
                if resp.status >= 400:
                    err_body = (await resp.text())[:300]
                    logger.warning(
                        "LLM upstream HTTP %s for model=%s url=%s: %s",
                        resp.status,
                        settings.llm.model,
                        url,
                        err_body,
                    )
                    raise RuntimeError(f"LLM upstream returned HTTP {resp.status}")
                async for raw_line in resp.content:
                    line = raw_line.decode("utf-8", errors="ignore").strip()
                    if not line:
                        continue
                    if line.startswith("data:"):
                        line = line[5:].strip()
                    if line == "[DONE]":
                        break
                    token = _extract_stream_token(line)
                    if token:
                        yield LlmChunk(text=token)
        except Exception as exc:
            logger.warning("LLM upstream error (%s); falling back cleanly", type(exc).__name__)
            async for chunk in self._fallback.stream_chat(messages, settings=settings):
                yield chunk


def _extract_stream_token(raw_json: str) -> str:
    try:
        obj = json.loads(raw_json)
    except json.JSONDecodeError:
        return ""
    if not isinstance(obj, dict):
        return ""
    # Ollama NDJSON format: {"message": {"content": "..."}}
    msg = obj.get("message")
    if isinstance(msg, dict) and isinstance(msg.get("content"), str):
        return msg["content"]
    # OpenAI SSE format: {"choices": [{"delta": {"content": "..."}}]}
    choices = obj.get("choices")
    if isinstance(choices, list) and choices:
        delta = choices[0].get("delta") if isinstance(choices[0], dict) else None
        if isinstance(delta, dict) and isinstance(delta.get("content"), str):
            return delta["content"]
    return ""
