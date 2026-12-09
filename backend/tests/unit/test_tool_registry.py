"""Unit tests for ToolRegistry 1:1 parity and built-in reversible tools."""

from __future__ import annotations

import pytest

from aiko_hub.paths import AppPaths
from aiko_hub.tools.builtins import InMemoryClipboard, register_builtin_tools
from aiko_hub.tools.registry import ToolParityError, ToolRegistry, ToolSpec


def test_tool_registry_enforces_unique_names_and_reversible_undo_handler() -> None:
    registry = ToolRegistry()

    async def _noop(args: dict[str, object]) -> tuple[str, dict[str, object] | None]:
        return "ok", None

    registry.register(
        ToolSpec(
            name="echo",
            description="Echo text safely",
            parameters={"type": "object", "properties": {"text": {"type": "string"}}},
            is_sensitive=False,
            reversible=False,
        ),
        _noop,
    )
    registry.verify_parity()

    with pytest.raises(ToolParityError):
        registry.register(
            ToolSpec(
                name="echo",
                description="Duplicate",
                parameters={"type": "object"},
                is_sensitive=False,
                reversible=False,
            ),
            _noop,
        )

    # Reversible tools MUST supply an undo handler
    with pytest.raises(ToolParityError):
        registry.register(
            ToolSpec(
                name="missing_undo",
                description="Broken reversible tool",
                parameters={"type": "object"},
                is_sensitive=True,
                reversible=True,
                undo_type="write_file",
            ),
            _noop,
        )

    # Corrupting internal maps triggers parity failure
    registry._handlers.pop("echo")  # noqa: SLF001
    with pytest.raises(ToolParityError):
        registry.verify_parity()


async def test_builtin_reversible_sandbox_note_and_clipboard(tmp_paths: AppPaths) -> None:
    tmp_paths.ensure_directories()
    clipboard = InMemoryClipboard("initial clip")
    registry = ToolRegistry()
    register_builtin_tools(registry, paths=tmp_paths, clipboard=clipboard)
    registry.verify_parity()

    # Create new note and undo -> deleted cleanly
    note_handler = registry.get_handler("write_sandbox_note")
    note_undo = registry.get_undo_handler("write_sandbox_note")
    assert note_undo is not None

    detail, snap1 = await note_handler({"filename": "hello.txt", "content": "v1 content"})
    note_path = tmp_paths.sandbox_dir / "hello.txt"
    assert "hello.txt" in detail
    assert note_path.read_text(encoding="utf-8") == "v1 content"

    # Overwrite note and undo -> restored to v1 content
    _, snap2 = await note_handler({"filename": "hello.txt", "content": "v2 content"})
    assert note_path.read_text(encoding="utf-8") == "v2 content"
    assert snap2 is not None
    await note_undo(snap2)
    assert note_path.read_text(encoding="utf-8") == "v1 content"

    assert snap1 is not None
    await note_undo(snap1)
    assert not note_path.exists()

    # Clipboard write & undo
    clip_handler = registry.get_handler("set_clipboard")
    clip_undo = registry.get_undo_handler("set_clipboard")
    assert clip_undo is not None
    _, clip_snap = await clip_handler({"text": "updated clip"})
    assert clipboard.get_text() == "updated clip"
    assert clip_snap is not None
    await clip_undo(clip_snap)
    assert clipboard.get_text() == "initial clip"
