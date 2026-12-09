"""Streaming TTS pipeline computing normalized RMS lip-sync amplitude per audio chunk."""

from __future__ import annotations

import asyncio
import base64
import math
import struct
from collections.abc import AsyncIterator, Awaitable, Callable
from dataclasses import dataclass
from typing import Protocol

from aiko_hub.contracts.envelope import AudioChunkPayload

_DEFAULT_MIME = "audio/pcm;rate=24000;channels=1"


class VoiceUnavailableError(RuntimeError):
    """Raised when the configured local TTS runtime is unavailable."""


@dataclass(frozen=True, slots=True)
class AudioFrame:
    """Raw PCM16 audio frame yielded by a TtsBackend."""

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
    ) -> int:
        """Synthesize sentences in order and emit canonical AudioChunkPayload frames."""
        seq = start_seq
        non_empty = [s.strip() for s in sentences if s.strip()]
        for idx, sentence in enumerate(non_empty):
            if cancel_event is not None and cancel_event.is_set():
                return seq
            frames: list[AudioFrame] = []
            async for frame in self._backend.synthesize(sentence, voice_id=voice_id, speed=speed):
                if cancel_event is not None and cancel_event.is_set():
                    return seq
                frames.append(frame)

            is_last_sentence = idx == len(non_empty) - 1
            for f_idx, frame in enumerate(frames):
                if cancel_event is not None and cancel_event.is_set():
                    return seq
                is_final = mark_final and is_last_sentence and (f_idx == len(frames) - 1)
                payload = AudioChunkPayload(
                    message_id=message_id,
                    seq=seq,
                    mime_type=frame.mime_type,
                    data_b64=base64.b64encode(frame.pcm_bytes).decode("ascii"),
                    amplitude=compute_pcm16_amplitude(frame.pcm_bytes),
                    is_final=is_final,
                )
                await emit_chunk(payload)
                seq += 1
        return seq
