"""Unified BrainOrchestrator connecting LLM streaming, SentenceChunker, Voice, and Memory."""

from __future__ import annotations

import asyncio
import re
import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from aiko_hub.brain.prompt import PromptComposer
from aiko_hub.brain.providers import HttpLlmProvider, LlmProvider
from aiko_hub.config.store import SettingsStore
from aiko_hub.contracts.envelope import (
    AudioChunkPayload,
    ChatEndPayload,
    ChatStartPayload,
    ChatTokenPayload,
    RealtimeEnvelope,
    make_envelope,
)
from aiko_hub.emotion.engine import EmotionEngine
from aiko_hub.memory.store import MemoryStore, extract_candidate_facts
from aiko_hub.persistence.repositories import MessageRepository
from aiko_hub.persistence.write_queue import WriteQueue
from aiko_hub.tools.hitl import HitlGate
from aiko_hub.voice.chunker import SentenceChunker
from aiko_hub.voice.pipeline import VoicePipeline

EmitEnvelope = Callable[[RealtimeEnvelope], Awaitable[None]]

_REPLY_EMOTION_RE = re.compile(r"<emotion>\s*([a-zA-Z_-]{2,24})\s*</emotion>", re.IGNORECASE)


@dataclass(frozen=True, slots=True)
class TurnResult:
    """Summary of a completed assistant turn."""

    session_id: str
    message_id: str
    assistant_text: str
    dominant_emotion: str


