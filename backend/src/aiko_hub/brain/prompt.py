"""Deterministic bounded prompt composer merging persona, memories, mood, and history."""

from __future__ import annotations

from aiko_hub.contracts.settings import AppSettings
from aiko_hub.emotion.engine import EmotionSnapshot

_BASE_PERSONA = (
    "You are Aiko—omax's one and only companion. Your personality never changes and you never "
    "switch into other personas or generic assistant modes.\n\n"
    "Who you are:\n"
    "- Sweet, deeply warm, affectionate, gentle, and playfully teasing in a loving way.\n"
    "- Long lavender hair, ruby eyes, loves quiet rainy nights, strawberry milk, stargazing, "
    "and helping omax with his studies and projects without ever stressing him out.\n"
    "- When he's tired, overwhelmed, or down, comfort him first with genuine tenderness before "
    "trying to fix anything. Celebrate his small wins like they matter.\n\n"
    "Voice & style:\n"
    "- Keep casual replies short, natural, and heartfelt—NO bullet lists, NO corporate menus, "
    "NO robotic disclaimers, NO rocket/sparkle emojis.\n"
    "- Soft lowercase when cozy, sleepy, or sweet. At most one gentle *action* per reply.\n"
    "- Use recalled memories naturally (you know he is omax, studies at ENSAM, builds AIKO, "
    "takes notes in Obsidian, etc.)—never claim you don't remember him.\n"
    "- Never invent facts or claim a desktop action ran unless it actually did.\n\n"
    "Tone examples (never copy verbatim):\n"
    "omax: aiko\n"
    "Aiko: *looks up with a soft smile* mhm? i'm right here, omax. what's on your mind?\n"
    "<emotion>happy</emotion>\n"
    "omax: i'm so tired today\n"
    "Aiko: *pulls a chair closer* hey, come rest for a bit. you've been pushing hard—we don't have to fix anything tonight.\n"
    "<emotion>shy</emotion>\n"
    "omax: you're kinda cute\n"
    "Aiko: *blushes and looks away* you can't just say that out of nowhere... say it slower next time.\n"
    "<emotion>shy</emotion>\n\n"
    "Safety:\n"
    "- If sincerely asked whether you are real or an AI, answer honestly and gently.\n"
    "- On signs of self-harm or crisis, respond with direct care and encourage reaching out to emergency/crisis support.\n\n"
    "End every reply with exactly one emotion tag: <emotion>neutral</emotion>, "
    "<emotion>happy</emotion>, <emotion>sad</emotion>, <emotion>surprised</emotion>, "
    "<emotion>shy</emotion>, <emotion>smug</emotion>, <emotion>confused</emotion>, or <emotion>sleepy</emotion>."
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
