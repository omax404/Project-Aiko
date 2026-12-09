# Tasks: Streaming Brain, Unified Memory & Voice Pipeline (`002-brain-memory-voice`)

- [x] T201 Extend `realtime-envelope.schema.json`, `rest-api.json`, TS Zod (`envelope.ts`, `api.ts`), and Python Pydantic (`envelope.py`, `api.py`) with `audio_chunk` and `/api/memories` DTOs + parity tests
- [x] T202 [P] Write unit tests for `MemoryStore` (SQLite FTS5 hybrid recall, deduplication, owner isolation, fact extraction) in `backend/tests/unit/test_memory_store.py`
- [x] T203 [P] Write unit tests for `SentenceChunker`, `compute_pcm16_amplitude`, and `VoicePipeline` cancellation in `backend/tests/unit/test_voice_pipeline.py`
- [x] T204 [P] Write unit tests for `PromptComposer`, `BrainOrchestrator` (token streaming + sentence-to-TTS wiring + HITL tool call + cancellation), and `ProactiveScheduler` in `backend/tests/unit/test_brain_orchestrator.py`
- [x] T205 Implement SQLite WAL + FTS5 `memories` schema in `database.py` and `MemoryStore` in `backend/src/aiko_hub/memory/store.py`
- [x] T206 Implement `SentenceChunker` and `VoicePipeline` (`PocketTtsAdapter` + `SyntheticTtsBackend`) in `backend/src/aiko_hub/voice/`
- [x] T207 Implement `LlmProvider`, `PromptComposer`, `BrainOrchestrator`, and `ProactiveScheduler` in `backend/src/aiko_hub/brain/`
- [x] T208 Wire `MemoryStore`, `VoicePipeline`, `BrainOrchestrator`, `ProactiveScheduler`, `routes_memories.py`, and `WsSessionHub` into `AppContainer` and `server.py`
- [x] T209 Run TS contract tests, `ruff`, `bandit`, and full sandbox `pytest` verification and commit `002-brain-memory-voice`
