# Feature Specification: Streaming Brain, Unified Memory & Voice Pipeline (`002-brain-memory-voice`)

**Feature Branch**: `v3/renewal`  
**Created**: 2026-12-09  
**Status**: Approved for Implementation  
**Depends On**: `001-core-spine`

## User Stories

### User Story 1 - Unified Streaming Chat & Voice Pipeline (Priority: P1)
As a companion user, when I send a message, I want Aiko's response tokens to stream incrementally while natural sentences are automatically synthesized into audio chunks with lip-sync amplitude metadata on the same real-time connection, with immediate cancellation if I interrupt or disconnect.

- **Acceptance Criteria**:
  1. Streamed LLM tokens emit canonical `chat_start`, `chat_token`, and `chat_end` envelopes in order.
  2. When `voice.enabled` is true, completed sentences (with markdown code blocks stripped) are fed directly into `VoicePipeline`, emitting canonical `audio_chunk` envelopes containing `message_id`, `seq`, `mime_type`, `data_b64`, `amplitude` (`0.0..1.0`), and `is_final`.
  3. Cancelling a turn (`system.cancel_turn`) or disconnecting stops both LLM streaming and queued TTS synthesis immediately without leaking tasks.

### User Story 2 - Unified SQLite FTS5 Memory Engine (Priority: P1)
As a companion user, I want Aiko to remember facts and preferences across sessions in a single transactional SQLite store with fast full-text + recency/importance recall, and let me inspect or delete stored memories cleanly.

- **Acceptance Criteria**:
  1. Single `memories` table + `memories_fts` FTS5 index replaces all legacy overlapping memory stores.
  2. Memories are strictly scoped by `owner_sub`, deduplicated on normalized content, and ranked by hybrid BM25 relevance + importance + recency.
  3. Authenticated REST endpoints (`GET /api/memories`, `POST /api/memories`, `DELETE /api/memories/{memory_id}`) enforce ownership boundaries.

### User Story 3 - Prompt Composer & Proactive Reminder Delivery (Priority: P2)
As a companion user, I want Aiko's prompts to cleanly incorporate recalled memories, custom instructions (`memory.instructions`), and current `EmotionEngine` mood state, and deliver due reminders proactively when enabled.

- **Acceptance Criteria**:
  1. `PromptComposer` builds deterministic bounded message lists combining persona, active custom instructions, top recalled memories, current emotion snapshot, and recent session turns.
  2. Due reminders from `ReminderRepository` are delivered once (`mark_delivered`) via `ProactiveScheduler` and emitted as canonical `chat_end(proactive=True)` envelopes.

## Functional Requirements
- **FR-201**: Extend canonical `RealtimeEnvelope` (JSON Schema, Zod, Pydantic) with `audio_chunk` payload (`message_id`, `seq`, `mime_type`, `data_b64`, `amplitude`, `is_final`) maintaining 100% cross-language parity.
- **FR-202**: Implement `SentenceChunker` that buffers streamed tokens, strips fenced/inline code before speech, and yields clean spoken sentences on terminal punctuation and turn flush.
- **FR-203**: Implement `VoicePipeline` + `TtsBackend` protocol (`PocketTtsAdapter` optional runtime + deterministic test backend) computing normalized `0.0..1.0` RMS amplitude and supporting instant cancellation.
- **FR-204**: Implement `MemoryRepository` backed by SQLite WAL + FTS5 (`memories` + `memories_fts`) with hybrid BM25/importance/recency ranking and owner isolation.
- **FR-205**: Implement `BrainOrchestrator` wiring `PromptComposer`, `LlmProvider` protocol (Ollama/OpenAI-compatible + offline fallback), `SentenceChunker`, `VoicePipeline`, `MemoryRepository`, `EmotionEngine`, and `HitlGate`.
- **FR-206**: Wire `MemoryRepository`, `VoicePipeline`, `BrainOrchestrator`, and `ProactiveScheduler` into `AppContainer`, `WsSessionHub`, and `/api/memories` routes cleanly without module globals.
