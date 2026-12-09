"""Unit tests for SentenceChunker, RMS amplitude calculation, and VoicePipeline."""

from __future__ import annotations

import asyncio
import struct

from aiko_hub.contracts.envelope import AudioChunkPayload
from aiko_hub.voice.chunker import SentenceChunker
from aiko_hub.voice.pipeline import (
    SyntheticTtsBackend,
    VoicePipeline,
    compute_pcm16_amplitude,
)


def test_sentence_chunker_splits_stream_and_strips_code_blocks() -> None:
    chunker = SentenceChunker()
    tokens = [
        "Hello ",
        "there! ",
        "Here is code:\n```python\nprint('secret')\n```\n",
        "Pretty cool, right? ",
        "And one trailing thought",
    ]
    emitted: list[str] = []
    for tok in tokens:
        emitted.extend(chunker.push(tok))
    emitted.extend(chunker.flush())

    assert len(emitted) == 3
    assert emitted[0] == "Hello there!"
    assert "print" not in emitted[1]
    assert "Pretty cool, right?" in emitted[1]
    assert emitted[2] == "And one trailing thought"


def test_compute_pcm16_amplitude_bounds() -> None:
    silence = b"\x00\x00" * 100
    assert compute_pcm16_amplitude(silence) == 0.0

    loud = struct.pack("<100h", *([24000, -24000] * 50))
    amp = compute_pcm16_amplitude(loud)
    assert 0.5 < amp <= 1.0


async def test_voice_pipeline_streams_audio_chunks_and_supports_cancel() -> None:
    pipeline = VoicePipeline(backend=SyntheticTtsBackend())
    received: list[AudioChunkPayload] = []

    async def _emit(chunk: AudioChunkPayload) -> None:
        received.append(chunk)

    await pipeline.speak_sentences(
        message_id="msg-voice-1",
        sentences=["Hello world!", "Second sentence."],
        voice_id="alba",
        speed=1.0,
        emit_chunk=_emit,
    )
    assert len(received) >= 2
    assert [c.seq for c in received] == list(range(len(received)))
    assert received[-1].is_final is True
    assert all(0.0 <= c.amplitude <= 1.0 for c in received)

    # Cancellation mid-stream aborts promptly without hanging
    cancel_event = asyncio.Event()
    cancel_event.set()
    cancelled_out: list[AudioChunkPayload] = []
    await pipeline.speak_sentences(
        message_id="msg-voice-2",
        sentences=["Never spoken."],
        voice_id="alba",
        speed=1.0,
        emit_chunk=lambda c: _collect(cancelled_out, c),
        cancel_event=cancel_event,
    )
    assert cancelled_out == []


async def _collect(target: list[AudioChunkPayload], item: AudioChunkPayload) -> None:
    target.append(item)
