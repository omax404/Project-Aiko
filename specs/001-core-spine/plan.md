# Implementation Plan: Core Spine, Configuration, Security, and Real-Time Sync

**Branch**: `v3/renewal` | **Date**: 2026-12-06 | **Spec**: [spec.md](file:///C:/Users/ousmo/.gemini/antigravity/scratch/Aiko-desktop/specs/001-core-spine/spec.md)
**Input**: Feature specification from `specs/001-core-spine/spec.md`

## Summary

Build Project Aiko v3's clean-slate **Core Spine**: shared canonical schemas (`packages/contracts/`), explicit dependency-injected `AppContainer` (`backend/src/aiko_hub/`), single OS-protected configuration & secrets service (`AppSettings`), strict privilege separation (Tauri IPC desktop owner vs non-admin browser tokens), connection-bound HITL approval gate with persistent SQLite audit/undo, non-blocking SQLite WAL storage + `asyncio.Queue` write-behind persistence, single-authority `EmotionEngine`, and typed WebSocket/REST APIs.

## Technical Context

**Language/Version**: Python `3.11–3.12` (managed by `uv`), TypeScript `5.8+` (`strict: true`, `noUncheckedIndexedAccess: true`)
**Primary Dependencies**: `aiohttp >= 3.11`, `pydantic >= 2.10`, `aiosqlite >= 0.20`, `cryptography >= 43.0`, `platformdirs >= 4.3`, `zod >= 3.24` / `4.x` (TS contract tests)
**Storage**: SQLite (`WAL` mode via `aiosqlite`) for sessions, messages, reminders, and HITL action audit log; atomic encrypted JSON for `settings.json`
**Testing**: `pytest` + `pytest-asyncio` + `pytest-cov` (`>=80%` core coverage), `vitest` + `tsc --noEmit`, `ruff`, `mypy`, `bandit`
**Target Platform**: Windows desktop primary (cross-platform Linux/macOS compatible)
**Project Type**: Modular backend service (`backend/`) + shared cross-language contract package (`packages/contracts/`)
**Performance Goals**: `< 2s` cold hub startup; zero blocking I/O on asyncio event loop; responsive control frames during active streaming turns
**Constraints**: Loopback-bound (`127.0.0.1`), zero live external network calls in tests, zero working-directory (`cwd`) path assumptions, zero swallowed exceptions
**Scale/Scope**: Single-owner desktop concurrency (`20+` simultaneous requests, `1,000+` stored messages per session without stalls)

## Constitution Check

*Pre-Design & Post-Design Gate Evaluation against [constitution.md](file:///C:/Users/ousmo/.gemini/antigravity/scratch/Aiko-desktop/.specify/memory/constitution.md) (`v2.0.0`):*

| Principle | Compliance Strategy | Status |
|---|---|---|
| I. Zero-Trust Security & HITL Gates | `local_token.txt` IPC-only admin; `GET /token` strictly `is_admin=False` + no proxy headers; WS auth in first frame (`5s`); connection+`args_hash`-bound HITL (`30s` fail-closed); SQLite audit log; sanitized error envelopes | PASS |
| II. Non-Blocking Asynchronous Core | `aiosqlite` WAL + `asyncio.Queue` write-behind worker; async `loop.getaddrinfo` SSRF guard off event loop; `asyncio.to_thread` for file hashing/DPAPI/sync ops | PASS |
| III. Unified State & Single Source of Truth | Single `AppSettings` in `<data_dir>/settings.json`; single SQLite store; single `EmotionEngine` owned by `AppContainer` | PASS |
| IV. Contract-First Typed Protocols | `packages/contracts/` holds canonical JSON Schemas + TS Zod schemas; Pydantic v2 mirrors validated by parity tests; `ToolRegistry` enforces 1:1 spec↔handler mapping | PASS |
| V. Explicit DI & Modular Isolation | `AppContainer` owns all services with deterministic `startup()` / `shutdown()`; zero module-level global singletons or `sys.meta_path` hacks; `PathResolver` uses `AIKO_DATA_DIR`/`platformdirs` | PASS |
| VI. Explicit Error Handling & Observability | Typed exception classes + correlation/session-tagged structured JSON logging; zero silent `except Exception: pass` | PASS |
| VII. Impeccable Design & 60fps UI Isolation | Backend emits canonical `emotion_sync` & `chat_*` frames only; UI surfaces built cleanly in Feature `003-desktop-ui` | PASS (Deferred to 003) |
| VIII. Asset & Supply-Chain Hygiene | `uv` lockfile + `package-lock.json`; zero large binaries committed to Git | PASS |

## Project Structure

### Documentation (this feature)

```text
specs/001-core-spine/
├── spec.md
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
├── checklists/
│   ├── requirements.md
│   └── security-and-contracts.md
└── contracts/
    ├── realtime-envelope.schema.json
    ├── settings.schema.json
    └── rest-api.json
```

### Source Code (repository root)

```text
packages/
└── contracts/
    ├── schemas/
    │   ├── realtime-envelope.schema.json
    │   ├── settings.schema.json
    │   └── rest-api.json
    └── ts/
        ├── package.json
        ├── tsconfig.json
        ├── vitest.config.ts
        ├── src/
        │   ├── index.ts
        │   ├── envelope.ts          # Canonical Zod schemas & TS types for WS frames
        │   ├── settings.ts          # Canonical Zod schema for AppSettings
        │   └── api.ts               # REST DTO schemas
        └── tests/
            └── contract-parity.test.ts

backend/
├── pyproject.toml                   # uv-managed Python 3.11+ project + ruff/mypy/pytest/bandit config
└── src/
    └── aiko_hub/
        ├── __init__.py
        ├── __main__.py              # CLI/daemon entrypoint (`python -m aiko_hub`)
        ├── container.py             # Explicit AppContainer DI + startup/shutdown lifecycle
        ├── paths.py                 # CWD-independent data/uploads/log path resolution
        ├── logging.py               # Structured JSON logger + token redaction filter
        ├── contracts/
        │   ├── __init__.py
        │   ├── settings.py          # Pydantic v2 AppSettings + mask/merge models
        │   ├── envelope.py          # Pydantic v2 RealtimeEnvelope & payload models
        │   └── api.py               # REST request/response DTOs
        ├── security/
        │   ├── __init__.py
        │   ├── secrets.py           # DPAPI (Windows) / Fernet (POSIX) + masking helpers
        │   ├── jwt_auth.py          # HS256 JWT mint/verify + aiohttp authz middlewares
        │   ├── injection.py         # Control-char/null stripping + prompt injection heuristics
        │   └── ssrf.py              # Async DNS SSRF guard + path containment + signed media URLs
        ├── config/
        │   ├── __init__.py
        │   └── store.py             # Atomic load/save/reload/redact preserving masked secrets
        ├── persistence/
        │   ├── __init__.py
        │   ├── database.py          # aiosqlite WAL pool + schema migrations
        │   ├── write_queue.py       # Bounded asyncio.Queue write-behind worker + drain
        │   └── repositories.py      # SessionRepository, MessageRepository, ReminderRepository, AuditRepository
        ├── emotion/
        │   ├── __init__.py
        │   └── engine.py            # Single authoritative Neuromodulator EmotionEngine
        ├── tools/
        │   ├── __init__.py
        │   ├── registry.py          # ToolSpec + 1:1 handler parity enforcement
        │   ├── hitl.py              # Connection+args_hash-bound approval gate + undo executor
        │   └── builtins.py          # Safe core reversible tools (set_clipboard / sandbox file ops)
        └── api/
            ├── __init__.py
            ├── server.py            # aiohttp Application builder, port scan (8000–8049), middlewares
            ├── routes_system.py     # /status, /health, /token, /api/emotions
            ├── routes_settings.py   # /api/settings, /api/settings/reload
            ├── routes_sessions.py   # /api/sessions*, /api/sessions/{id}/export, /api/reminders*
            ├── routes_media.py      # /api/uploads, /uploads/{filename}
            ├── routes_actions.py    # /api/actions/log, /api/actions/{id}/undo
            └── websocket.py         # /ws first-frame auth, per-session serialization, rate limit
└── tests/
    ├── conftest.py
    ├── unit/
    ├── contract/
    └── integration/
```

**Structure Decision**: Multi-package workspace (`packages/contracts/` + `backend/`, joined later by `desktop/` in `003-desktop-ui`) cleanly separates shared schema contracts from language runtimes and prevents circular imports or global singletons.

## Complexity Tracking

No Constitution Check violations. Zero complexity exceptions required.
