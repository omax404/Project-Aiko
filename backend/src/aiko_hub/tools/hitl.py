"""Connection-bound Human-in-the-Loop confirmation gate with zero admin bypass."""

from __future__ import annotations

import asyncio
import contextvars
import hashlib
import hmac
import json
import logging
import uuid
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass
from typing import Any

from aiko_hub.contracts.api import ActionAuditRecord
from aiko_hub.contracts.envelope import ToolRequestPayload, ToolResponsePayload
from aiko_hub.persistence.repositories import AuditRepository, AuditStatus
from aiko_hub.security.secrets import mask_secret
from aiko_hub.tools.registry import ToolRegistry

logger = logging.getLogger(__name__)

DEFAULT_HITL_TIMEOUT_SECONDS = 30.0
_SENSITIVE_ARG_KEYS = frozenset(
    {"api_key", "apikey", "token", "secret", "password", "passwd", "authorization", "cookie"}
)


class HitlExecutionError(RuntimeError):
    """Raised when an undo or tool action request is invalid or fails."""


@dataclass(frozen=True, slots=True)
class HitlContext:
    """Async context binding tool calls strictly to one live WebSocket connection."""

    connection_id: str
    session_id: str
    actor_sub: str
    is_admin: bool
    send_request: Callable[[ToolRequestPayload], Awaitable[None]]


@dataclass(frozen=True, slots=True)
class HitlOutcome:
    """Outcome summary returned after executing or blocking a tool invocation."""

    action_id: str
    status: AuditStatus
    detail: str
    reversible: bool = False


@dataclass(slots=True)
class _PendingApproval:
    request_id: str
    connection_id: str
    args_hash: str
    future: asyncio.Future[bool]


_HITL_CTX: contextvars.ContextVar[HitlContext | None] = contextvars.ContextVar(
    "aiko_hitl_context", default=None
)


def bind_hitl_context(ctx: HitlContext) -> contextvars.Token[HitlContext | None]:
    """Bind current connection HITL metadata to the active coroutine context."""
    return _HITL_CTX.set(ctx)


def reset_hitl_context(token: contextvars.Token[HitlContext | None]) -> None:
    """Restore prior HITL coroutine context cleanly."""
    _HITL_CTX.reset(token)


def canonical_args_hash(tool_name: str, args: Mapping[str, Any]) -> str:
    """Compute SHA-256 hex digest over sorted JSON tool invocation arguments."""
    canonical = json.dumps(
        {"tool": tool_name, "args": dict(args)},
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        default=str,
    )
    return hashlib.sha256(canonical.encode()).hexdigest()


def redact_args_summary(args: Mapping[str, Any]) -> dict[str, Any]:
    """Scrub secret-named argument fields before storing audit records."""
    redacted: dict[str, Any] = {}
    for key, val in args.items():
        lowered = key.lower()
        if lowered in _SENSITIVE_ARG_KEYS or any(
            marker in lowered for marker in ("secret", "token", "password", "api_key")
        ):
            redacted[key] = "[REDACTED]"
        elif isinstance(val, Mapping):
            redacted[key] = redact_args_summary(val)
        elif isinstance(val, str) and (val.startswith("sk-") or len(val) > 500):
            redacted[key] = mask_secret(val) if val.startswith("sk-") else f"{val[:120]}..."
        else:
            redacted[key] = val
    return redacted


