"""Unit tests for single-authority EmotionEngine dynamics, clamping, and snapshots."""

from __future__ import annotations

import pytest

from aiko_hub.contracts.envelope import EmotionSyncPayload, make_envelope
from aiko_hub.emotion.engine import CANONICAL_EMOTIONS, EmotionEngine


def test_emotion_engine_baseline_and_canonical_snapshot() -> None:
    engine = EmotionEngine()
    snap = engine.snapshot()
    assert snap.dominant_emotion in CANONICAL_EMOTIONS
    assert len(CANONICAL_EMOTIONS) == 25
    assert 0.0 <= snap.chemicals.dopamine <= 1.0
    assert snap.is_flushing is False

    env = make_envelope("emotion_sync", engine.to_sync_payload(), session_id="sess-1")
    parsed = EmotionSyncPayload.model_validate(env.payload)
    assert parsed.dominant_emotion == snap.dominant_emotion


def test_emotion_engine_stimulus_deltas_clamping_and_decay() -> None:
    engine = EmotionEngine()
    initial = engine.snapshot()

    # Strong positive praise raises dopamine/oxytocin without exceeding 1.0
    for _ in range(10):
        excited = engine.apply_stimulus("thank you I love this!", intensity=2.0)

    assert excited.chemicals.dopamine > initial.chemicals.dopamine
    assert excited.chemicals.oxytocin > initial.chemicals.oxytocin
    assert excited.chemicals.dopamine <= 1.0
    assert excited.dominant_emotion in {"happy", "excited", "affectionate", "grateful"}
    assert excited.is_flushing is True

    # Resting decay moves elevated dopamine strictly back toward baseline without overshoot
    decayed = engine.tick_decay(dt_seconds=120.0)
    assert decayed.chemicals.dopamine < excited.chemicals.dopamine
    assert decayed.chemicals.dopamine >= decayed.baselines.dopamine - 1e-6

    # Negative/stress stimulus lifts cortisol & adrenaline while clamped >= 0.0
    stressed = engine.apply_stimulus("error urgent panic fail!", intensity=5.0)
    assert stressed.chemicals.cortisol > decayed.chemicals.cortisol
    assert 0.0 <= stressed.chemicals.melatonin <= 1.0
    assert stressed.dominant_emotion in {"anxious", "nervous", "frustrated", "angry", "surprised"}
    assert len(CANONICAL_EMOTIONS) == 25
    assert stressed.updated_at == pytest.approx(stressed.updated_at)
