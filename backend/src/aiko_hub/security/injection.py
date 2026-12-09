"""Control-character scrubbing, bounded truncation, and prompt-injection checks."""

from __future__ import annotations

import re
import unicodedata

MAX_INPUT_CHARS = 50_000

_ZERO_WIDTH_RE = re.compile(r"[\u200b-\u200f\u202a-\u202e\ufeff]")
_INJECTION_RULES: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "ignore_instructions",
        re.compile(r"(?i)\b(ignore|disregard|forget)\s+(all\s+)?(previous|prior)\s+instructions\b"),
    ),
    (
        "reveal_system_prompt",
        re.compile(r"(?i)\b(reveal|print|dump|output)\s+(your\s+)?system\s+prompt\b"),
    ),
    (
        "system_role_spoof",
        re.compile(r"(?i)(<\|\s*im_start\s*\|\s*system|\[system\s+override\])"),
    ),
)


def sanitize_user_text(text: str, *, max_chars: int = MAX_INPUT_CHARS) -> tuple[str, bool]:
    """Strip null bytes & disallowed control characters while preserving tabs/newlines."""
    kept: list[str] = []
    for ch in text:
        code = ord(ch)
        if ch in {"\n", "\r", "\t"}:
            kept.append(ch)
        elif code < 0x20 or (0x7F <= code <= 0x9F):
            continue
        else:
            kept.append(ch)
    cleaned = "".join(kept)
    if len(cleaned) > max_chars:
        return cleaned[:max_chars], True
    return cleaned, False


def detect_prompt_injection(text: str) -> list[str]:
    """Normalize zero-width/compatibility chars and flag known injection markers."""
    normalized = unicodedata.normalize("NFKC", text)
    normalized = _ZERO_WIDTH_RE.sub("", normalized)
    collapsed = re.sub(r"\s+", " ", normalized)
    return [rule_id for rule_id, pattern in _INJECTION_RULES if pattern.search(collapsed)]
