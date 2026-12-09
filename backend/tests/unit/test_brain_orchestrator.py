"""Unit tests for PromptComposer, BrainOrchestrator, and ProactiveScheduler."""

from __future__ import annotations

import base64
import time
from collections.abc import AsyncIterator

from aiko_hub.brain.orchestrator import BrainOrchestrator
from aiko_hub.brain.proactive import ProactiveScheduler
from aiko_hub.brain.prompt import PromptComposer
from aiko_hub.brain.providers import LlmChunk
from aiko_hub.config.store import SettingsStore
from aiko_hub.contracts.envelope import AudioChunkPayload, RealtimeEnvelope
from aiko_hub.contracts.settings import (
    AppSettings,
    AppSettingsPatch,
    MemorySettingsPatch,
    VoiceSettingsPatch,
)
from aiko_hub.emotion.engine import EmotionEngine
from aiko_hub.memory.store import MemoryStore
from aiko_hub.paths import AppPaths
from aiko_hub.persistence.database import Database
from aiko_hub.persistence.repositories import (
    AuditRepository,
    MessageRepository,
    ReminderRepository,
)
from aiko_hub.persistence.write_queue import WriteQueue
from aiko_hub.tools.builtins import register_builtin_tools
from aiko_hub.tools.hitl import HitlGate
from aiko_hub.tools.registry import ToolRegistry
from aiko_hub.voice.pipeline import SyntheticTtsBackend, VoicePipeline


class _StubCipher:
    def encrypt(self, plaintext: str) -> str:
        return base64.b64encode(plaintext.encode()).decode("ascii")

    def decrypt(self, ciphertext: str) -> str:
        return base64.b64decode(ciphertext.encode("ascii")).decode()


class _ScriptedProvider:
    def __init__(self, tokens: list[str]) -> None:
        self._tokens = tokens

    async def stream_chat(
        self,
        messages: list[dict[str, str]],
        *,
        settings: AppSettings,
    ) -> AsyncIterator[LlmChunk]:
        _ = (messages, settings)
        for tok in self._tokens:
            yield LlmChunk(text=tok)


def test_prompt_composer_includes_instructions_memories_and_emotion() -> None:
    composer = PromptComposer()
    settings = AppSettings(
        memory={  # type: ignore[arg-type]
            "instructions_enabled": True,
            "instructions": ["Always speak warmly."],
        }
    )
    msgs = composer.build_messages(
        settings=settings,
        emotion=EmotionEngine().snapshot(),
        recalled_memories=["User drinks matcha daily."],
        history=[{"role": "user", "content": "Hi"}],
        user_text="What should I drink?",
    )
    assert msgs[0]["role"] == "system"
    assert "Always speak warmly." in msgs[0]["content"]
    assert "User drinks matcha daily." in msgs[0]["content"]
    assert msgs[-1] == {"role": "user", "content": "What should I drink?"}


async def test_brain_orchestrator_streams_tokens_voice_and_persists_memories(
    tmp_paths: AppPaths,
) -> None:
    tmp_paths.ensure_directories()
    db = Database(tmp_paths.database_file)
    await db.connect()
    queue = WriteQueue(maxsize=32)
    queue.start()
    try:
        settings_store = SettingsStore(paths=tmp_paths, cipher=_StubCipher())
        await settings_store.load()
        await settings_store.patch(
            AppSettingsPatch(voice=VoiceSettingsPatch(enabled=True, voice_id="alba"))
        )
        memories = MemoryStore(db)
        messages_repo = MessageRepository(db)
        emotions = EmotionEngine()
        tools = ToolRegistry()
        register_builtin_tools(tools, paths=tmp_paths)
        hitl = HitlGate(registry=tools, audit_repo=AuditRepository(db))
        voice = VoicePipeline(backend=SyntheticTtsBackend())

        orchestrator = BrainOrchestrator(
            settings=settings_store,
            messages=messages_repo,
            memories=memories,
            emotions=emotions,
            voice=voice,
            hitl=hitl,
            write_queue=queue,
            provider=_ScriptedProvider(["Hello ", "Ousmo! ", "Matcha is ready."]),
        )

        emitted: list[RealtimeEnvelope] = []

        async def _emit(env: RealtimeEnvelope) -> None:
            emitted.append(env)

        result = await orchestrator.run_turn(
            owner_sub="desktop_owner",
            session_id=None,
            user_text="My name is Ousmo and I prefer green tea.",
            attachments=[],
            emit=_emit,
        )
        await queue.flush()

        types = [env.type for env in emitted]
        assert "chat_start" in types
        assert "chat_token" in types
        assert "audio_chunk" in types
        assert "chat_end" in types
        assert "emotion_sync" in types
        assert result.assistant_text == "Hello Ousmo! Matcha is ready."

        audio_frames = [
            AudioChunkPayload.model_validate(env.payload)
            for env in emitted
            if env.type == "audio_chunk"
        ]
        assert len(audio_frames) >= 2
        assert audio_frames[-1].is_final is True

        # Background memory extraction persisted fact into unified SQLite FTS5 store
        stored_mem = await memories.list_by_owner("desktop_owner")
        assert len(stored_mem) >= 1
    finally:
        await queue.stop()
        await db.close()


async def test_proactive_scheduler_delivers_due_reminders_once(tmp_paths: AppPaths) -> None:
    tmp_paths.ensure_directories()
    db = Database(tmp_paths.database_file)
    await db.connect()
    try:
        settings_store = SettingsStore(paths=tmp_paths, cipher=_StubCipher())
        await settings_store.load()
        await settings_store.patch(
            AppSettingsPatch(
                memory=MemorySettingsPatch(proactive_enabled=True, proactive_interval_seconds=10)
            )
        )
        reminders = ReminderRepository(db)
        await reminders.create(
            owner_sub="desktop_owner",
            text="Take a 5 minute stretch break",
            due_at=time.time() - 5.0,
        )

        delivered_events: list[RealtimeEnvelope] = []

        async def _broadcast(env: RealtimeEnvelope) -> None:
            delivered_events.append(env)

        scheduler = ProactiveScheduler(
            settings=settings_store,
            reminders=reminders,
            emotions=EmotionEngine(),
            broadcast=_broadcast,
        )
        count1 = await scheduler.tick_once()
        count2 = await scheduler.tick_once()
        assert count1 == 1
        assert count2 == 0
        assert len(delivered_events) == 1
        assert delivered_events[0].type == "chat_end"
        assert delivered_events[0].payload["proactive"] is True
    finally:
        await db.close()
