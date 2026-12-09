# Tasks: Core Spine, Configuration, Security, and Real-Time Sync

**Input**: Design documents from `specs/001-core-spine/`
**Prerequisites**: [plan.md](file:///C:/Users/ousmo/.gemini/antigravity/scratch/Aiko-desktop/specs/001-core-spine/plan.md), [spec.md](file:///C:/Users/ousmo/.gemini/antigravity/scratch/Aiko-desktop/specs/001-core-spine/spec.md), [research.md](file:///C:/Users/ousmo/.gemini/antigravity/scratch/Aiko-desktop/specs/001-core-spine/research.md), [data-model.md](file:///C:/Users/ousmo/.gemini/antigravity/scratch/Aiko-desktop/specs/001-core-spine/data-model.md), `contracts/`

**Tests**: Required by Constitution v2.0.0 Verification Discipline (`>=80%` core coverage, TDD tests written before or alongside each user story, zero live network calls).

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies)
- **[Story]**: User story label (`[US1]`, `[US2]`, `[US3]`, `[US4]`)

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Initialize clean `packages/contracts/` and `backend/` `uv` workspace scaffolding with strict static gates.

- [x] T001 Create canonical JSON Schema copies under `packages/contracts/schemas/realtime-envelope.schema.json`, `packages/contracts/schemas/settings.schema.json`, and `packages/contracts/schemas/rest-api.json`
- [x] T002 [P] Initialize TypeScript/Zod contracts package (`packages/contracts/ts/package.json`, `packages/contracts/ts/tsconfig.json`, `packages/contracts/ts/vitest.config.ts`)
- [x] T003 [P] Initialize Python `uv` backend project (`backend/pyproject.toml` with Python `3.11–3.12`, `aiohttp`, `pydantic`, `aiosqlite`, `cryptography`, `platformdirs`, plus dev `pytest`, `pytest-asyncio`, `pytest-cov`, `ruff`, `mypy`, `bandit`)
- [x] T004 [P] Configure Python package skeleton (`backend/src/aiko_hub/__init__.py`, `backend/tests/conftest.py`, `backend/src/aiko_hub/py.typed`)

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Core contracts, path resolution, logging, database pool, and DI container required before all user stories.

**⚠️ CRITICAL**: No user story implementation begins until this phase is complete.

- [x] T005 Implement CWD-independent `PathResolver` (`AIKO_DATA_DIR` or `platformdirs`) in `backend/src/aiko_hub/paths.py`
- [x] T006 [P] Implement structured JSON logger with `token=` / Bearer redaction filter in `backend/src/aiko_hub/logging.py`
- [x] T007 [P] Implement TypeScript/Zod schemas in `packages/contracts/ts/src/envelope.ts`, `packages/contracts/ts/src/settings.ts`, `packages/contracts/ts/src/api.ts`, and `packages/contracts/ts/src/index.ts`
- [x] T008 [P] Implement Pydantic v2 contract models in `backend/src/aiko_hub/contracts/settings.py`, `backend/src/aiko_hub/contracts/envelope.py`, and `backend/src/aiko_hub/contracts/api.py`
- [x] T009 Implement SQLite WAL pool and DDL schema bootstrap (`sessions`, `messages`, `reminders`, `action_audit_log`) in `backend/src/aiko_hub/persistence/database.py`
- [x] T010 Implement bounded `asyncio.Queue` write-behind persistence worker with clean drain on shutdown in `backend/src/aiko_hub/persistence/write_queue.py`
- [x] T011 Write cross-language contract parity tests in `packages/contracts/ts/tests/contract-parity.test.ts` and `backend/tests/contract/test_schemas_parity.py`

**Checkpoint**: Canonical contracts, path resolver, structured logging, and SQLite WAL + write queue ready.

---

## Phase 3: User Story 1 - Secure Desktop Session & Zero-Friction Configuration (Priority: P1) 🎯 MVP

**Goal**: Single OS-encrypted `AppSettings` store, strict privilege separation (`desktop_owner` IPC-only admin vs `browser` non-admin), async SSRF + upload containment, and sanitized error handling.

**Independent Test**: Boot `AppContainer` from outside repo root; verify `settings.json` creation, DPAPI/Fernet secret encryption & mask preservation, `/token` returning `is_admin=false`, admin route `403` rejection for browser tokens, SSRF private-IP block, and sanitized 500 error responses.

### Tests for User Story 1

