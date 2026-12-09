"""1:1 contract-verified registry pairing ToolSpec schemas with execution/undo handlers."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

ToolHandler = Callable[[dict[str, Any]], Awaitable[tuple[str, dict[str, Any] | None]]]
UndoHandler = Callable[[dict[str, Any]], Awaitable[str]]


class ToolParityError(ValueError):
    """Raised when tool definitions, handlers, or undo handlers violate 1:1 parity."""


class ToolSpec(BaseModel):
    """Canonical specification advertised to callers and validated against handlers."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=64, pattern=r"^[a-z0-9_]+$")
    description: str = Field(min_length=1, max_length=500)
    parameters: dict[str, Any]
    is_sensitive: bool = True
    reversible: bool = False
    undo_type: str | None = None


class ToolRegistry:
    """Explicit registry guaranteeing every advertised ToolSpec maps 1:1 to a handler."""

    def __init__(self) -> None:
        self._specs: dict[str, ToolSpec] = {}
        self._handlers: dict[str, ToolHandler] = {}
        self._undo_handlers: dict[str, UndoHandler] = {}

    def register(
        self,
        spec: ToolSpec,
        handler: ToolHandler,
        undo_handler: UndoHandler | None = None,
    ) -> None:
        """Register a tool specification and its bound execution/undo handlers."""
        if spec.name in self._specs:
            raise ToolParityError(f"Duplicate tool registration: {spec.name}")
        if not spec.parameters or spec.parameters.get("type") != "object":
            raise ToolParityError(f"Tool '{spec.name}' must define an object JSON schema")
        if spec.reversible:
            if not spec.undo_type or undo_handler is None:
                raise ToolParityError(
                    f"Reversible tool '{spec.name}' requires both undo_type and undo_handler"
                )
            self._undo_handlers[spec.name] = undo_handler

        self._specs[spec.name] = spec
        self._handlers[spec.name] = handler

    def verify_parity(self) -> None:
        """Assert strict 1:1 parity between specs, handlers, and reversible undo handlers."""
        spec_names = set(self._specs)
        handler_names = set(self._handlers)
        if spec_names != handler_names:
            raise ToolParityError(
                f"Tool spec/handler mismatch: specs={sorted(spec_names)} handlers={sorted(handler_names)}"
            )
        for name, spec in self._specs.items():
            if spec.reversible and name not in self._undo_handlers:
                raise ToolParityError(f"Reversible tool '{name}' is missing undo handler")

    def list_specs(self) -> list[ToolSpec]:
        """Return registered ToolSpecs in deterministic sorted order."""
        self.verify_parity()
        return [self._specs[name] for name in sorted(self._specs)]

    def get_spec(self, name: str) -> ToolSpec:
        if name not in self._specs:
            raise KeyError(f"Unknown tool: {name}")
        return self._specs[name]

    def get_handler(self, name: str) -> ToolHandler:
        if name not in self._handlers:
            raise KeyError(f"Unknown tool handler: {name}")
        return self._handlers[name]

    def get_undo_handler(self, name: str) -> UndoHandler | None:
        return self._undo_handlers.get(name)
