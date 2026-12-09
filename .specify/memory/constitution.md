<!-- Sync Impact Report:
- Version change: 1.0.0 -> 2.0.0 (MAJOR: clean-slate v3 architecture reset)
- Modified principles:
  - I. Zero-Trust Security & HITL Gates (expanded: IPC-only desktop admin token, non-admin loopback/bot/mobile scoping, zero exception/secret leaks)
  - II. Non-Blocking Asynchronous Core (expanded: zero sync HTTP/DNS/file I/O on event loop, asyncio.Queue write-behind persistence)
  - III. Unified State & Single Source of Truth (renamed from Unified Emotional State & Source of Truth; covers emotions, single config store, single SQLite+vector memory store)
  - IV. Contract-First Typed Protocols (renamed from Strictly Typed Event Protocols; canonical schemas in packages/contracts/)
  - V. Explicit Dependency Injection & Modular Isolation (renamed from Clean Decoupled Architecture; bans module-level I/O singletons and sys.meta_path aliases)
- Added sections:
  - VI. Explicit Error Handling & Observability (zero silent except Exception)
  - VII. Impeccable Design & 60fps UI Isolation
  - VIII. Asset & Supply-Chain Hygiene
  - MVP Scope & Phasing Boundary
- Updated sections:
  - Technology Standards & Constraints (uv Python 3.11+, aiohttp, SQLite WAL + single vector store, React 19 + Tauri v2 + PixiJS/Live2D, Vitest, Ruff, Mypy, Pytest)
  - Verification Discipline (80%+ core domain coverage gate, strict ruff/mypy/tsc/vitest/cargo checks)
- Templates checked:
  - .specify/templates/plan-template.md (verified compatible)
  - .specify/templates/spec-template.md (verified compatible)
  - .specify/templates/tasks-template.md (verified compatible)
- Runtime docs queued for alignment: PRODUCT.md, DESIGN.md, SECURITY.md, README.md
- Follow-up TODOs: None
-->

# Aiko Desktop Project Constitution

## Core Principles

### I. Zero-Trust Security & HITL Gates
All untrusted inputs MUST be validated and sanitized at the HTTP and WebSocket boundary before reaching cognition or tools. Desktop administrator privileges (`is_admin=True`) MUST ONLY be provisioned through native Tauri IPC or an OS-protected local channel; unauthenticated loopback endpoints MUST NOT dispense administrator tokens. Every sensitive OS, filesystem, outbound communication, and privacy-sensitive capture tool MUST require explicit server-side Human-in-the-Loop (HITL) approval bound to the initiating connection and request payload hash, with persistent audit logging and zero admin bypasses. Internal exceptions and raw secret strings MUST NEVER be returned in HTTP responses, WebSocket frames, logs, or persisted browser `localStorage`.

### II. Non-Blocking Asynchronous Core
The Python backend MUST run on `asyncio` and `aiohttp` with an unblocked event loop at all times. Synchronous file locking, SQLite writes, vector indexing, DNS SSRF checks, screen capture, local ML inference, and TTS synthesis MUST run via dedicated worker executors or an `asyncio.Queue` write-behind pipeline. Per-session chat turns MUST be serialized cleanly without mutating shared global callbacks across connections.

### III. Unified State & Single Source of Truth
The backend MUST maintain a single authoritative source of truth for:
1. **Emotional State**: Neuromodulators and dominant mood MUST live in one instance owned by the application container; frontends MUST NOT run parallel emotion or memory extraction engines.
2. **Configuration & Secrets**: One canonical Pydantic settings schema persisted atomically in the resolved data directory (`platformdirs` / `AIKO_DATA_DIR`), with secrets encrypted via OS Credential Manager (`keyring` / Windows DPAPI) or authenticated per-install encryption. Overlapping `.env` / `config.json` / `user_settings.json` split-brain and direct Rust filesystem settings bypasses are prohibited.
3. **Memory Storage**: One unified persistence architecture combining SQLite (WAL mode) for episodic chat, sessions, reminders, and action audit logs with one asynchronous vector RAG index.

### IV. Contract-First Typed Protocols
All HTTP REST payloads, WebSocket frames, tool schemas, and persisted configuration contracts MUST be defined once in canonical schemas under `packages/contracts/` and validated at both boundaries (Pydantic v2 on Python, Zod + `strict` TypeScript with `noUncheckedIndexedAccess` on the desktop client). Every LLM-advertised tool MUST use structured tool schemas (with a clean adapter where needed) and map 1:1 to a registered handler in the tool registry—no drifting regex tag lists or unimplemented prompt tags.

