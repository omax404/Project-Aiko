"""Streaming TTS pipeline supporting ElevenLabs (emotion-modulated) and Pocket-TTS."""

from __future__ import annotations

import asyncio
import base64
import logging
import math
import os
import re
import struct
from collections.abc import AsyncIterator, Awaitable, Callable
from dataclasses import dataclass
from typing import Any, Protocol

from aiko_hub.contracts.envelope import AudioChunkPayload

logger = logging.getLogger(__name__)

_DEFAULT_MIME = "audio/pcm;rate=24000;channels=1"
_MP3_MIME = "audio/mpeg"
_ELEVENLABS_BASE = "https://api.elevenlabs.io/v1/text-to-speech"
_ELEVENLABS_MODEL = "eleven_flash_v2_5"
_DEFAULT_ELEVENLABS_VOICE = "FGY2WhTYpPnrIDTdsKH5"  # Laura - Enthusiast, Quirky Attitude

_EMOTION_TAG_RE = re.compile(r"<emotion>.*?</emotion>", re.IGNORECASE | re.DOTALL)
_ACTION_ASTERISK_RE = re.compile(r"\*[^*]{1,80}\*")
_CODE_BLOCK_RE = re.compile(r"```.*?```", re.DOTALL)
_URL_RE = re.compile(r"https?://\S+")
_MARKDOWN_RE = re.compile(r"[`#_~>\[\]]")
_SPACE_RE = re.compile(r"\s+")


def sanitize_for_speech(text: str) -> str:
    """Strip emotion tags, stage actions, code blocks, and markdown before TTS synthesis."""
    cleaned = _EMOTION_TAG_RE.sub(" ", text)
    cleaned = _CODE_BLOCK_RE.sub(" ", cleaned)
    cleaned = _ACTION_ASTERISK_RE.sub(" ", cleaned)
    cleaned = _URL_RE.sub(" ", cleaned)
    cleaned = _MARKDOWN_RE.sub("", cleaned)
    return _SPACE_RE.sub(" ", cleaned).strip()


def _emotion_voice_settings(emotion: str, speed: float) -> dict[str, Any]:
    """Modulate ElevenLabs stability/style parameters from Aiko's live emotional state."""
    mood = (emotion or "neutral").lower()
    stability = 0.50
    similarity = 0.78
    style = 0.28
    if mood in {"happy", "excited", "playful", "boba", "starstruck"}:
        stability, style = 0.36, 0.52
    elif mood in {"shy", "flustered", "affectionate", "romantic"}:
        stability, style = 0.44, 0.42
    elif mood in {"angry", "pouty", "smug", "annoyed"}:
        stability, style = 0.38, 0.48
    elif mood in {"sad", "sleepy", "tired", "calm"}:
        stability, style = 0.68, 0.14
    elif mood in {"surprised", "confused", "anxious"}:
        stability, style = 0.34, 0.44

    return {
        "stability": stability,
        "similarity_boost": similarity,
        "style": style,
        "use_speaker_boost": True,
        "speed": max(0.7, min(1.2, float(speed))),
    }


class VoiceUnavailableError(RuntimeError):
    """Raised when the configured TTS runtime is unavailable."""


@dataclass(frozen=True, slots=True)
class AudioFrame:
    """Encoded or raw PCM16 audio frame yielded by a TtsBackend."""

    pcm_bytes: bytes
    mime_type: str = _DEFAULT_MIME


class TtsBackend(Protocol):
    """Pluggable text-to-speech synthesis backend."""

    def synthesize(
        self, text: str, *, voice_id: str, speed: float
    ) -> AsyncIterator[AudioFrame]: ...


def compute_pcm16_amplitude(pcm_bytes: bytes) -> float:
    """Compute normalized 0.0..1.0 RMS amplitude from little-endian 16-bit PCM bytes."""
    sample_count = len(pcm_bytes) // 2
    if sample_count == 0:
        return 0.0
    samples = struct.unpack(f"<{sample_count}h", pcm_bytes[: sample_count * 2])
    mean_sq = sum(s * s for s in samples) / sample_count
    rms = math.sqrt(mean_sq) / 32768.0
    return max(0.0, min(1.0, round(rms, 4)))


class SyntheticTtsBackend:
    """Deterministic lightweight PCM16 tone backend for offline tests and dev fallback."""

    def __init__(self, *, sample_rate: int = 24000) -> None:
        self._sample_rate = sample_rate

    async def synthesize(
        self, text: str, *, voice_id: str, speed: float
    ) -> AsyncIterator[AudioFrame]:
        _ = voice_id
        duration_s = max(0.04, min(0.25, len(text) * 0.004 / max(0.5, speed)))
        count = max(64, int(self._sample_rate * duration_s))
        samples = [
            int(12000 * math.sin(2.0 * math.pi * 440.0 * i / self._sample_rate))
            for i in range(count)
        ]
        yield AudioFrame(pcm_bytes=struct.pack(f"<{count}h", *samples))


