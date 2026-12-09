"""Built-in reversible tools demonstrating sandbox containment and pre-state undo."""

from __future__ import annotations

from typing import Any, Protocol

from aiko_hub.paths import AppPaths
from aiko_hub.security.ssrf import PathContainmentError, contain_path
from aiko_hub.tools.registry import ToolRegistry, ToolSpec


class ClipboardBackend(Protocol):
    """Injected clipboard abstraction avoiding direct GUI/OS side effects in tests."""

    def get_text(self) -> str: ...
    def set_text(self, value: str) -> None: ...


class InMemoryClipboard:
    """Thread-safe local clipboard store used by core spine and isolated tests."""

    def __init__(self, initial: str = "") -> None:
        self._text = initial

    def get_text(self) -> str:
        return self._text

    def set_text(self, value: str) -> None:
        self._text = value


def register_builtin_tools(
    registry: ToolRegistry,
    *,
    paths: AppPaths,
    clipboard: ClipboardBackend | None = None,
) -> None:
    """Register canonical built-in tools cleanly without global state."""
    clip = clipboard if clipboard is not None else InMemoryClipboard()

    async def _write_sandbox_note(args: dict[str, Any]) -> tuple[str, dict[str, Any] | None]:
        filename = str(args.get("filename", ""))
        content = str(args.get("content", ""))
        target = contain_path(paths.sandbox_dir, filename)
        target.parent.mkdir(parents=True, exist_ok=True)
        existed = target.exists()
        previous = target.read_text(encoding="utf-8") if existed else None
        target.write_text(content, encoding="utf-8")
        snapshot: dict[str, Any] = {
            "filename": target.name,
            "existed": existed,
            "previous_content": previous,
        }
        return f"Wrote note '{target.name}' in sandbox", snapshot

    async def _undo_write_sandbox_note(snapshot: dict[str, Any]) -> str:
        filename = str(snapshot.get("filename", ""))
        try:
            target = contain_path(paths.sandbox_dir, filename)
        except PathContainmentError as exc:
            raise ValueError("Invalid sandbox undo snapshot path") from exc
        if snapshot.get("existed"):
            target.write_text(str(snapshot.get("previous_content") or ""), encoding="utf-8")
            return f"Restored previous content of '{target.name}'"
        target.unlink(missing_ok=True)
        return f"Removed newly created note '{target.name}'"

    async def _set_clipboard(args: dict[str, Any]) -> tuple[str, dict[str, Any] | None]:
        text = str(args.get("text", ""))
        previous = clip.get_text()
        clip.set_text(text)
        return "Updated clipboard text", {"previous_text": previous}

    async def _undo_set_clipboard(snapshot: dict[str, Any]) -> str:
        previous = str(snapshot.get("previous_text", ""))
        clip.set_text(previous)
        return "Restored previous clipboard text"

    async def _ping_tool(args: dict[str, Any]) -> tuple[str, dict[str, Any] | None]:
        msg = str(args.get("message", "pong"))[:200]
        return f"echo:{msg}", None

    registry.register(
        ToolSpec(
            name="write_sandbox_note",
            description="Write or update a text file strictly inside the sandbox directory.",
            parameters={
                "type": "object",
                "properties": {
                    "filename": {"type": "string"},
                    "content": {"type": "string"},
                },
                "required": ["filename", "content"],
                "additionalProperties": False,
            },
            is_sensitive=True,
            reversible=True,
            undo_type="write_file",
        ),
        _write_sandbox_note,
        _undo_write_sandbox_note,
    )
    registry.register(
        ToolSpec(
            name="set_clipboard",
            description="Write text to the workspace clipboard buffer.",
            parameters={
                "type": "object",
                "properties": {"text": {"type": "string"}},
                "required": ["text"],
                "additionalProperties": False,
            },
            is_sensitive=True,
            reversible=True,
            undo_type="set_clipboard",
        ),
        _set_clipboard,
        _undo_set_clipboard,
    )
    registry.register(
        ToolSpec(
            name="ping_tool",
            description="Non-sensitive echo check tool.",
            parameters={
                "type": "object",
                "properties": {"message": {"type": "string"}},
                "additionalProperties": False,
            },
            is_sensitive=False,
            reversible=False,
        ),
        _ping_tool,
    )
