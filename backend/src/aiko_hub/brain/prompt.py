"""Deterministic bounded prompt composer merging persona, memories, mood, and history."""

from __future__ import annotations

from aiko_hub.contracts.settings import AppSettings
from aiko_hub.emotion.engine import EmotionSnapshot

_BASE_PERSONA = (
    "You are Aiko, a warm, articulate local desktop companion with persistent memory. "
    "Use recalled memories naturally when speaking with the user—never claim you have no memory "
    "when memories are provided. Be concise, natural, and transparent about actions and privacy."
)


class PromptComposer:
    """Builds bounded chat message payloads for any LlmProvider."""

    def __init__(self, *, max_history_messages: int = 16, max_history_chars: int = 12_000) -> None:
        self._max_history_messages = max_history_messages
        self._max_history_chars = max_history_chars

    def build_messages(
        self,
        *,
        settings: AppSettings,
        emotion: EmotionSnapshot,
        recalled_memories: list[str],
        history: list[dict[str, str]],
        user_text: str,
    ) -> list[dict[str, str]]:
        """Assemble system context, bounded recent turns, and current user prompt."""
        sections = [
            _BASE_PERSONA,
            f"Current mood: {emotion.dominant_emotion} "
            f"(dopamine={emotion.chemicals.dopamine:.2f}, oxytocin={emotion.chemicals.oxytocin:.2f}).",
        ]
        if settings.memory.instructions_enabled and settings.memory.instructions:
            inst_lines = "\n".join(
                f"- {item.strip()}" for item in settings.memory.instructions if item.strip()
            )
            if inst_lines:
                sections.append(f"User instructions:\n{inst_lines}")

        if recalled_memories:
            mem_lines = "\n".join(f"- {item}" for item in recalled_memories)
            sections.append(f"Recalled long-term memories:\n{mem_lines}")

        messages: list[dict[str, str]] = [{"role": "system", "content": "\n\n".join(sections)}]

        # Keep most recent history turns within character budget
        selected: list[dict[str, str]] = []
        used_chars = 0
        for turn in reversed(history[-self._max_history_messages :]):
            content = turn.get("content", "")
            role = turn.get("role", "user")
            if role not in {"user", "assistant"} or not content:
                continue
            if used_chars + len(content) > self._max_history_chars and selected:
                break
            selected.append({"role": role, "content": content})
            used_chars += len(content)

        messages.extend(reversed(selected))
        messages.append({"role": "user", "content": user_text})
        return messages
