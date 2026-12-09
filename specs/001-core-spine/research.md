# Research & Technical Decisions: Core Spine (`001-core-spine`)

**Date**: 2026-12-06 | **Feature**: [spec.md](file:///C:/Users/ousmo/.gemini/antigravity/scratch/Aiko-desktop/specs/001-core-spine/spec.md) | **Branch**: `v3/renewal`

## 1. Backend HTTP & Real-Time Server Framework

- **Decision**: `aiohttp >= 3.11` with `pydantic >= 2.10`.
- **Rationale**: Provides native `asyncio` HTTP routes, middleware pipeline, and WebSocket support inside a single lightweight event loop without needing an additional ASGI server (`uvicorn`) or legacy dead frameworks (`flask`, `websockets` from v2). `web.AppKey` cleanly binds the explicit `AppContainer` to the application instance with zero module-level global singletons.
- **Alternatives Considered**:
  - *FastAPI + Uvicorn*: Clean OpenAPI generation, but adds extra server/ASGI abstraction and dependencies while desktop loopback only needs compact REST + high-control WebSocket frame orchestration.

## 2. Transactional Persistence & Non-Blocking Write Queue

- **Decision**: SQLite in WAL mode via `aiosqlite >= 0.20` backed by a bounded `asyncio.Queue` write-behind worker for non-blocking message/audit persistence, plus synchronous transactional awaits for explicit user CRUD (`create/rename/pin/delete session`, `undo`).
- **Rationale**: Eliminates v2's `O(n^2)` full-file JSON rewriting of `conversation_history.json`, cross-process `msvcrt`/`fcntl` lock hacks, and RAM-only `ACTION_AUDIT_LOG` loss on restart. `PRAGMA journal_mode=WAL; PRAGMA foreign_keys=ON;` enables concurrent reads alongside serialized writes.
- **Alternatives Considered**:
  - *Flat JSON files*: Corrupts easily on crash and degrades linearly with conversation length.
  - *PostgreSQL*: Unacceptable install friction for a zero-terminal local desktop companion.

## 3. Application Data Directory, Config & Secret Storage

- **Decision**: Resolve the runtime root once at container construction via `AIKO_DATA_DIR` env override or `platformdirs.user_data_dir("AikoDesktop")` (`Path.resolve()`), completely independent of `os.getcwd()`. Persist one validated `AppSettings` JSON document atomically (`temp + os.replace`), encrypting secret fields with Windows DPAPI (`CryptProtectData`/`CryptUnprotectData` via `ctypes`) on Windows and an owner-only (`0600`) Fernet key on POSIX.
- **Rationale**: Eliminates v2's 3 conflicting config stores (`.env`, `data/config.json`, `user_settings.json`) and CWD-relative path failures when launched from Tauri or shortcuts. Secret reads mask fields as `<up-to-4-chars>...***` (`_MASK_SUFFIX`), and updates compare against the exact mask pattern (`^.{0,4}\.\.\.\*\*\*$`) so legitimate settings values containing `...` are never silently dropped.
- **Alternatives Considered**:
  - *Keeping `user_settings.json` in repo root + Rust direct file edits*: Caused split-brain config and bypassed encryption/URL safety checks in v2.

## 4. Zero-Trust Auth & Privilege Boundaries

- **Decision**: Use zero-external-dep `HMAC-SHA256` JWTs (`alg=HS256` strictly checked before payload parsing, signature verified before expiry claim validation, `sub` + `is_admin` + `token_type` required).
  - `desktop_owner` token (`is_admin=True`, `24h` TTL) is written exclusively to `<data_dir>/local_token.txt` (`0600` permissions) for Tauri IPC retrieval.
  - `GET /token` rejects non-loopback peers and any proxy forwarding headers (`Forwarded`, `X-Forwarded-For`, `X-Real-IP`, `X-Forwarded-Host`), and issues **only** `token_type="browser"`, `is_admin=False` (`1h` TTL).
  - WebSocket `/ws` rejects query-string tokens and requires an initial JSON `{"type": "auth", "token": "..."}` frame within `5s` (`close(code=1008)` on failure).
- **Rationale**: Fixes v2's critical privilege regression where `/token` returned `local_token.txt` (`is_admin=True`) to any local browser or process.
- **Alternatives Considered**:
  - *Named pipes / UDS only*: Adds cross-platform Tauri/browser dev friction; keeping loopback HTTP with strict IPC-only admin token gives identical privilege isolation cleanly.

## 5. Connection-Bound HITL Approval & Tool Registry

- **Decision**: Central `ToolRegistry` requires every advertised `ToolSpec` (JSON Schema + `requires_confirmation: bool` + `reversible: bool`) to register an async handler at startup (1:1 parity validated by unit tests). When `requires_confirmation=True`:
  1. Server captures originating `ws` via `ContextVar` and computes `args_hash = sha256(canonical_json(args))`.
  2. Server sends `tool_request` **only** to that live `ws` (never `broadcast_event`) and awaits a matching `tool_response` from that exact `ws` with verified `is_admin=True`, `request_id`, and `30s` timeout.
  3. On disconnect, denial, or timeout, the future fails closed (`False`) and logs `ActionAuditEntry` to SQLite.
- **Rationale**: Prevents v2's cross-client approval hijack and eliminates prompt-advertised tools that had no backend handler.

## 6. Canonical Cross-Language Contracts & Python Tooling

- **Decision**: Store language-neutral JSON Schema documents under `packages/contracts/schemas/` paired with TypeScript + Zod validation under `packages/contracts/ts/` and Pydantic v2 models under `backend/src/aiko_hub/contracts/`. Manage Python via `uv` (`pyproject.toml` + `uv.lock`, Python `>=3.11,<3.13`), enforced with `ruff` (full rule set), `mypy --strict`, `pytest`, and `bandit`.
- **Rationale**: Prevents schema drift between Python backend and TypeScript desktop client and guarantees fast, hash-locked reproducible installs via `uv`.

## 7. SSRF & Upload Containment

- **Decision**: Shared async SSRF guard resolves hostnames via `loop.getaddrinfo(...)` (off the event loop thread) and rejects loopback, private, link-local, reserved, multicast, and unspecified IPv4/IPv6 addresses before any HTTP fetch (`20 MB` cap, `30s` timeout). Remote LLM endpoints in `AppSettings` must use `https://` unless host is explicit loopback (`127.0.0.1`, `localhost`, `::1`). Local uploads and generated media use random UUID filenames inside `<data_dir>/uploads`, verified with `Path.resolve().is_relative_to(...)` and HMAC-signed expiring query tokens.
- **Rationale**: Fixes v2's blocking `socket.getaddrinfo` call inside `async def` (`deepcrawl_client.py`) and deduplicates SSRF logic into one shared security utility.