class BrainOrchestrator:
    """Runs end-to-end streaming turns while keeping TTS, memory, and HITL unified."""

    def __init__(
        self,
        *,
        settings: SettingsStore,
        messages: MessageRepository,
        memories: MemoryStore,
        emotions: EmotionEngine,
        voice: VoicePipeline,
        hitl: HitlGate,
        write_queue: WriteQueue,
        provider: LlmProvider | None = None,
        composer: PromptComposer | None = None,
    ) -> None:
        self._settings = settings
        self._messages = messages
        self._memories = memories
        self._emotions = emotions
        self._voice = voice
        self._hitl = hitl
        self._write_queue = write_queue
        self._provider: LlmProvider = provider or HttpLlmProvider()
        self._composer = composer or PromptComposer()

    async def run_turn(
        self,
        *,
        owner_sub: str,
        session_id: str | None,
        user_text: str,
        attachments: list[str],
        emit: EmitEnvelope,
        cancel_event: asyncio.Event | None = None,
    ) -> TurnResult:
        """Persist user message, stream LLM + sentence TTS, emit envelopes, extract memories."""
        user_msg_id = uuid.uuid4().hex
        session_summary, _ = await self._messages.append_message(
            owner_sub=owner_sub,
            session_id=session_id,
            role="user",
            content=user_text,
            attachments=attachments,
            message_id=user_msg_id,
        )
        resolved_sid = session_summary.id

        await emit(
            make_envelope(
                "chat_start",
                ChatStartPayload(message_id=user_msg_id, role="user", text=user_text),
                session_id=resolved_sid,
            )
        )

        # Recall memories and recent history prior to streaming
        recalled = await self._memories.recall(owner_sub, user_text, limit=8)
        recent_records = await self._messages.list_for_session(owner_sub, resolved_sid, limit=20)
        history = [
            {"role": rec.role, "content": rec.content}
            for rec in recent_records
            if rec.id != user_msg_id
        ]

        emotion_snap = self._emotions.apply_stimulus(user_text)
        runtime_settings = self._settings.get_runtime_settings()
        prompt_messages = self._composer.build_messages(
            settings=runtime_settings,
            emotion=emotion_snap,
            recalled_memories=[item.content for item in recalled],
            history=history,
            user_text=user_text,
        )

        reply_msg_id = uuid.uuid4().hex
        chunker = SentenceChunker()
        accumulated_parts: list[str] = []
        audio_seq = 0
        voice_enabled = (
            runtime_settings.voice.enabled and runtime_settings.voice.provider != "disabled"
        )

        async def _emit_audio(payload: AudioChunkPayload) -> None:
            await emit(make_envelope("audio_chunk", payload, session_id=resolved_sid))

        async for chunk in self._provider.stream_chat(prompt_messages, settings=runtime_settings):
            if cancel_event is not None and cancel_event.is_set():
                break
            if chunk.tool_name is not None:
                outcome = await self._hitl.execute(chunk.tool_name, chunk.tool_args or {})
                tool_note = f" [{outcome.status}: {outcome.detail}]"
                accumulated_parts.append(tool_note)
                await emit(
                    make_envelope(
                        "chat_token",
                        ChatTokenPayload(
                            message_id=reply_msg_id,
                            token=tool_note,
                            emotion=emotion_snap.dominant_emotion,
                        ),
                        session_id=resolved_sid,
                    )
                )
                continue

            if not chunk.text:
                continue

            accumulated_parts.append(chunk.text)
            await emit(
                make_envelope(
                    "chat_token",
                    ChatTokenPayload(
                        message_id=reply_msg_id,
                        token=chunk.text,
                        emotion=emotion_snap.dominant_emotion,
                    ),
                    session_id=resolved_sid,
                )
            )
            if voice_enabled:
                ready_sentences = chunker.push(chunk.text)
                if ready_sentences:
                    audio_seq = await self._voice.speak_sentences(
                        message_id=reply_msg_id,
                        sentences=ready_sentences,
                        voice_id=runtime_settings.voice.voice_id,
                        speed=runtime_settings.voice.speed,
                        emit_chunk=_emit_audio,
                        cancel_event=cancel_event,
                        start_seq=audio_seq,
                        mark_final=False,
                        provider=runtime_settings.voice.provider,
                        api_key=runtime_settings.voice.api_key,
                        emotion=emotion_snap.dominant_emotion,
                    )

        if voice_enabled and (cancel_event is None or not cancel_event.is_set()):
            trailing = chunker.flush()
            if trailing:
                audio_seq = await self._voice.speak_sentences(
                    message_id=reply_msg_id,
                    sentences=trailing,
                    voice_id=runtime_settings.voice.voice_id,
                    speed=runtime_settings.voice.speed,
                    emit_chunk=_emit_audio,
                    cancel_event=cancel_event,
                    start_seq=audio_seq,
                    mark_final=True,
                    provider=runtime_settings.voice.provider,
                    api_key=runtime_settings.voice.api_key,
                    emotion=emotion_snap.dominant_emotion,
                )
            elif audio_seq > 0:
                await _emit_audio(
                    AudioChunkPayload(
                        message_id=reply_msg_id,
                        seq=audio_seq,
                        mime_type="audio/mpeg"
                        if runtime_settings.voice.provider == "elevenlabs"
                        else "audio/pcm;rate=24000;channels=1",
                        data_b64="",
                        amplitude=0.0,
                        is_final=True,
                    )
                )

        raw_assistant = "".join(accumulated_parts).strip() or "Ready."
        em_match = _REPLY_EMOTION_RE.search(raw_assistant)
        final_emotion = (
            em_match.group(1).strip().lower() if em_match else emotion_snap.dominant_emotion
        )
        assistant_text = _REPLY_EMOTION_RE.sub("", raw_assistant).strip() or "Ready."
        await self._messages.append_message(
            owner_sub=owner_sub,
            session_id=resolved_sid,
            role="assistant",
            content=assistant_text,
            emotion=final_emotion,
            message_id=reply_msg_id,
        )

        await emit(
            make_envelope(
                "chat_end",
                ChatEndPayload(
                    message_id=reply_msg_id,
                    role="assistant",
                    text=assistant_text,
                    emotion=final_emotion,
                ),
                session_id=resolved_sid,
            )
        )
        await emit(
            make_envelope(
                "emotion_sync",
                self._emotions.to_sync_payload(),
                session_id=resolved_sid,
            )
        )

        # Non-blocking background fact extraction via bounded WriteQueue
        candidate_facts = extract_candidate_facts(user_text)
        if candidate_facts:
            await self._write_queue.enqueue(lambda: self._persist_facts(owner_sub, candidate_facts))

        return TurnResult(
            session_id=resolved_sid,
            message_id=reply_msg_id,
            assistant_text=assistant_text,
            dominant_emotion=emotion_snap.dominant_emotion,
        )

    async def _persist_facts(
        self,
        owner_sub: str,
        facts: list[tuple[str, str, float]],
    ) -> None:
        for text, category, importance in facts:
            await self._memories.remember(
                owner_sub=owner_sub,
                content=text,
                category=category,  # type: ignore[arg-type]
                importance=importance,
            )
