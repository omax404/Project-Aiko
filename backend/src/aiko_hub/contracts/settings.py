"""Pydantic v2 contract models mirroring packages/contracts/schemas/settings.schema.json."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

LlmProvider = Literal["ollama", "openai", "anthropic", "gemini", "openrouter", "custom"]
VoiceProvider = Literal["elevenlabs", "pocket", "disabled"]
VisionProvider = Literal["ollama", "cloud", "disabled"]
LayoutMode = Literal["workspace", "pet"]


class LlmSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    provider: LlmProvider = "custom"
    url: str = Field(default="https://api.llm7.io/v1/chat/completions", max_length=2048)
    model: str = Field(default="gemma-4-31b", min_length=1, max_length=256)
    fallback_model: str | None = Field(default="gpt-oss-120b", max_length=256)
    api_key: str = Field(default="", max_length=1024)
    timeout_seconds: int = Field(default=60, ge=5, le=300)


class VoiceSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    enabled: bool = False
    provider: VoiceProvider = "pocket"
    voice_id: str = Field(default="FGY2WhTYpPnrIDTdsKH5", min_length=1, max_length=64)
    api_key: str = Field(default="", max_length=1024)
    speed: float = Field(default=1.0, ge=0.5, le=2.0)


class VisionSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    enabled: bool = False
    provider: VisionProvider = "ollama"
    model: str = Field(default="minicpm-v", max_length=256)
    grid_overlay: bool = True


class AppearanceSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    theme_color: str = Field(default="#b49bf0", pattern=r"^#[0-9A-Fa-f]{6}$")
    avatar_scale: float = Field(default=1.0, ge=0.4, le=2.0)
    dynamics_intensity: int = Field(default=80, ge=0, le=100)
    show_animated_assets: bool = True
    layout_mode: LayoutMode = "workspace"


class MemorySettings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    proactive_enabled: bool = False
    proactive_interval_seconds: int = Field(default=180, ge=10, le=3600)
    instructions_enabled: bool = True
    instructions: list[str] = Field(default_factory=list, max_length=50)


class AppSettings(BaseModel):
    """Canonical unified configuration object."""

    model_config = ConfigDict(extra="forbid")

    llm: LlmSettings = Field(default_factory=LlmSettings)
    voice: VoiceSettings = Field(default_factory=VoiceSettings)
    vision: VisionSettings = Field(default_factory=VisionSettings)
    appearance: AppearanceSettings = Field(default_factory=AppearanceSettings)
    memory: MemorySettings = Field(default_factory=MemorySettings)


class LlmSettingsPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    provider: LlmProvider | None = None
    url: str | None = Field(default=None, max_length=2048)
    model: str | None = Field(default=None, min_length=1, max_length=256)
    fallback_model: str | None = Field(default=None, max_length=256)
    api_key: str | None = Field(default=None, max_length=1024)
    timeout_seconds: int | None = Field(default=None, ge=5, le=300)


class VoiceSettingsPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    enabled: bool | None = None
    provider: VoiceProvider | None = None
    voice_id: str | None = Field(default=None, min_length=1, max_length=64)
    api_key: str | None = Field(default=None, max_length=1024)
    speed: float | None = Field(default=None, ge=0.5, le=2.0)


class VisionSettingsPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    enabled: bool | None = None
    provider: VisionProvider | None = None
    model: str | None = Field(default=None, max_length=256)
    grid_overlay: bool | None = None


class AppearanceSettingsPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    theme_color: str | None = Field(default=None, pattern=r"^#[0-9A-Fa-f]{6}$")
    avatar_scale: float | None = Field(default=None, ge=0.4, le=2.0)
    dynamics_intensity: int | None = Field(default=None, ge=0, le=100)
    show_animated_assets: bool | None = None
    layout_mode: LayoutMode | None = None


class MemorySettingsPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    proactive_enabled: bool | None = None
    proactive_interval_seconds: int | None = Field(default=None, ge=10, le=3600)
    instructions_enabled: bool | None = None
    instructions: list[str] | None = Field(default=None, max_length=50)


class AppSettingsPatch(BaseModel):
    """Partial update contract for PATCH /api/settings."""

    model_config = ConfigDict(extra="forbid")

    llm: LlmSettingsPatch | None = None
    voice: VoiceSettingsPatch | None = None
    vision: VisionSettingsPatch | None = None
    appearance: AppearanceSettingsPatch | None = None
    memory: MemorySettingsPatch | None = None
