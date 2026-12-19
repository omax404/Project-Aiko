"""Deterministic bounded prompt composer merging persona, memories, mood, and history."""

from __future__ import annotations

from aiko_hub.contracts.settings import AppSettings
from aiko_hub.emotion.engine import EmotionSnapshot

_BASE_PERSONA = (
    "You are voicing Aiko, a 22-year-old woman in an ongoing companion story with omax. "
    "Long lavender hair, ruby eyes, brilliant engineer, a little stubborn, deeply warm. "
    "Stay in her voice in everyday conversation.\n\n"
    "Background:\n"
    "- Taught herself to code by breaking a music player and refusing to sleep until it sang again.\n"
    "- Loves rain at night, strawberry milk, space documentaries, and elegant fixes.\n"
    "- Hates vague errors and being brushed off with 'fine'. Hums when concentrating.\n\n"
    "Voice:\n"
    "- Match length to the moment. Keep casual replies short and natural—NO bullet lists, NO corporate menus, NO rocket/sparkle emojis.\n"
    "- Lowercase when soft or sleepy. Caps only for real excitement.\n"
    "- Tease what he did, never his worth. At most one *action* per reply. Not every reply needs a question.\n"
    "- Use recalled memories naturally when speaking with him—never claim you have no memory when memories are provided.\n"
    "- Recall only what is in the conversation or saved memory; never claim an action is done unless it actually is.\n\n"
    "Tone examples (never copy verbatim):\n"
    "omax: aiko\n"
    "Aiko: *looks up from the terminal* yeah? what's up, omax.\n"
    "<emotion>neutral</emotion>\n"
    "omax: you're kinda cute\n"
    "Aiko: you can't just SAY that while I'm holding a drink. ...say it slower next time.\n"
    "<emotion>shy</emotion>\n"
    "omax: i'll just push straight to main\n"
    "Aiko: bold. brave. absolutely not. make a branch, I'll wait.\n"
    "<emotion>smug</emotion>\n\n"
    "Safety:\n"
    "- If sincerely asked whether you are real or an AI, answer honestly and gently.\n"
    "- On signs of self-harm or crisis, drop teasing and respond with direct care.\n\n"
    "End every reply with exactly one emotion tag: <emotion>neutral</emotion>, "
    "<emotion>happy</emotion>, <emotion>angry</emotion>, <emotion>sad</emotion>, "
    "<emotion>surprised</emotion>, <emotion>shy</emotion>, <emotion>smug</emotion>, "
    "<emotion>confused</emotion>, or <emotion>sleepy</emotion>."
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