### V. Explicit Dependency Injection & Modular Isolation
Global module-level I/O singletons and `sys.meta_path` import aliasing hacks are prohibited. All backend services MUST be wired explicitly inside an `AppContainer` with deterministic startup and teardown lifecycles and path resolution independent of working directory (`cwd`). Frontend components MUST stay focused and modular (<250 lines target per component/store module) with clear feature boundaries.

### VI. Explicit Error Handling & Observability
Silent `except Exception: pass` or broad exception swallowing is prohibited in core modules. Handlers MUST catch specific failure modes, emit structured logs with correlation/session IDs, surface actionable user-safe errors without leaking stack traces, and cancel/unwind background tasks cleanly on shutdown.

### VII. Impeccable Design & 60fps UI Isolation
All desktop UI surfaces MUST follow `PRODUCT.md`, `DESIGN.md` (Warm Cyber-Sakura: `#b49bf0` on `#0b0a10`, `Sora` + `DM Sans` + `JetBrains Mono`), and `.agents/skills/impeccable/reference/craft-floor.md`. Body/interactive/meta text MUST maintain a strict `>=11px` floor, zero inline `style={{...}}` sprawl, and zero banned chromatic halos. High-frequency 60fps streams (WebAudio lip-sync amplitude and Live2D canvas physics) MUST flow through mutable refs or transient observers—never triggering 60fps React/Zustand re-renders.

### VIII. Asset & Supply-Chain Hygiene
Large binary assets (Live2D `.moc3` models, texture atlases, sticker PNG packs, video loops, voice `.pt` tensors) MUST NOT be duplicated or committed directly as raw Git blobs; they MUST live under Git LFS or a verified checksum manifest downloaded on first setup, with third-party licenses explicitly documented in `THIRD_PARTY_NOTICES.md`. Dependencies MUST be locked (`uv.lock` and `package-lock.json`) and separated cleanly into core vs optional extras (`voice`, `vision`).

## Technology Standards & Constraints
- **Package & Runtime Management**: `uv` with Python 3.11+ (`pyproject.toml` + `uv.lock`) for backend; Node 20+ with `npm ci` (`package-lock.json`) and Rust stable for Tauri v2 desktop shell.
- **Backend (`backend/`)**: `aiohttp`, Pydantic v2, `aiosqlite`/SQLite (WAL), single vector store (`chromadb` or `sqlite-vec`), `structlog`/structured stdlib logging, Pocket-TTS (optional extra), multimodal vision adapters.
- **Desktop Client (`desktop/`)**: Tauri v2, React 19, strict TypeScript, Tailwind CSS v4, Zustand (split stores + `useShallow`), Zod, PixiJS + Live2D Cubism 4 SDK.
- **Canonical Contracts (`packages/contracts/`)**: JSON Schema / OpenAPI specs shared across backend and frontend.
- **MVP Scope Boundary**: Phase 1–3 deliver the focused **Desktop Companion Core** (Neural Hub + Contracts + Tauri/React Desktop + Live2D + Voice/Vision + Unified Memory + HITL tools). Satellites (Discord/Telegram/Twitch), mobile companion, and external bridges are deferred to Phase 4+ under dedicated feature specs.

## Verification Discipline
- Every feature follows the Spec-Kit lifecycle (`specify` -> `clarify` -> `checklist` -> `plan` -> `tasks` -> `analyze` -> `implement` -> `converge`).
- Tests MUST be written before or alongside implementation and MUST run offline without real LLM/network calls.
- **Mandatory Quality Gates**: `ruff check` (full rule set, 0 errors), `ruff format --check`, `mypy`, `pytest` (`>=80%` coverage on core domain modules), `tsc --noEmit`, `vitest`, `cargo check`, `bandit` (high severity fail), and `impeccable` design checks.

## Governance
- This constitution is the supreme engineering authority for Project Aiko v3.
- Amendments require documented justification, a semantic version bump, a Sync Impact Report, and template/doc consistency propagation.
- Any complexity violation MUST be explicitly justified in the feature's `plan.md` Complexity Tracking table.

**Version**: 2.0.0 | **Ratified**: 2026-07-14 | **Last Amended**: 2026-12-06