class HitlGate:
    """Server-side approval gate enforcing connection, admin, hash, and timeout invariants."""

    def __init__(
        self,
        *,
        registry: ToolRegistry,
        audit_repo: AuditRepository,
        timeout_seconds: float = DEFAULT_HITL_TIMEOUT_SECONDS,
    ) -> None:
        self._registry = registry
        self._audit = audit_repo
        self._timeout_seconds = timeout_seconds
        self._pending: dict[str, _PendingApproval] = {}

    async def execute(self, tool_name: str, args: dict[str, Any]) -> HitlOutcome:
        """Validate tool parity, enforce HITL gate if sensitive, execute, and persist audit."""
        self._registry.verify_parity()
        ctx = _HITL_CTX.get()
        session_id = ctx.session_id if ctx is not None else "system"
        actor_sub = ctx.actor_sub if ctx is not None else "anonymous"
        action_id = uuid.uuid4().hex
        digest = canonical_args_hash(tool_name, args)
        summary = redact_args_summary(args)

        try:
            spec = self._registry.get_spec(tool_name)
            handler = self._registry.get_handler(tool_name)
        except KeyError:
            await self._audit.create_entry(
                action_id=action_id,
                session_id=session_id,
                actor_sub=actor_sub,
                tool_name=tool_name,
                args_summary=summary,
                args_hash=digest,
                status="blocked",
                detail="Requested tool is not registered.",
            )
            return HitlOutcome(
                action_id=action_id, status="blocked", detail="Unknown tool blocked."
            )

        if spec.is_sensitive:
            if ctx is None or not ctx.is_admin:
                await self._audit.create_entry(
                    action_id=action_id,
                    session_id=session_id,
                    actor_sub=actor_sub,
                    tool_name=tool_name,
                    args_summary=summary,
                    args_hash=digest,
                    status="blocked",
                    detail="Sensitive tool requires a live administrator session.",
                )
                return HitlOutcome(
                    action_id=action_id,
                    status="blocked",
                    detail="Sensitive action requires live administrator approval.",
                )

            await self._audit.create_entry(
                action_id=action_id,
                session_id=session_id,
                actor_sub=actor_sub,
                tool_name=tool_name,
                args_summary=summary,
                args_hash=digest,
                status="pending",
                detail="Awaiting originating connection confirmation.",
                reversible=spec.reversible,
                undo_type=spec.undo_type,
            )

            approved = await self._await_connection_approval(
                ctx=ctx,
                request_id=action_id,
                tool_name=tool_name,
                args=summary,
                args_hash=digest,
            )
            if not approved:
                await self._audit.update_outcome(
                    action_id,
                    status="denied",
                    detail="Tool execution denied, timed out, or originating client disconnected.",
                )
                return HitlOutcome(
                    action_id=action_id,
                    status="denied",
                    detail="Tool execution denied or timed out.",
                )
        else:
            await self._audit.create_entry(
                action_id=action_id,
                session_id=session_id,
                actor_sub=actor_sub,
                tool_name=tool_name,
                args_summary=summary,
                args_hash=digest,
                status="pending",
                detail="Executing non-sensitive tool.",
            )

        try:
            detail, undo_snapshot = await handler(args)
        except Exception:
            logger.exception("Tool handler '%s' raised unexpected error", tool_name)
            await self._audit.update_outcome(
                action_id,
                status="error",
                detail="Tool execution failed due to an internal validation or runtime error.",
                reversible=False,
            )
            return HitlOutcome(
                action_id=action_id,
                status="error",
                detail="Tool execution failed safely.",
            )

        await self._audit.update_outcome(
            action_id,
            status="executed",
            detail=detail,
            reversible=spec.reversible and undo_snapshot is not None,
            undo_type=spec.undo_type,
            undo_snapshot=undo_snapshot,
        )
        return HitlOutcome(
            action_id=action_id,
            status="executed",
            detail=detail,
            reversible=spec.reversible and undo_snapshot is not None,
        )

    def resolve_response(
        self,
        *,
        connection_id: str,
        is_admin: bool,
        payload: ToolResponsePayload,
    ) -> bool:
        """Resolve pending approval strictly if caller matches connection, admin, and digest."""
        pending = self._pending.get(payload.request_id)
        if pending is None or pending.future.done():
            return False
        if not is_admin:
            logger.warning("Rejected non-admin HITL response for request_id=%s", payload.request_id)
            return False
        if pending.connection_id != connection_id:
            logger.warning(
                "Rejected cross-connection HITL hijack for request_id=%s (got=%s expected=%s)",
                payload.request_id,
                connection_id,
                pending.connection_id,
            )
            return False
        if payload.args_hash is not None and not hmac.compare_digest(
            payload.args_hash, pending.args_hash
        ):
            logger.warning("Rejected args_hash mismatch for request_id=%s", payload.request_id)
            return False

        pending.future.set_result(payload.approved)
        return True

    def cancel_for_connection(self, connection_id: str) -> int:
        """Immediately fail closed all pending approvals bound to a disconnected socket."""
        cancelled = 0
        for pending in list(self._pending.values()):
            if pending.connection_id == connection_id and not pending.future.done():
                pending.future.set_result(False)
                cancelled += 1
        return cancelled

    async def undo_action(self, action_id: str) -> ActionAuditRecord:
        """Revert a previously executed reversible action using its stored snapshot."""
        entry = await self._audit.get_with_snapshot(action_id)
        if entry is None:
            raise HitlExecutionError("Action audit record not found")
        if not entry.record.reversible or entry.undo_snapshot is None:
            raise HitlExecutionError("Action is not reversible")
        if entry.record.status != "executed":
            raise HitlExecutionError(
                f"Only executed actions can be undone (status={entry.record.status})"
            )

        undo_handler = self._registry.get_undo_handler(entry.record.tool_name)
        if undo_handler is None:
            raise HitlExecutionError("Registered undo handler unavailable")

        detail = await undo_handler(entry.undo_snapshot)
        updated = await self._audit.update_outcome(
            action_id,
            status="undone",
            detail=detail,
            reversible=False,
        )
        if updated is None:
            raise HitlExecutionError("Failed to persist undone state")
        return updated

    async def _await_connection_approval(
        self,
        *,
        ctx: HitlContext,
        request_id: str,
        tool_name: str,
        args: dict[str, Any],
        args_hash: str,
    ) -> bool:
        loop = asyncio.get_running_loop()
        future: asyncio.Future[bool] = loop.create_future()
        pending = _PendingApproval(
            request_id=request_id,
            connection_id=ctx.connection_id,
            args_hash=args_hash,
            future=future,
        )
        self._pending[request_id] = pending
        try:
            expires_sec = max(1, min(120, int(round(self._timeout_seconds))))
            await ctx.send_request(
                ToolRequestPayload(
                    request_id=request_id,
                    tool_name=tool_name,
                    args=args,
                    args_hash=args_hash,
                    expires_in_seconds=expires_sec,
                )
            )
            return await asyncio.wait_for(future, timeout=self._timeout_seconds)
        except TimeoutError:
            return False
        except asyncio.CancelledError:
            try:
                await self._audit.update_outcome(
                    request_id,
                    status="denied",
                    detail="Turn cancelled while awaiting administrator confirmation.",
                )
            except RuntimeError as exc:
                logger.warning(
                    "Skipped HITL cancellation audit persistence during shutdown: %s", exc
                )
            raise
        finally:
            self._pending.pop(request_id, None)
