"""Structured JSON logging and token/credential redaction filter."""

from __future__ import annotations

import contextvars
import json
import logging
import re
from datetime import UTC, datetime
from typing import Any

_CORRELATION_ID: contextvars.ContextVar[str] = contextvars.ContextVar(
    "aiko_correlation_id", default=""
)

_QUERY_TOKEN_RE = re.compile(r"(?i)(token=)[^&\s\"']+")
_BEARER_RE = re.compile(r"(?i)(Bearer\s+)[A-Za-z0-9._\-]+")
_RAW_KEY_RE = re.compile(
    r"(sk-[A-Za-z0-9_\-]{12,}|ghp_[A-Za-z0-9]{16,}|gho_[A-Za-z0-9]{16,}|AIza[0-9A-Za-z_\-]{16,})"
)


def set_correlation_id(cid: str) -> contextvars.Token[str]:
    """Bind a request/session correlation ID to the active async context."""
    return _CORRELATION_ID.set(cid)


def reset_correlation_id(token: contextvars.Token[str]) -> None:
    """Restore previous correlation ID context."""
    _CORRELATION_ID.reset(token)


def redact_sensitive_text(value: str) -> str:
    """Scrub query tokens, Bearer tokens, and known API key prefixes from log text."""
    cleaned = _QUERY_TOKEN_RE.sub(r"\1[REDACTED]", value)
    cleaned = _BEARER_RE.sub(r"\1[REDACTED]", cleaned)
    return _RAW_KEY_RE.sub("[REDACTED_SECRET]", cleaned)


class TokenRedactionFilter(logging.Filter):
    """Logging filter preventing tokens or secrets from hitting console/file logs."""

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.msg, str):
            record.msg = redact_sensitive_text(record.msg)
        if record.args:
            if isinstance(record.args, tuple):
                record.args = tuple(
                    redact_sensitive_text(arg) if isinstance(arg, str) else arg
                    for arg in record.args
                )
            elif isinstance(record.args, dict):
                record.args = {
                    k: redact_sensitive_text(v) if isinstance(v, str) else v
                    for k, v in record.args.items()
                }
        return True


class StructuredJsonFormatter(logging.Formatter):
    """Emit structured JSON log records with correlation context."""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "ts": datetime.fromtimestamp(record.created, tz=UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": redact_sensitive_text(record.getMessage()),
        }
        cid = _CORRELATION_ID.get()
        if cid:
            payload["correlation_id"] = cid
        if record.exc_info:
            payload["exception"] = redact_sensitive_text(self.formatException(record.exc_info))
        return json.dumps(payload, ensure_ascii=False)


def configure_logging(level: int = logging.INFO) -> logging.Filter:
    """Attach structured formatting and redaction filter to root and aiohttp loggers."""
    redactor = TokenRedactionFilter()
    root = logging.getLogger()
    root.setLevel(level)
    if not root.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(StructuredJsonFormatter())
        handler.addFilter(redactor)
        root.addHandler(handler)
    else:
        for existing in root.handlers:
            if not any(isinstance(f, TokenRedactionFilter) for f in existing.filters):
                existing.addFilter(redactor)

    access_logger = logging.getLogger("aiohttp.access")
    if not any(isinstance(f, TokenRedactionFilter) for f in access_logger.filters):
        access_logger.addFilter(redactor)
    return redactor
