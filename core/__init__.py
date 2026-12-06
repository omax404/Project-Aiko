"""
Project Aiko — Core Backend Architecture
═════════════════════════════════════════
A modular, multimodal AI companion engine.

Subpackages:
- core.cognition: Brain, persona, emotional simulation, and autonomous reasoning.
- core.perception: Computer vision, ambient screen context, hearing, and voice synthesis.
- core.memory: Unified JSON memory, ChromaDB RAG, consolidator, and memory cards.
- core.automation: PC control, MCP bridge, desktop utilities, and startup supervision.
- core.security: Zero-trust policy enforcement, memory cipher, and injection guards.
- core.integrations: Spotify, Obsidian, Games, LaTeX, Email, Biometrics, and Star Office.
- core.api: REST routes, WebSockets, WebRTC, authentication, and broadcasting.
- core.infrastructure: LLM streaming, Tool executor, Context builders, and Media generators.
"""
import importlib
import importlib.abc
import importlib.util
import sys

# Map legacy top-level `core.<module>` names to their canonical domain subpackages
# so external scripts and mock.patch targets keep resolving to the exact same
# live module object without duplicating files at the core/ root.
_LEGACY_MODULE_ALIASES = {
    # Cognition
    "core.chat_engine": "core.cognition.chat_engine",
    "core.persona": "core.cognition.persona",
    "core.emotion_engine": "core.cognition.emotion_engine",
    "core.autonomous_agent": "core.cognition.autonomous_agent",
    "core.proactive": "core.cognition.proactive",
    # Perception
    "core.vision": "core.perception.vision",
    "core.vision_context": "core.perception.vision_context",
    "core.hearing": "core.perception.hearing",
    "core.voice": "core.perception.voice",
    "core.gifs": "core.perception.gifs",
    # Memory
    "core.unified_memory": "core.memory.unified_memory",
    "core.rag_memory": "core.memory.rag_memory",
    "core.memory_consolidator": "core.memory.memory_consolidator",
    "core.card_engine": "core.memory.card_engine",
    # Automation
    "core.pc_manager": "core.automation.pc_manager",
    "core.mcp_bridge": "core.automation.mcp_bridge",
    "core.startup_manager": "core.automation.startup_manager",
    "core.message_queue": "core.automation.message_queue",
    "core.orchestrator": "core.automation.orchestrator",
    # Integrations
    "core.spotify_bridge": "core.integrations.spotify_bridge",
    "core.obsidian_connector": "core.integrations.obsidian_connector",
    "core.game_bridge": "core.integrations.game_bridge",
    "core.latex_engine": "core.integrations.latex_engine",
    "core.email_engine": "core.integrations.email_engine",
    "core.biometrics": "core.integrations.biometrics",
    "core.sandbox_bridge": "core.integrations.sandbox_bridge",
}


class _LegacyAliasLoader(importlib.abc.Loader):
    def __init__(self, target_name: str):
        self.target_name = target_name

    def create_module(self, spec):
        target_mod = importlib.import_module(self.target_name)
        sys.modules[spec.name] = target_mod
        core_pkg = sys.modules.get("core")
        if core_pkg is not None:
            setattr(core_pkg, spec.name.split(".", 1)[1], target_mod)
        return target_mod

    def exec_module(self, module):
        # Module was already executed when importing self.target_name.
        return None


class _LegacyAliasFinder(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path, target=None):
        target_name = _LEGACY_MODULE_ALIASES.get(fullname)
        if not target_name:
            return None
        return importlib.util.spec_from_loader(
            fullname, _LegacyAliasLoader(target_name), is_package=False
        )


if not any(isinstance(f, _LegacyAliasFinder) for f in sys.meta_path):
    sys.meta_path.insert(0, _LegacyAliasFinder())


def __getattr__(name: str):
    alias = _LEGACY_MODULE_ALIASES.get(f"core.{name}")
    if alias:
        mod = importlib.import_module(alias)
        sys.modules[f"core.{name}"] = mod
        globals()[name] = mod
        return mod
    raise AttributeError(f"module 'core' has no attribute {name!r}")


# 1. Cognition
from core.cognition import (
    AikoBrain, get_persona_prompt, get_core_brain_prompt,
    detect_emotion, emotion_engine, EmotionEngine,
    autonomous_agent, AutonomousAgent, ProactiveAgent
)

# 2. Perception
from core.perception import (
    VisionEngine, vision_context_buffer, HearingEngine,
    VoiceEngine, search_gif, get_random_gif
)

# 3. Memory
from core.memory import (
    get_unified_memory, UnifiedMemoryManager, RAGMemorySystem,
    memory_consolidator, get_card_manager
)

# 4. Automation
from core.automation import (
    PCManager, pc_manager, mcp_bridge, startup_manager,
    MessageQueue, orchestrator
)

# 5. Security
from core.security import (
    policy_engine, SecurityManager, memory_cipher,
    MemoryCipher, detect_injection
)

# 6. Configuration & Logging
from core.config_manager import config
from core.structured_logger import system_logger

__version__ = "2.5.0"

__all__ = [
    # Cognition
    "AikoBrain", "get_persona_prompt", "get_core_brain_prompt",
    "detect_emotion", "emotion_engine", "EmotionEngine",
    "autonomous_agent", "AutonomousAgent", "ProactiveAgent",

    # Perception
    "VisionEngine", "vision_context_buffer", "HearingEngine",
    "VoiceEngine", "search_gif", "get_random_gif",

    # Memory
    "get_unified_memory", "UnifiedMemoryManager", "RAGMemorySystem",
    "memory_consolidator", "get_card_manager",

    # Automation
    "PCManager", "pc_manager", "mcp_bridge", "startup_manager",
    "MessageQueue", "orchestrator",

    # Security
    "policy_engine", "SecurityManager", "memory_cipher",
    "MemoryCipher", "detect_injection",

    # Config & Logging
    "config", "system_logger"
]
