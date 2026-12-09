"""Explicit Dependency Injection container wiring the Aiko Core Spine without globals."""

from __future__ import annotations

import os
import tempfile
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from pathlib import Path

from aiko_hub.brain.orchestrator import BrainOrchestrator
from aiko_hub.brain.proactive import ProactiveScheduler
from aiko_hub.brain.providers import LlmProvider
from aiko_hub.config.store import SettingsStore
from aiko_hub.emotion.engine import EmotionEngine
from aiko_hub.memory.store import MemoryStore
from aiko_hub.paths import AppPaths
from aiko_hub.persistence.database import Database
from aiko_hub.persistence.repositories import (
    AuditRepository,
    MessageRepository,
    ReminderRepository,
    SessionRepository,
)
from aiko_hub.persistence.write_queue import WriteQueue
from aiko_hub.security.jwt_auth import JwtAuthManager
from aiko_hub.security.secrets import OsSecretCipher, SecretCipher
from aiko_hub.tools.builtins import ClipboardBackend, register_builtin_tools
from aiko_hub.tools.hitl import DEFAULT_HITL_TIMEOUT_SECONDS, HitlGate
from aiko_hub.tools.registry import ToolRegistry
from aiko_hub.voice.pipeline import TtsBackend, VoicePipeline


def _atomic_write_text_0600(target: Path, content: str) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{target.name}.", dir=target.parent)
    try:
        os.chmod(tmp_name, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_name, target)
    except Exception:
        Path(tmp_name).unlink(missing_ok=True)
        raise


@dataclass(slots=True)
class AppContainer:
    """Lifecycle-managed dependency container owning all stateful subsystems."""

    paths: AppPaths
    cipher: SecretCipher
    auth: JwtAuthManager
    settings: SettingsStore
    db: Database
    write_queue: WriteQueue
    audit_repo: AuditRepository
    sessions: SessionRepository
    messages: MessageRepository
    reminders: ReminderRepository
    tools: ToolRegistry
    hitl: HitlGate
    emotions: EmotionEngine
    memories: MemoryStore
    voice: VoicePipeline
    brain: BrainOrchestrator
    proactive: ProactiveScheduler
    hub_port: int = 8000
    _shutdown_hooks: list[Callable[[], Awaitable[None]]] = field(default_factory=list)
    _owner_token_written: bool = False

    @classmethod
    def create(
        cls,
        *,
        paths: AppPaths | None = None,
        cipher: SecretCipher | None = None,
        clipboard: ClipboardBackend | None = None,
        llm_provider: LlmProvider | None = None,
        tts_backend: TtsBackend | None = None,
        hitl_timeout_seconds: float = DEFAULT_HITL_TIMEOUT_SECONDS,
        hub_port: int = 8000,
    ) -> AppContainer:
        """Assemble all core spine dependencies explicitly with zero global singletons."""
        resolved_paths = paths or AppPaths.resolve()
        secret_cipher = cipher or OsSecretCipher(resolved_paths.fernet_key_file)
        auth = JwtAuthManager()
        settings = SettingsStore(paths=resolved_paths, cipher=secret_cipher)
        db = Database(resolved_paths.database_file)
        write_queue = WriteQueue(maxsize=1024)
        audit_repo = AuditRepository(db)
        sessions = SessionRepository(db)
        messages = MessageRepository(db)
        reminders = ReminderRepository(db)

        tools = ToolRegistry()
        register_builtin_tools(tools, paths=resolved_paths, clipboard=clipboard)
        tools.verify_parity()

        hitl = HitlGate(
            registry=tools,
            audit_repo=audit_repo,
            timeout_seconds=hitl_timeout_seconds,
        )
        emotions = EmotionEngine()
        memories = MemoryStore(db)
        voice = VoicePipeline(backend=tts_backend)
        brain = BrainOrchestrator(
            settings=settings,
            messages=messages,
            memories=memories,
            emotions=emotions,
            voice=voice,
            hitl=hitl,
            write_queue=write_queue,
            provider=llm_provider,
        )
        proactive = ProactiveScheduler(
            settings=settings,
            reminders=reminders,
            emotions=emotions,
        )
        return cls(
            paths=resolved_paths,
            cipher=secret_cipher,
            auth=auth,
            settings=settings,
            db=db,
            write_queue=write_queue,
            audit_repo=audit_repo,
            sessions=sessions,
            messages=messages,
            reminders=reminders,
            tools=tools,
            hitl=hitl,
            emotions=emotions,
            memories=memories,
            voice=voice,
            brain=brain,
            proactive=proactive,
            hub_port=hub_port,
        )

    def add_shutdown_hook(self, hook: Callable[[], Awaitable[None]]) -> None:
        """Register an async cleanup hook run prior to queue flush and DB close."""
        self._shutdown_hooks.append(hook)

    async def startup(self) -> None:
        """Initialize filesystem paths, WAL pool, settings, local admin token, and loops."""
        self.paths.ensure_directories()
        await self.db.connect()
        await self.settings.load()
        self.tools.verify_parity()
        self.write_queue.start()

        owner_token = self.auth.mint_desktop_owner_token()
        _atomic_write_text_0600(self.paths.local_token_file, owner_token)
        self._owner_token_written = True
        self.emotions.start_decay_loop()
        self.proactive.start()

    async def shutdown(self) -> None:
        """Cancel background loops, notify hooks, drain write queue, and close DB."""
        await self.proactive.stop()
        await self.emotions.stop_decay_loop()
        for hook in list(self._shutdown_hooks):
            await hook()
        self._shutdown_hooks.clear()

        await self.write_queue.stop()
        if self._owner_token_written:
            self.paths.local_token_file.unlink(missing_ok=True)
            self._owner_token_written = False
        self.paths.port_file.unlink(missing_ok=True)
        await self.db.close()