- [x] T012 [P] [US1] Write unit tests for DPAPI/Fernet secret encryption, `<4char>...***` masking, and mask-preservation merge in `backend/tests/unit/test_secrets_and_config.py`
- [x] T013 [P] [US1] Write unit tests for HS256 JWT verification (`alg` rejection, signature-before-exp, IPC-only admin vs non-admin `/token`, proxy header rejection) in `backend/tests/unit/test_jwt_auth.py`
- [x] T014 [P] [US1] Write unit tests for async SSRF IP filtering, upload path-traversal containment, signed media URLs, and injection/control-char sanitization in `backend/tests/unit/test_security_boundaries.py`

### Implementation for User Story 1

- [ ] T015 [P] [US1] Implement Windows DPAPI / POSIX Fernet encryption and exact mask detection (`^.{0,4}\.\.\.\*\*\*$`) in `backend/src/aiko_hub/security/secrets.py`
- [ ] T016 [P] [US1] Implement `HS256` JWT mint/verify, signed media URL helpers, and `aiohttp` auth/admin middlewares in `backend/src/aiko_hub/security/jwt_auth.py`
- [x] T017 [P] [US1] Implement async `loop.getaddrinfo` SSRF guard, upload path containment, and prompt-injection/control-char sanitizer in `backend/src/aiko_hub/security/ssrf.py` and `backend/src/aiko_hub/security/injection.py`
- [x] T018 [US1] Implement atomic `SettingsStore` (`load`, `get_redacted`, `patch`, `reload`) with HTTPS URL enforcement in `backend/src/aiko_hub/config/store.py` (depends on T015, T017)
- [ ] T019 [US1] Implement `/status`, `/health`, `/token` (non-admin only), `/api/settings` (`GET`/`PATCH`), `/api/settings/reload`, and `/api/uploads` + `/uploads/{filename}` in `backend/src/aiko_hub/api/routes_system.py`, `backend/src/aiko_hub/api/routes_settings.py`, and `backend/src/aiko_hub/api/routes_media.py`

**Checkpoint**: User Story 1 configuration, secret vault, and zero-trust auth boundaries verified independently.

---

## Phase 4: User Story 2 - Connection-Bound Human-in-the-Loop Safety Gate & Audit Log (Priority: P1) 🎯 MVP

**Goal**: 1:1 `ToolRegistry`, connection+`args_hash`-bound HITL confirmation gate with 30s timeout and zero admin bypass, persistent SQLite audit log, and reversible undo.

**Independent Test**: Trigger sensitive tool call from `WS_A`, confirm `WS_B` cannot approve it, verify denial/timeout fails closed, confirm audit row survives restart, and verify undo restores pre-state.

### Tests for User Story 2

- [x] T020 [P] [US2] Write unit tests for `ToolRegistry` 1:1 schema-to-handler parity and built-in reversible tools in `backend/tests/unit/test_tool_registry.py`
- [ ] T021 [P] [US2] Write unit & integration tests for connection-bound HITL approval, cross-connection hijack rejection, 30s fail-closed timeout, persistent SQLite audit log, and undo execution in `backend/tests/integration/test_hitl_and_audit.py`

### Implementation for User Story 2

- [x] T022 [P] [US2] Implement `AuditRepository` (persistent HITL records + undo state transitions) in `backend/src/aiko_hub/persistence/repositories.py`
- [x] T023 [US2] Implement `ToolSpec`, `ToolRegistry` parity validator, and built-in reversible sample tools (`write_sandbox_note`, `set_clipboard`) in `backend/src/aiko_hub/tools/registry.py` and `backend/src/aiko_hub/tools/builtins.py`
- [x] T024 [US2] Implement connection-bound `HitlGate` (`ContextVar`, `args_hash`, 30s timeout, zero admin bypass, undo runner) in `backend/src/aiko_hub/tools/hitl.py` (depends on T022, T023)
- [ ] T025 [US2] Implement `/api/actions/log` and `/api/actions/{action_id}/undo` routes in `backend/src/aiko_hub/api/routes_actions.py`

**Checkpoint**: Both P1 MVP stories (US1 + US2) deliver an independently testable, secure core spine.

---

## Phase 5: User Story 3 - Reliable Sessions, Conversations, & Non-Blocking Memory (Priority: P2)

**Goal**: Transactional session CRUD, auto-session creation when `session_id` is omitted, ordered message persistence, reminder scheduling storage, and queued non-blocking writes.

**Independent Test**: Exercise session create/rename/pin/delete/messages endpoints under 20+ concurrent requests and verify full ordering and persistence across container restarts.

### Tests for User Story 3

