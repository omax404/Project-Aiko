"""REST DTO models mirroring contracts/rest-api.json."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class StatusResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Literal["online"] = "online"
    version: str
    hub_port: int = Field(ge=1, le=65535)


class HealthResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Literal["healthy", "degraded"]
    timestamp: str
    subsystems: dict[str, Literal["online", "offline", "degraded"]]


class TokenResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    token: str = Field(min_length=1)
    is_admin: bool
    token_type: str = Field(min_length=1)
    expires_hours: int = Field(ge=1)


class SessionCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str | None = Field(default=None, min_length=1, max_length=128)
    title: str = Field(default="New Conversation", min_length=1, max_length=200)


class SessionPatchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str | None = Field(default=None, min_length=1, max_length=200)
    pinned: bool | None = None


class SessionSummary(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    title: str
    preview: str
    pinned: bool
    created_at: float
    updated_at: float


class MessageRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    session_id: str
    seq: int
    role: Literal["user", "assistant", "system"]
    content: str
    emotion: str
    attachments: list[str]
    created_at: float


class ReminderCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    session_id: str | None = Field(default=None, max_length=128)
    text: str = Field(min_length=1, max_length=1000)
    due_at: float = Field(gt=0.0)


class ReminderRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    owner_sub: str
    session_id: str | None
    text: str
    due_at: float
    delivered: bool
    created_at: float


class ActionAuditRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    session_id: str
    actor_sub: str
    tool_name: str
    args_summary: dict[str, object]
    args_hash: str
    status: Literal["pending", "executed", "denied", "blocked", "error", "undone"]
    detail: str
    reversible: bool
    undo_type: str | None = None
    created_at: float
    updated_at: float


class UndoResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Literal["undone"]
    action_id: str
    detail: str


class UploadResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    filename: str
    signed_url: str
    size_bytes: int
    content_type: str


class MemoryCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    content: str = Field(min_length=1, max_length=2000)
    category: Literal["fact", "preference", "episode", "instruction"] = "fact"
    importance: float = Field(default=0.5, ge=0.0, le=1.0)


class MemoryRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    owner_sub: str
    content: str
    category: Literal["fact", "preference", "episode", "instruction"]
    importance: float
    created_at: float
    updated_at: float


class ErrorResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: str
    message: str
