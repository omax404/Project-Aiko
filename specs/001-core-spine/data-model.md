# Data Model: Core Spine (`001-core-spine`)

**Feature**: [spec.md](file:///C:/Users/ousmo/.gemini/antigravity/scratch/Aiko-desktop/specs/001-core-spine/spec.md) | **Plan**: [plan.md](file:///C:/Users/ousmo/.gemini/antigravity/scratch/Aiko-desktop/specs/001-core-spine/plan.md)

## 1. Relational Persistence Schema (SQLite WAL)

```sql
PRAGMA journal_mode = WAL;
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS sessions (
    id          TEXT PRIMARY KEY,
    owner_sub   TEXT NOT NULL,
    title       TEXT NOT NULL,
    preview     TEXT NOT NULL DEFAULT '',
    pinned      INTEGER NOT NULL DEFAULT 0,
    created_at  REAL NOT NULL,
    updated_at  REAL NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_sessions_owner_sort
    ON sessions (owner_sub, pinned DESC, updated_at DESC);

CREATE TABLE IF NOT EXISTS messages (
    id           TEXT PRIMARY KEY,
    session_id   TEXT NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
    seq          INTEGER NOT NULL,
    role         TEXT NOT NULL CHECK (role IN ('user', 'assistant', 'system')),
    content      TEXT NOT NULL,
    emotion      TEXT NOT NULL DEFAULT 'neutral',
    attachments  TEXT NOT NULL DEFAULT '[]', -- JSON array of relative attachment IDs/URLs
    created_at   REAL NOT NULL,
    UNIQUE (session_id, seq)
);

CREATE INDEX IF NOT EXISTS idx_messages_session_seq
    ON messages (session_id, seq ASC);

CREATE TABLE IF NOT EXISTS reminders (
    id           TEXT PRIMARY KEY,
    owner_sub    TEXT NOT NULL,
    session_id   TEXT REFERENCES sessions(id) ON DELETE SET NULL,
    text         TEXT NOT NULL,
    due_at       REAL NOT NULL,
    delivered    INTEGER NOT NULL DEFAULT 0,
    created_at   REAL NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_reminders_due
    ON reminders (delivered, due_at ASC);

CREATE TABLE IF NOT EXISTS action_audit_log (
    id            TEXT PRIMARY KEY,
    session_id    TEXT NOT NULL,
    actor_sub     TEXT NOT NULL,
    tool_name     TEXT NOT NULL,
    args_summary  TEXT NOT NULL, -- JSON string with redacted secret values
    args_hash     TEXT NOT NULL, -- SHA-256 hex of canonical JSON arguments
    status        TEXT NOT NULL CHECK (status IN ('pending', 'executed', 'denied', 'blocked', 'error', 'undone')),
    detail        TEXT NOT NULL DEFAULT '',
    reversible    INTEGER NOT NULL DEFAULT 0,
    undo_type     TEXT,          -- 'write_file' | 'set_clipboard' | NULL
    undo_snapshot TEXT,          -- Encrypted or local JSON snapshot for reversible actions
    created_at    REAL NOT NULL,
    updated_at    REAL NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_audit_created
    ON action_audit_log (created_at DESC);
```

---

## 2. Core Domain Entities & Validation Rules

### `AppSettings`
- Stored atomically in `<data_dir>/settings.json` (secrets encrypted at rest with DPAPI/Fernet).
- **Fields**:
  - `llm`: `{ provider: enum("ollama", "openai", "anthropic", "gemini", "openrouter", "custom"), url: str, model: str, fallback_model: str | None, api_key: SecretStr, timeout_seconds: int (5..300) }`
  - `voice`: `{ enabled: bool, provider: enum("pocket", "disabled"), voice_id: str, speed: float (0.5..2.0) }`
  - `vision`: `{ enabled: bool, provider: enum("ollama", "cloud", "disabled"), model: str, grid_overlay: bool }`
  - `appearance`: `{ theme_color: hex "#b49bf0", avatar_scale: float (0.4..2.0), dynamics_intensity: int (0..100), show_animated_assets: bool, layout_mode: enum("workspace", "pet") }`
  - `memory`: `{ proactive_enabled: bool, proactive_interval_seconds: int (10..3600), instructions_enabled: bool, instructions: list[str] (max 50, <=500 chars each) }`
- **Validation**:
  - `llm.url` must be empty or pass `verify_connection_safety(url)` (`https://` for remote, `http://` allowed only for loopback).
  - Masked secret strings (`^.{0,4}\.\.\.\*\*\*$`) sent during `PATCH`/`POST /api/settings` preserve the stored encrypted secret instead of overwriting it.

### `AuthSessionClaim`
- Signed `HS256` JWT fields: `sub: str` (non-empty), `is_admin: bool`, `token_type: "desktop_owner" | "browser" | "satellite" | "mobile"`, `iat: float`, `exp: float`.
- `desktop_owner` (`is_admin=True`, `24h` TTL) is stored exclusively in `<data_dir>/local_token.txt` (`0600`).
- `browser` (`is_admin=False`, `1h` TTL) is the maximum privilege `GET /token` may issue on loopback without proxy headers.

### `EmotionSnapshot`
- Maintained solely by backend `EmotionEngine`:
  - `chemicals`: `{ dopamine, serotonin, cortisol, adrenaline, oxytocin, melatonin }` (each clamped `0.0..1.0`)
  - `baselines`: `{ dopamine, serotonin, cortisol, adrenaline, oxytocin, melatonin }` (each `0.0..1.0`)
  - `dominant_emotion`: `str` (25 canonical mood labels)
  - `is_flushing`: `bool`
  - `updated_at`: `float`

### `RealtimeEnvelope`
- Canonical wrapper for every WebSocket message:
  - `msg_id`: UUIDv4 string
  - `timestamp`: Unix epoch seconds (`float`)
  - `type`: Literal discriminant
  - `session_id`: `str | None`
  - `payload`: Type-specific validated object

---

## 3. State Transitions

### HITL Approval Lifecycle
```text
Tool call requested (requires_confirmation = True)
   └─► pending (DB row created; tool_request sent ONLY to originating ws)
         ├─► [originating ws + is_admin + matching request_id + approved=true] ─► executed (or error)
         ├─► [explicit approved=false] ────────────────────────────────────────► denied
         ├─► [30s timeout or ws disconnect] ───────────────────────────────────► blocked (fail-closed)
         └─► [reversible=true & executed & owner calls undo] ──────────────────► undone
```

### Session Chat Turn Serialization
- Per-session `asyncio.Lock` guarantees sequential execution of `chat` / `branch` turns (`turn_running -> chat_start -> chat_token* -> chat_end`), while control frames (`ping`, `tool_response`, `system`) bypass the turn lock and execute immediately.
