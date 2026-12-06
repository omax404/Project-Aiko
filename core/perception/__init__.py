"""core/perception package
Multimodal perception: Computer vision, ambient screen context, speech recognition (STT), and voice synthesis (TTS).
"""
from core.perception.vision import VisionEngine
from core.perception.vision_context import vision_context_buffer
from core.perception.hearing import HearingEngine
from core.perception.voice import VoiceEngine
from core.perception.gifs import search_gif, get_random_gif

__all__ = [
    "VisionEngine",
    "vision_context_buffer",
    "HearingEngine",
    "VoiceEngine",
    "search_gif",
    "get_random_gif",
]
