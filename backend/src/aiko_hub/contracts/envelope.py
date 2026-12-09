"""Pydantic v2 models mirroring packages/contracts/schemas/realtime-envelope.schema.json."""

from __future__ import annotations

import time
import uuid
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

EnvelopeType = Literal[
    "auth",
    "auth_ok",
    "ping",
    "pong",
    "chat",
    "branch",
    "chat_start",
    "chat_token",
    "chat_end",
    "audio_chunk",
    "emotion_sync",
    "tool_request",
    "tool_response",
    "system",
    "state",
    "error",
]


class ChemicalAxes(BaseModel):
    model_config = ConfigDict(extra="forbid")

    dopamine: float = Field(ge=0.0, le=1.0)
    serotonin: float = Field(ge=0.0, le=1.0)
    cortisol: float = Field(ge=0.0, le=1.0)
    adrenaline: float = Field(ge=0.0, le=1.0)
    oxytocin: float = Field(ge=0.0, le=1.0)
    melatonin: float = Field(ge=0.0, le=1.0)


class AuthPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")
    token: str = Field(min_length=1)


class AuthOkPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")
    sub: str = Field(min_length=1)
    is_admin: bool
    token_type: str = Field(min_length=1)


class EmptyPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ChatPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")
    text: str = Field(max_length=50000)
    attachments: list[str] | None = Field(default=None, max_length=16)


class BranchPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")
    message_id: str = Field(min_length=1, max_length=128)
    text: str = Field(max_length=50000)
    attachments: list[str] | None = Field(default=None, max_length=16)


class ChatStartPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")
    message_id: str = Field(min_length=1)
    role: Literal["user", "assistant", "system"]
    text: str


class ChatTokenPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")
    message_id: str = Field(min_length=1)
    token: str
    emotion: str


class ChatEndPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")
    message_id: str = Field(min_length=1)
    role: Literal["assistant", "system"]
    text: str
    emotion: str
    proactive: bool | None = None


class AudioChunkPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")
    message_id: str = Field(min_length=1)
    seq: int = Field(ge=0)
    mime_type: str = Field(min_length=1)
    data_b64: str
    amplitude: float = Field(ge=0.0, le=1.0)
    is_final: bool


class EmotionSyncPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")
    chemicals: ChemicalAxes
    baselines: ChemicalAxes
    dominant_emotion: str
    is_flushing: bool


class ToolRequestPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")
    request_id: str = Field(min_length=1)
    tool_name: str = Field(min_length=1)
    args: dict[str, Any]
    args_hash: str = Field(min_length=64, max_length=64)
    expires_in_seconds: int = Field(ge=1, le=120)


class ToolResponsePayload(BaseModel):
    model_config = ConfigDict(extra="forbid")
    request_id: str = Field(min_length=1)
    approved: bool
    args_hash: str | None = None


class SystemPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")
    action: Literal["reload_config", "cancel_turn", "proactive_toggle"]
    state: bool | None = None
    interval: int | None = Field(default=None, ge=10, le=3600)


class StatePayload(BaseModel):
    model_config = ConfigDict(extra="forbid")
    thinking: bool | None = None
    listening: bool | None = None
    info: str | None = None


class ErrorPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")
    code: str = Field(min_length=1)
    message: str = Field(min_length=1)


_PAYLOAD_MODELS: dict[EnvelopeType, type[BaseModel]] = {
    "auth": AuthPayload,
    "auth_ok": AuthOkPayload,
    "ping": EmptyPayload,
    "pong": EmptyPayload,
    "chat": ChatPayload,
    "branch": BranchPayload,
    "chat_start": ChatStartPayload,
    "chat_token": ChatTokenPayload,
    "chat_end": ChatEndPayload,
    "audio_chunk": AudioChunkPayload,
    "emotion_sync": EmotionSyncPayload,
    "tool_request": ToolRequestPayload,
    "tool_response": ToolResponsePayload,
    "system": SystemPayload,
    "state": StatePayload,
    "error": ErrorPayload,
}


class RealtimeEnvelope(BaseModel):
    """Canonical validated envelope for all WebSocket frames."""

    model_config = ConfigDict(extra="forbid")

    msg_id: str = Field(default_factory=lambda: str(uuid.uuid4()), min_length=1, max_length=128)
    timestamp: float = Field(default_factory=time.time, ge=0.0)
    type: EnvelopeType
    session_id: str | None = Field(default=None, max_length=128)
    payload: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _validate_typed_payload(self) -> RealtimeEnvelope:
        model_cls = _PAYLOAD_MODELS[self.type]
        validated = model_cls.model_validate(self.payload)
        self.payload = validated.model_dump(exclude_none=True)
        return self

    def parse_payload(self) -> BaseModel:
        """Return typed payload object corresponding to `self.type`."""
        return _PAYLOAD_MODELS[self.type].model_validate(self.payload)


def make_envelope(
    msg_type: EnvelopeType,
    payload: BaseModel | dict[str, Any],
    session_id: str | None = None,
) -> RealtimeEnvelope:
    """Build and validate a canonical RealtimeEnvelope."""
    raw_payload = (
        payload.model_dump(exclude_none=True) if isinstance(payload, BaseModel) else payload
    )
    return RealtimeEnvelope(type=msg_type, session_id=session_id, payload=raw_payload)
