# Implementation Plan: Streaming Brain, Unified Memory & Voice Pipeline (`002-brain-memory-voice`)

## Architecture & Module Layout

1. **Contract Extension (`packages/contracts/` + `backend/src/aiko_hub/contracts/`)**
   - Add `audio_chunk` to `EnvelopeType` and `AudioChunkPayload` across:
     - `packages/contracts/schemas/realtime-envelope.schema.json`
     - `packages/contracts/ts/src/envelope.ts`
     - `backend/src/aiko_hub/contracts/envelope.py`
   - Add `MemoryRecord`, `MemoryCreateRequest` to `backend/src/aiko_hub/contracts/api.py` and `packages/contracts/ts/src/api.ts`, and `/api/memories` paths to `packages/contracts/schemas/rest-api.json`.

2. **Unified Memory (`backend/src/aiko_hub/persistence/database.py` + `backend/src/aiko_hub/memory/store.py`)**
   - Add `memories` table + `memories_fts` FTS5 virtual table + sync triggers in `Database.connect()`.
   - Implement `MemoryStore` with `remember()`, `recall()`, `list_by_owner()`, `delete()`, and lightweight heuristic fact extraction (`extract_candidate_facts()`).

3. **Voice Pipeline (`backend/src/aiko_hub/voice/`)**
   - `chunker.py`: `SentenceChunker` (incremental token -> spoken sentence splitter with markdown/code stripping).
   - `pipeline.py`: `AudioFrame`, `TtsBackend` protocol, `compute_pcm16_amplitude()`, `PocketTtsAdapter`, `SyntheticTtsBackend` (offline deterministic PCM), and `VoicePipeline` streaming `AudioChunkPayload` envelopes.

4. **Brain Orchestrator & Proactive Scheduler (`backend/src/aiko_hub/brain/`)**
   - `providers.py`: `LlmChunk`, `LlmProvider` protocol, `EchoFallbackProvider`, `HttpLlmProvider` (Ollama/OpenAI-compatible SSE/NDJSON using `aiohttp` lazily).
   - `prompt.py`: `PromptComposer` combining persona, custom instructions, emotion mood, recalled memories, and bounded history.
   - `orchestrator.py`: `BrainOrchestrator` streaming tokens -> `chat_token` -> `SentenceChunker` -> `VoicePipeline` -> `audio_chunk` -> `chat_end` -> `emotion_sync` + queued memory extraction via `WriteQueue`.
   - `proactive.py`: `ProactiveScheduler` checking due reminders from `ReminderRepository` and firing callback envelopes safely.

5. **Container, API & WebSocket Wiring**
   - Expose `memories`, `voice`, `brain`, `proactive` on `AppContainer` (`startup()`/`shutdown()` lifecycle).
   - Add `backend/src/aiko_hub/api/routes_memories.py` (`/api/memories`, `/api/memories/{memory_id}`).
   - Replace placeholder echo in `WsSessionHub._run_chat_turn` with `container.brain.run_turn(...)`.
