"""Verify Pydantic v2 contracts match canonical JSON Schemas 1:1."""

from __future__ import annotations

import json
from pathlib import Path
from typing import get_args

import jsonschema
import pytest

from aiko_hub.contracts import (
    AppSettings,
    EnvelopeType,
    RealtimeEnvelope,
    make_envelope,
)

SCHEMAS_DIR = Path(__file__).resolve().parents[3] / "packages" / "contracts" / "schemas"


def _load_schema(name: str) -> dict[str, object]:
    return json.loads((SCHEMAS_DIR / name).read_text(encoding="utf-8"))


def test_canonical_schemas_are_valid_json_documents() -> None:
    for filename in (
        "realtime-envelope.schema.json",
        "settings.schema.json",
        "rest-api.json",
    ):
        parsed = _load_schema(filename)
        assert isinstance(parsed, dict) and parsed


def test_envelope_types_match_json_schema() -> None:
    schema = _load_schema("realtime-envelope.schema.json")
    enum_values = schema["properties"]["type"]["enum"]  # type: ignore[index]
    assert list(get_args(EnvelopeType)) == enum_values


def test_pydantic_envelopes_validate_against_json_schema() -> None:
    schema = _load_schema("realtime-envelope.schema.json")
    samples = [
        make_envelope("auth", {"token": "jwt-token"}),
        make_envelope(
            "auth_ok", {"sub": "desktop_owner", "is_admin": True, "token_type": "desktop_owner"}
        ),
        make_envelope("ping", {}),
        make_envelope("pong", {}),
        make_envelope("chat", {"text": "Hello", "attachments": []}, session_id="s1"),
        make_envelope("branch", {"message_id": "m1", "text": "Edited"}, session_id="s1"),
        make_envelope(
            "chat_start", {"message_id": "m1", "role": "user", "text": "Hello"}, session_id="s1"
        ),
        make_envelope(
            "chat_token", {"message_id": "m1", "token": "Hi!", "emotion": "happy"}, session_id="s1"
        ),
        make_envelope(
            "chat_end",
            {"message_id": "m1", "role": "assistant", "text": "Hi!", "emotion": "happy"},
            session_id="s1",
        ),
        make_envelope(
            "audio_chunk",
            {
                "message_id": "m1",
                "seq": 0,
                "mime_type": "audio/pcm;rate=24000",
                "data_b64": "AAAA",
                "amplitude": 0.42,
                "is_final": True,
            },
            session_id="s1",
        ),
        make_envelope(
            "emotion_sync",
            {
                "chemicals": {
                    "dopamine": 0.5,
                    "serotonin": 0.5,
                    "cortisol": 0.2,
                    "adrenaline": 0.1,
                    "oxytocin": 0.3,
                    "melatonin": 0.1,
                },
                "baselines": {
                    "dopamine": 0.5,
                    "serotonin": 0.5,
                    "cortisol": 0.2,
                    "adrenaline": 0.1,
                    "oxytocin": 0.3,
                    "melatonin": 0.1,
                },
                "dominant_emotion": "neutral",
                "is_flushing": False,
            },
        ),
        make_envelope(
            "tool_request",
            {
                "request_id": "req-1",
                "tool_name": "set_clipboard",
                "args": {"text": "abc"},
                "args_hash": "a" * 64,
                "expires_in_seconds": 30,
            },
            session_id="s1",
        ),
        make_envelope("tool_response", {"request_id": "req-1", "approved": True}, session_id="s1"),
        make_envelope("system", {"action": "proactive_toggle", "state": True, "interval": 60}),
        make_envelope("state", {"thinking": True}),
        make_envelope("error", {"code": "UNAUTHORIZED", "message": "Token required"}),
    ]
    for env in samples:
        dumped = env.model_dump()
        jsonschema.validate(instance=dumped, schema=schema)
        roundtrip = RealtimeEnvelope.model_validate(dumped)
        assert roundtrip.type == env.type


def test_settings_default_validates_against_json_schema() -> None:
    schema = _load_schema("settings.schema.json")
    settings = AppSettings()
    jsonschema.validate(instance=settings.model_dump(), schema=schema)


def test_invalid_envelope_payload_rejected() -> None:
    with pytest.raises(ValueError):
        make_envelope("chat", {"text": "ok", "extra_field": 1})