class ElevenLabsTtsBackend:
    """Low-latency ElevenLabs Flash v2.5 streaming TTS with emotion-modulated prosody."""

    async def synthesize_with_options(
        self,
        text: str,
        *,
        voice_id: str,
        speed: float,
        api_key: str,
        emotion: str = "neutral",
    ) -> AsyncIterator[AudioFrame]:
        resolved_key = (api_key or os.environ.get("ELEVENLABS_API_KEY", "")).strip()
        if not resolved_key:
            raise VoiceUnavailableError("ELEVENLABS_API_KEY is not configured")

        resolved_voice = (voice_id or _DEFAULT_ELEVENLABS_VOICE).strip()
        if len(resolved_voice) < 10:
            resolved_voice = _DEFAULT_ELEVENLABS_VOICE

        import aiohttp

        url = f"{_ELEVENLABS_BASE}/{resolved_voice}/stream?output_format=mp3_44100_128"
        headers = {
            "xi-api-key": resolved_key,
            "Content-Type": "application/json",
            "Accept": _MP3_MIME,
        }
        payload = {
            "text": text,
            "model_id": _ELEVENLABS_MODEL,
            "voice_settings": _emotion_voice_settings(emotion, speed),
        }
        timeout = aiohttp.ClientTimeout(total=25.0)
        async with (
            aiohttp.ClientSession(timeout=timeout) as session,
            session.post(url, json=payload, headers=headers) as resp,
        ):
            if resp.status >= 400:
                err_body = (await resp.text())[:240]
                logger.warning("ElevenLabs HTTP %s: %s", resp.status, err_body)
                raise VoiceUnavailableError(f"ElevenLabs returned HTTP {resp.status}")
            audio_bytes = await resp.read()
            if audio_bytes:
                yield AudioFrame(pcm_bytes=audio_bytes, mime_type=_MP3_MIME)


class PocketTtsAdapter:
    """Optional Pocket-TTS adapter that fails closed cleanly when package is absent."""

    def __init__(self, *, fallback: TtsBackend | None = None) -> None:
        self._fallback = fallback

    async def synthesize(
        self, text: str, *, voice_id: str, speed: float
    ) -> AsyncIterator[AudioFrame]:
        try:
            import pocket_tts  # type: ignore[import-not-found]
        except ImportError as exc:
            if self._fallback is not None:
                async for frame in self._fallback.synthesize(text, voice_id=voice_id, speed=speed):
                    yield frame
                return
            raise VoiceUnavailableError(
                "Optional dependency 'pocket_tts' is not installed"
            ) from exc

        pcm_bytes: bytes = await asyncio.to_thread(
            pocket_tts.synthesize_pcm16, text, voice_id=voice_id, speed=speed
        )
        yield AudioFrame(pcm_bytes=pcm_bytes)


class VoicePipeline:
    """Streams sentence audio chunks sequentially with instant cancellation support."""

    def __init__(self, backend: TtsBackend | None = None) -> None:
        self._backend: TtsBackend = backend or PocketTtsAdapter(fallback=SyntheticTtsBackend())
        self._elevenlabs = ElevenLabsTtsBackend()

    async def speak_sentences(
        self,
        *,
        message_id: str,
        sentences: list[str],
        voice_id: str,
        speed: float,
        emit_chunk: Callable[[AudioChunkPayload], Awaitable[None]],
        cancel_event: asyncio.Event | None = None,
        start_seq: int = 0,
        mark_final: bool = True,
        provider: str = "pocket",
        api_key: str = "",
        emotion: str = "neutral",
    ) -> int:
        """Synthesize sentences in order and emit canonical AudioChunkPayload frames."""
        seq = start_seq
        non_empty = [sanitize_for_speech(s) for s in sentences]
        non_empty = [s for s in non_empty if s]
        for idx, sentence in enumerate(non_empty):
            if cancel_event is not None and cancel_event.is_set():
                return seq
            frames: list[AudioFrame] = []
            if provider == "elevenlabs":
                try:
                    async for frame in self._elevenlabs.synthesize_with_options(
                        sentence,
                        voice_id=voice_id,
                        speed=speed,
                        api_key=api_key,
                        emotion=emotion,
                    ):
                        if cancel_event is not None and cancel_event.is_set():
                            return seq
                        frames.append(frame)
                except Exception as exc:
                    logger.warning("ElevenLabs synthesis skipped (%s)", type(exc).__name__)
                    continue
            else:
                async for frame in self._backend.synthesize(
                    sentence, voice_id=voice_id, speed=speed
                ):
                    if cancel_event is not None and cancel_event.is_set():
                        return seq
                    frames.append(frame)

            is_last_sentence = idx == len(non_empty) - 1
            for f_idx, frame in enumerate(frames):
                if cancel_event is not None and cancel_event.is_set():
                    return seq
                is_final = mark_final and is_last_sentence and (f_idx == len(frames) - 1)
                amp = (
                    0.55
                    if frame.mime_type == _MP3_MIME
                    else compute_pcm16_amplitude(frame.pcm_bytes)
                )
                payload = AudioChunkPayload(
                    message_id=message_id,
                    seq=seq,
                    mime_type=frame.mime_type,
                    data_b64=base64.b64encode(frame.pcm_bytes).decode("ascii"),
                    amplitude=amp,
                    is_final=is_final,
                )
                await emit_chunk(payload)
                seq += 1
        return seq
