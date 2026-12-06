"""core/cognition package
Cognitive architectures, persona dynamics, emotion simulation, and autonomous reasoning.
"""
from core.cognition.chat_engine import AikoBrain
from core.cognition.persona import get_persona_prompt, get_core_brain_prompt, detect_emotion
from core.cognition.emotion_engine import emotion_engine, EmotionEngine
from core.cognition.autonomous_agent import autonomous_agent, AutonomousAgent
from core.cognition.proactive import ProactiveAgent

__all__ = [
    "AikoBrain",
    "get_persona_prompt",
    "get_core_brain_prompt",
    "detect_emotion",
    "emotion_engine",
    "EmotionEngine",
    "autonomous_agent",
    "AutonomousAgent",
    "ProactiveAgent",
]
