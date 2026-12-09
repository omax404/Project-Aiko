"""Server-authoritative 6-axis neurochemical emotion dynamics and baseline decay."""

from __future__ import annotations

import asyncio
import contextlib
import math
import time

from pydantic import BaseModel, ConfigDict

from aiko_hub.contracts.envelope import ChemicalAxes, EmotionSyncPayload

CANONICAL_EMOTIONS: tuple[str, ...] = (
    "neutral",
    "happy",
    "excited",
    "affectionate",
    "curious",
    "calm",
    "relaxed",
    "focused",
    "playful",
    "proud",
    "grateful",
    "confident",
    "surprised",
    "thoughtful",
    "shy",
    "sleepy",
    "tired",
    "bored",
    "sad",
    "lonely",
    "anxious",
    "nervous",
    "frustrated",
    "angry",
    "embarrassed",
)

# Uniform table mapping lowercase keyword triggers to 6-axis neurochemical deltas.
_STIMULUS_RULES: tuple[tuple[tuple[str, ...], dict[str, float]], ...] = (
    (
        ("love", "adore", "hug", "cute", "miss you", "sweet"),
        {"oxytocin": 0.16, "dopamine": 0.10, "serotonin": 0.08, "cortisol": -0.05},
    ),
    (
        ("thank", "great", "awesome", "nice", "happy", "good job", "yay"),
        {"dopamine": 0.14, "serotonin": 0.09, "oxytocin": 0.06, "cortisol": -0.04},
    ),
    (
        ("haha", "lol", "funny", "joke", "play"),
        {"dopamine": 0.11, "adrenaline": 0.06, "oxytocin": 0.05},
    ),
    (
        ("why", "how", "wonder", "question", "interesting", "?"),
        {"dopamine": 0.06, "adrenaline": 0.03, "serotonin": 0.02},
    ),
    (
        ("sorry", "sad", "cry", "lonely", "hurt", "miss"),
        {"cortisol": 0.08, "serotonin": -0.08, "dopamine": -0.05, "oxytocin": 0.04},
    ),
    (
        ("error", "fail", "panic", "urgent", "angry", "hate", "broken", "stop"),
        {"cortisol": 0.16, "adrenaline": 0.15, "serotonin": -0.08, "dopamine": -0.04},
    ),
    (
        ("tired", "sleep", "night", "rest", "calm", "quiet"),
        {"melatonin": 0.14, "serotonin": 0.05, "adrenaline": -0.06, "cortisol": -0.04},
    ),
)

_DEFAULT_BASELINES = {
    "dopamine": 0.50,
    "serotonin": 0.55,
    "cortisol": 0.20,
    "adrenaline": 0.15,
    "oxytocin": 0.40,
    "melatonin": 0.15,
}


class EmotionSnapshot(BaseModel):
    """Immutable server-authoritative emotional state snapshot."""

    model_config = ConfigDict(extra="forbid")

    chemicals: ChemicalAxes
    baselines: ChemicalAxes
    dominant_emotion: str
    is_flushing: bool
    updated_at: float


def _clamp(value: float) -> float:
    return max(0.0, min(1.0, round(value, 6)))


def _classify_emotion(chem: dict[str, float]) -> tuple[str, bool]:
    dop = chem["dopamine"]
    ser = chem["serotonin"]
    cor = chem["cortisol"]
    adr = chem["adrenaline"]
    oxy = chem["oxytocin"]
    mel = chem["melatonin"]

    flushing = (oxy >= 0.65 and dop >= 0.62) or adr >= 0.58 or cor >= 0.58

    if cor >= 0.55 and adr >= 0.45:
        return ("angry" if cor >= 0.72 and oxy < 0.35 else "anxious"), flushing
    if cor >= 0.45:
        return ("frustrated" if adr >= 0.30 else "sad"), flushing
    if adr >= 0.55 and dop >= 0.55:
        return "excited", True
    if mel >= 0.55:
        return ("sleepy" if mel >= 0.70 else "tired"), False
    if oxy >= 0.65 and dop >= 0.55:
        return ("affectionate" if oxy >= 0.72 else "grateful"), flushing
    if dop >= 0.68 and ser >= 0.60:
        return "happy", flushing
    if dop >= 0.62 and adr >= 0.30:
        return "playful", flushing
    if dop >= 0.58 and cor < 0.25:
        return "curious", False
    if ser >= 0.68 and adr < 0.25:
        return "calm", False
    if cor >= 0.32 and ser < 0.48:
        return "nervous", flushing
    return "neutral", False


