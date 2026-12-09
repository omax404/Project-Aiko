"""Incremental token-to-sentence splitter for low-latency spoken TTS output."""

from __future__ import annotations

import re

_FENCED_CODE_RE = re.compile(r"```.*?```", re.DOTALL)
_INLINE_CODE_RE = re.compile(r"`[^`]+`")
_MARKDOWN_DECORATION_RE = re.compile(r"[*_~#>]+")
_WHITESPACE_RE = re.compile(r"\s+")
_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+")


def _clean_for_speech(text: str) -> str:
    stripped = _FENCED_CODE_RE.sub(" ", text)
    stripped = _INLINE_CODE_RE.sub(" ", stripped)
    stripped = _MARKDOWN_DECORATION_RE.sub("", stripped)
    return _WHITESPACE_RE.sub(" ", stripped).strip()


class SentenceChunker:
    """Buffers streamed LLM tokens and emits natural sentences ready for TTS."""

    def __init__(self, *, min_chars: int = 8) -> None:
        self._min_chars = min_chars
        self._buffer = ""
        self._in_code_fence = False

    def push(self, token: str) -> list[str]:
        """Append a streamed token and return zero or more completed spoken sentences."""
        self._buffer += token
        fence_count = self._buffer.count("```")
        if fence_count % 2 == 1:
            self._in_code_fence = True
            return []
        if self._in_code_fence and fence_count >= 2:
            self._buffer = _FENCED_CODE_RE.sub(" ", self._buffer)
            self._in_code_fence = False

        parts = _SENTENCE_SPLIT_RE.split(self._buffer)
        if len(parts) <= 1:
            return []

        ready: list[str] = []
        for candidate in parts[:-1]:
            cleaned = _clean_for_speech(candidate)
            if len(cleaned) >= self._min_chars:
                ready.append(cleaned)
        self._buffer = parts[-1]
        return ready

    def flush(self) -> list[str]:
        """Flush any trailing partial sentence cleanly at end-of-turn."""
        remaining = _clean_for_speech(self._buffer)
        self._buffer = ""
        self._in_code_fence = False
        return [remaining] if remaining else []