- [x] T026 [P] [US3] Write unit tests for `SessionRepository`, `MessageRepository`, `ReminderRepository`, and `WriteQueue` backpressure/drain in `backend/tests/unit/test_persistence_repositories.py`
- [x] T027 [P] [US3] Write concurrent session & history integration tests (20+ concurrent ops, 1,000+ message scalability check) in `backend/tests/integration/test_sessions_concurrency.py`

### Implementation for User Story 3

- [x] T028 [US3] Implement `SessionRepository`, `MessageRepository`, and `ReminderRepository` in `backend/src/aiko_hub/persistence/repositories.py`
- [ ] T029 [US3] Implement `/api/sessions`, `/api/sessions/{session_id}`, `/api/sessions/{session_id}/messages`, `/api/sessions/{session_id}/export`, `/api/reminders`, and `/api/reminders/{reminder_id}` routes in `backend/src/aiko_hub/api/routes_sessions.py`

**Checkpoint**: Durable session & message persistence works cleanly across restarts and concurrent access.

---

## Phase 6: User Story 4 - Real-Time Event Streaming & Single-Authority Emotional State (Priority: P2)

**Goal**: Explicit `AppContainer`, single authoritative `EmotionEngine`, `/ws` first-frame auth (`5s`), canonical `RealtimeEnvelope` emission, per-session serialization, rate limiting (`5/2s`), and deterministic port scanning (`8000–8049`).

**Independent Test**: Connect authenticated `/ws` client, send concurrent `chat`/`branch` + `ping`/`tool_response` frames, verify sequential turn execution, canonical envelope structure, `emotion_sync` broadcasts, disconnect unwinding, and dynamic port binding.

### Tests for User Story 4

- [x] T030 [P] [US4] Write unit tests for `EmotionEngine` decay, stimulus deltas, and snapshot bounds in `backend/tests/unit/test_emotion_engine.py`
- [ ] T031 [P] [US4] Write WebSocket integration tests (5s auth handshake, query-token rejection, canonical envelope validation, per-session serialization, 5/2s rate limit, disconnect cancellation, dynamic port binding) in `backend/tests/integration/test_websocket_and_hub.py`

### Implementation for User Story 4

- [x] T032 [P] [US4] Implement single authoritative `EmotionEngine` in `backend/src/aiko_hub/emotion/engine.py`
- [ ] T033 [US4] Implement `AppContainer`, explicit lifecycle (`startup`/`shutdown`), and `/api/emotions` endpoint in `backend/src/aiko_hub/container.py` and `backend/src/aiko_hub/api/routes_system.py`
- [ ] T034 [US4] Implement `/ws` handler (first-frame auth, `5/2s` sliding window rate limit, per-session turn lock, `ContextVar` HITL binding, clean disconnect cancel) in `backend/src/aiko_hub/api/websocket.py`
- [ ] T035 [US4] Implement `aiohttp` application assembly, CORS/global-exception/rate-limit middlewares, atomic `port.json` writer (`8000–8049`), and `python -m aiko_hub` CLI entrypoint in `backend/src/aiko_hub/api/server.py` and `backend/src/aiko_hub/__main__.py`

**Checkpoint**: Complete Core Spine (`001-core-spine`) functional end-to-end across all four user stories.

---

## Phase 7: Polish & Cross-Cutting Concerns

**Purpose**: Verify full quality gates, coverage (`>=80%`), CI workflow update, and quickstart validation.

- [x] T036 [P] Update `.github/workflows/ci.yml` to run `uv` Python lint (`ruff check` full rules + `ruff format --check`), `mypy`, `pytest --cov-fail-under=80`, `bandit -r src -lll`, and `packages/contracts/ts` Vitest + `tsc --noEmit`
- [ ] T037 Run full `specs/001-core-spine/quickstart.md` validation (CWD-independent boot, privilege boundary tests, HITL tests, coverage/lint/type gates) and verify zero gaps

---

## Dependencies & Execution Order

- **Setup (Phase 1)** -> **Foundational (Phase 2)** -> **US1 & US2 (Phases 3–4, P1 MVP)** -> **US3 & US4 (Phases 5–6, P2)** -> **Polish (Phase 7)**.
- Within each User Story: write tests first (`[P]`), verify they fail, implement models/stores, implement services/gates, wire API/WS routes, verify story passes independently.
- Parallel opportunities: `T002`/`T003`/`T004` in Setup; `T006`/`T007`/`T008` in Foundational; `T012`/`T013`/`T014` and `T015`/`T016`/`T017` in US1; `T020`/`T021` in US2; `T026`/`T027` in US3; `T030`/`T031` in US4.
