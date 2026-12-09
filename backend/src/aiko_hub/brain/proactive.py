"""Proactive companion reminder scheduler emitting canonical envelopes safely."""

from __future__ import annotations

import asyncio
import contextlib
import time
import uuid
from collections.abc import Awaitable, Callable

from aiko_hub.config.store import SettingsStore
from aiko_hub.contracts.envelope import ChatEndPayload, RealtimeEnvelope, make_envelope
from aiko_hub.emotion.engine import EmotionEngine
from aiko_hub.persistence.repositories import ReminderRepository

BroadcastFn = Callable[[RealtimeEnvelope], Awaitable[None]]


class ProactiveScheduler:
    """Periodically delivers due reminders when proactive mode is enabled."""

    def __init__(
        self,
        *,
        settings: SettingsStore,
        reminders: ReminderRepository,
        emotions: EmotionEngine,
        broadcast: BroadcastFn | None = None,
    ) -> None:
        self._settings = settings
        self._reminders = reminders
        self._emotions = emotions
        self._broadcast = broadcast
        self._task: asyncio.Task[None] | None = None

    def set_broadcast(self, broadcast: BroadcastFn) -> None:
        """Bind a live WebSocket hub broadcaster cleanly without circular construction."""
        self._broadcast = broadcast

    async def tick_once(self) -> int:
        """Deliver all currently due reminders once and return delivered count."""
        cfg = self._settings.get_redacted().memory
        if not cfg.proactive_enabled or self._broadcast is None:
            return 0

        due = await self._reminders.list_due(time.time())
        delivered = 0
        mood = self._emotions.snapshot().dominant_emotion
        for rem in due:
            marked = await self._reminders.mark_delivered(rem.id)
            if not marked:
                continue
            env = make_envelope(
                "chat_end",
                ChatEndPayload(
                    message_id=uuid.uuid4().hex,
                    role="assistant",
                    text=f"Reminder: {rem.text}",
                    emotion=mood,
                    proactive=True,
                ),
                session_id=rem.session_id,
            )
            await self._broadcast(env)
            delivered += 1
        return delivered

    def start(self) -> None:
        """Start background proactive tick loop cleanly."""
        if self._task is not None and not self._task.done():
            return
        self._task = asyncio.create_task(self._loop(), name="aiko:proactive_scheduler")

    async def stop(self) -> None:
        """Cancel background proactive tick loop cleanly."""
        task = self._task
        self._task = None
        if task is None or task.done():
            return
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task

    async def _loop(self) -> None:
        try:
            while True:
                interval = max(10, self._settings.get_redacted().memory.proactive_interval_seconds)
                await asyncio.sleep(float(interval))
                await self.tick_once()
        except asyncio.CancelledError:
            raise
