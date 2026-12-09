# Feature Specification: Warm Cyber-Sakura Desktop Companion UI (`003-desktop-ui`)

**Feature Branch**: `v3/renewal`  
**Created**: 2026-12-09  
**Status**: Approved for Implementation  
**Depends On**: `001-core-spine`, `002-brain-memory-voice`, `DESIGN.md`

## User Stories

### User Story 1 - Warm Cyber-Sakura Companion Workspace & 60fps Isolated Stage (Priority: P1)
As a desktop user, I want a calm, legible Warm Cyber-Sakura workspace (`#0b0a10` slate, `#b49bf0` lavender-sakura primary, `Sora` + `DM Sans` + `JetBrains Mono`, `>=11px` type floor) with a smooth 60fps reactive companion stage that displays server-authoritative emotion and audio lip-sync amplitude without triggering React re-render storms.

### User Story 2 - Contract-Validated Real-Time Chat, HITL Approval & Session Management (Priority: P1)
As a desktop user, I want to authenticate via first-frame WebSocket handshake (using Tauri IPC `desktop_owner` bootstrap or browser non-admin `/token`), manage sessions, stream replies with instant cancel, and approve/deny sensitive HITL tool prompts with a live 30s countdown and `args_hash` verification.

### User Story 3 - Memory, Audit Undo & Masked Settings Management (Priority: P2)
As a desktop user, I want dedicated panels to search/add/delete unified memories, inspect persisted HITL audit logs with one-click Undo for reversible actions, and edit `AppSettings` safely without overwriting masked API keys.

## Functional Requirements
- **FR-301**: Zero inline `style={{...}}` sprawl and zero zero-offset neon glow halos; all styling driven by semantic CSS variables in `desktop/src/styles/tokens.css` matching `DESIGN.md`.
- **FR-302**: Isolate 60fps audio amplitude and canvas animation inside `AudioAmplitudeBus` + `AvatarStage` (`requestAnimationFrame`) so Zustand/React state never updates at 60fps.
- **FR-303**: Validate all inbound/outbound WebSocket frames using `@aiko/contracts` Zod schemas and never send tokens in WebSocket query strings.
- **FR-304**: Provide clean Tauri v2 Rust IPC bootstrap (`read_hub_bootstrap`) without writing unencrypted settings or duplicating Python secret storage.