class EmotionEngine:
    """Single authoritative backend mood state engine with baseline decay."""

    def __init__(self) -> None:
        self._baselines = dict(_DEFAULT_BASELINES)
        self._chemicals = dict(_DEFAULT_BASELINES)
        self._dominant_emotion, self._is_flushing = _classify_emotion(self._chemicals)
        self._updated_at = time.time()
        self._decay_task: asyncio.Task[None] | None = None

    def snapshot(self) -> EmotionSnapshot:
        """Return an immutable snapshot of current chemicals, baselines, and label."""
        return EmotionSnapshot(
            chemicals=ChemicalAxes(**self._chemicals),
            baselines=ChemicalAxes(**self._baselines),
            dominant_emotion=self._dominant_emotion,
            is_flushing=self._is_flushing,
            updated_at=self._updated_at,
        )

    def to_sync_payload(self) -> EmotionSyncPayload:
        """Convert current snapshot into canonical WS EmotionSyncPayload."""
        snap = self.snapshot()
        return EmotionSyncPayload(
            chemicals=snap.chemicals,
            baselines=snap.baselines,
            dominant_emotion=snap.dominant_emotion,
            is_flushing=snap.is_flushing,
        )

    def apply_stimulus(self, text: str, *, intensity: float = 1.0) -> EmotionSnapshot:
        """Update chemical axes based on semantic stimulus cues and recalculate mood."""
        lowered = text.lower()
        scale = max(0.1, min(intensity, 5.0))
        accum: dict[str, float] = dict.fromkeys(self._chemicals, 0.0)
        matched = False

        for keywords, deltas in _STIMULUS_RULES:
            if any(kw in lowered for kw in keywords):
                matched = True
                for axis, delta in deltas.items():
                    accum[axis] += delta * scale

        if not matched:
            # Mild engagement bump for normal dialogue turns
            accum["dopamine"] += 0.02 * scale

        for axis, delta in accum.items():
            self._chemicals[axis] = _clamp(self._chemicals[axis] + delta)

        self._dominant_emotion, self._is_flushing = _classify_emotion(self._chemicals)
        self._updated_at = time.time()
        return self.snapshot()

    def tick_decay(self, dt_seconds: float, *, rate: float = 0.015) -> EmotionSnapshot:
        """Exponentially decay all chemical axes back toward resting baselines."""
        if dt_seconds <= 0:
            return self.snapshot()
        factor = 1.0 - math.exp(-rate * dt_seconds)
        for axis, current in self._chemicals.items():
            base = self._baselines[axis]
            self._chemicals[axis] = _clamp(current + (base - current) * factor)
        self._dominant_emotion, self._is_flushing = _classify_emotion(self._chemicals)
        self._updated_at = time.time()
        return self.snapshot()

    def start_decay_loop(self, interval_seconds: float = 5.0) -> None:
        """Start background baseline decay loop if not already running."""
        if self._decay_task is not None and not self._decay_task.done():
            return
        self._decay_task = asyncio.create_task(
            self._decay_worker(interval_seconds),
            name="aiko:emotion_decay",
        )

    async def stop_decay_loop(self) -> None:
        """Cancel background baseline decay loop cleanly on shutdown."""
        task = self._decay_task
        self._decay_task = None
        if task is None or task.done():
            return
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task

    async def _decay_worker(self, interval_seconds: float) -> None:
        try:
            while True:
                await asyncio.sleep(interval_seconds)
                self.tick_decay(dt_seconds=interval_seconds)
        except asyncio.CancelledError:
            raise
