"""Tool registry, built-in reversible tools, and HITL safety gate."""

from aiko_hub.tools.builtins import ClipboardBackend, InMemoryClipboard, register_builtin_tools
from aiko_hub.tools.hitl import (
    HitlContext,
    HitlExecutionError,
    HitlGate,
    HitlOutcome,
    bind_hitl_context,
    canonical_args_hash,
    redact_args_summary,
    reset_hitl_context,
)
from aiko_hub.tools.registry import (
    ToolHandler,
    ToolParityError,
    ToolRegistry,
    ToolSpec,
    UndoHandler,
)

__all__ = [
    "ClipboardBackend",
    "HitlContext",
    "HitlExecutionError",
    "HitlGate",
    "HitlOutcome",
    "InMemoryClipboard",
    "ToolHandler",
    "ToolParityError",
    "ToolRegistry",
    "ToolSpec",
    "UndoHandler",
    "bind_hitl_context",
    "canonical_args_hash",
    "redact_args_summary",
    "register_builtin_tools",
    "reset_hitl_context",
]
