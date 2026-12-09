# Feature Specification: Core Spine, Configuration, Security, and Real-Time Sync

**Feature Branch**: `v3/renewal`
**Created**: 2026-12-06
**Status**: Clarified & Validated
**Input**: User description: "Clean-slate v3 Desktop Companion Core Spine: unified configuration & OS-protected secrets, strict separation between desktop administrator access and limited non-admin clients, connection-bound Human-in-the-Loop (HITL) approval with persistent audit history, reliable session & memory persistence, and typed real-time messaging and emotional state synchronization."

## Clarifications

### Session 2026-12-06
- **Auth Privilege Boundary**: Desktop owner credentials (`is_admin=True`, 24-hour TTL) are issued exclusively through the native desktop IPC bridge; loopback token endpoints without IPC issue only limited non-admin credentials (`is_admin=False`) and reject proxied requests.
- **Reversible Undo Scope**: Audit log entries explicitly mark `reversible=True` only for actions with captured pre-state snapshots (file creation/modification and clipboard updates); OS GUI actions and outbound messages are marked non-reversible (`reversible=False`).
- **Bounded Limits**: Auth handshake timeout = `5s`; HITL approval timeout = `30s` (fail-closed); input text max = `50,000` chars; remote attachment max = `20 MB` (`30s` timeout); loopback port scan range = `8000–8049`; real-time frame rate limit = `5` chat messages per `2s`.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Secure Desktop Session & Zero-Friction Configuration (Priority: P1)

As a desktop user launching Aiko for the first time or editing preferences, I want my settings and API keys stored in one reliable place with OS-level secret protection, and I want my desktop app to authenticate securely without exposing administrator access to arbitrary browser pages or local processes.

**Why this priority**: Configuration split-brain and unauthenticated administrator token exposure undermine both reliability and system safety; nothing else can be trusted until settings, secrets, and identity boundaries are solid.

**Independent Test**: Boot the core service in isolation from any working directory, save settings with an API key, read settings back to verify masking without losing the underlying key on subsequent saves, and verify administrator routes succeed only with desktop-owner credentials while rejecting limited or unauthenticated requests.

**Acceptance Scenarios**:

1. **Given** a fresh installation with no prior configuration file, **When** the core service initializes from any working directory, **Then** a single validated configuration is created inside the resolved application data directory.
2. **Given** a user saves a provider API key and other preferences, **When** settings are read back, **Then** every secret field is returned masked (`<up-to-4-chars>...***`) and never returned in plaintext, while saving unrelated settings later preserves the stored secret intact.
3. **Given** an unauthenticated or limited-privilege client attempts to obtain credentials or modify protected settings, **When** it calls the local token endpoint or an administrator operation, **Then** it never receives administrator privileges and administrator operations reject it immediately.
4. **Given** an internal processing error occurs during a request, **When** the error response is delivered to a client, **Then** the response conveys a safe, actionable message without exposing internal stack traces, file paths, or raw exception details.

---

### User Story 2 - Connection-Bound Human-in-the-Loop Safety Gate & Audit Log (Priority: P1)

As a desktop user allowing Aiko to inspect or act on my environment, I want every sensitive system, file-write, outbound communication, or privacy-sensitive capture action to pause for my explicit approval on the exact session that initiated it, and I want every approval, denial, or execution recorded durably with undo support for reversible actions.

**Why this priority**: Indirect prompt injection from untrusted documents, web pages, or attachments must never execute host actions autonomously or approve itself across unrelated sessions.

**Independent Test**: Trigger a sensitive tool action from an active administrator session, confirm execution blocks until that same originating session sends an approval matching the request identifier and argument digest, confirm denial or 30-second timeout blocks execution, and verify the decision persists across service restarts.

**Acceptance Scenarios**:

1. **Given** a sensitive tool action is requested during a conversation turn, **When** the action requires user confirmation, **Then** an approval prompt is sent exclusively to the originating live session and execution blocks until approved, denied, or timed out after `30 seconds`.
2. **Given** a second client session or a non-administrator credential attempts to approve a pending request, **When** the approval reply arrives, **Then** the system rejects the approval and keeps the action blocked.
3. **Given** an approval prompt is approved, denied, or times out, **When** the outcome resolves, **Then** a durable audit record (action name, redacted arguments, argument digest, timestamp, status, and reversible snapshot when applicable) is saved persistently and survives a full restart.
4. **Given** a previously executed reversible action (file write/creation or clipboard update), **When** the desktop owner triggers undo, **Then** the prior state is restored and the audit entry updates to reflect the undone status.

---

### User Story 3 - Reliable Sessions, Conversations, & Non-Blocking Memory (Priority: P2)

As a companion user having long conversations across multiple chat sessions, I want my chat threads, messages, reminders, and searchable memories saved reliably without UI freezes or file corruption even under concurrent activity.

**Why this priority**: Rewriting full history files on every message slows down replies and risks losing conversations; durable, fast storage is the backbone of Aiko's companion continuity.

**Independent Test**: Create, rename, pin, export, and delete sessions, send rapid sequences of messages across sessions, restart the service, and confirm zero data loss, ordered history retrieval, and non-blocking write completion.

**Acceptance Scenarios**:

1. **Given** a user creates a new conversation session or sends a message with no pre-selected session identifier, **When** the server begins processing, **Then** a valid active session identifier is assigned consistently and returned on all events so streamed updates are never dropped.
2. **Given** multiple messages arrive across different sessions, **When** conversations and reminders are persisted, **Then** active conversation responses remain responsive and writes are committed durably in background order without stalling active turns.
3. **Given** a user renames, pins, exports, or deletes a session, **When** the service restarts, **Then** the updated session metadata and ordered message history accurately reflect the change.

---

### User Story 4 - Real-Time Event Streaming & Single-Authority Emotional State (Priority: P2)

As a companion user, I want Aiko's replies, streaming text segments, audio notifications, and emotional state shifts to arrive in a consistent, validated real-time stream driven solely by the core service so every open view stays synchronized.

**Why this priority**: Inconsistent event formats and duplicated client-side mood calculations previously caused dropped streams, missing speech, and conflicting emotions across views.

**Independent Test**: Open a real-time duplex connection, authenticate in the initial handshake frame, submit concurrent messages, and observe validated start, incremental token, emotional state update, and completion frames in strict order without exposing tokens in connection URLs or logs.

**Acceptance Scenarios**:

1. **Given** a client opens a real-time duplex connection, **When** it sends an authentication handshake frame with a valid token within `5 seconds`, **Then** the connection is accepted without placing any token in the connection URL; missing, late, or invalid tokens terminate the connection promptly.
2. **Given** a conversation turn is in progress, **When** incremental response segments are generated, **Then** every real-time event conforms to a canonical envelope (`msg_id`, `timestamp`, `type`, `session_id`, `payload`) and reaches the target session consistently.
3. **Given** Aiko's internal mood shifts during dialogue or resting decay, **When** emotional state updates are emitted, **Then** all connected views display the server-computed values directly without computing independent mood trajectories locally.
4. **Given** a user submits two messages in quick succession on the same connection, **When** the first turn is still running, **Then** turns execute sequentially per session without interleaving tokens or corrupting conversation history, while control signals (heartbeat, approval response, cancellation) remain immediately responsive.

---

### Edge Cases

- **Occupied Default Port**: If port `8000` is occupied, the service automatically selects the first available port in `8000–8049` and atomically publishes the chosen port so local desktop clients discover it without manual configuration.
- **Untrusted Remote Attachment / Web Target**: Remote URLs are resolved off the main loop against private LAN, loopback, link-local, reserved, and multicast address ranges before fetching, and enforce a `20 MB` download limit and `30s` timeout.
- **Mid-Turn Client Disconnect**: If the initiating client disconnects while an approval prompt or response turn is pending, pending approval futures fail closed (`denied`), in-flight turn tasks cancel cleanly, and session locks release before cleanup finishes.
- **Prompt Injection & Control Characters**: Null bytes and disallowed control characters are stripped while preserving newlines; inputs exceeding `50,000` characters are safely truncated; detected injection attempts are blocked with a logged security warning and safe user alert.
- **Insecure Remote Model Endpoints**: Remote model endpoints require encrypted transport (`https://`); unencrypted `http://` is accepted exclusively for explicit loopback hosts (`127.0.0.1`, `localhost`, `::1`).
- **Rate Abuse on Real-Time Channel**: Connections exceeding `5` messages within `2 seconds` receive a rate-limit notice without crashing or bypassing security checks.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: System MUST resolve all configuration, secret, upload, and persistence paths from a unified application data directory independent of the process working directory.
- **FR-002**: System MUST maintain one validated configuration schema and store sensitive credentials using OS-backed secure storage or authenticated per-install encryption, masking all secret fields on read and preserving unchanged masked secrets on update.
- **FR-003**: System MUST issue administrator credentials (`is_admin=True`, `24h` TTL) exclusively for native desktop IPC consumption and MUST reject requests to obtain administrator credentials over unauthenticated local network endpoints or forwarded proxy headers.
- **FR-004**: System MUST authenticate every protected service request via token authorization header and every real-time duplex connection via an initial `5s` handshake frame, never accepting or logging tokens in URL query parameters.
- **FR-005**: System MUST enforce server-side Human-in-the-Loop confirmation on all sensitive OS, file-mutation, outbound-communication, and privacy-capture actions with zero administrator bypass, verifying that approval originates from the same live administrator connection and matches the pending request identifier and argument digest within `30s`.
- **FR-006**: System MUST persist conversation sessions, message turns, reminders, and HITL action audit records (marking reversible snapshots where pre-state exists) in durable transactional storage with background write ordering so active chat turns never stall on disk I/O.
- **FR-007**: System MUST provide one authoritative emotional state engine modeling resting baseline decay and stimulus deltas server-side, publishing immutable snapshots to connected clients via the canonical event envelope.
- **FR-008**: System MUST validate all incoming service payloads, incoming real-time frames, outgoing real-time envelopes, and persisted settings against canonical shared contracts, and guarantee 1:1 parity between advertised tool definitions and registered tool handlers.
- **FR-009**: System MUST serialize concurrent chat or branch turns per session while keeping control operations (heartbeat, approval response, cancellation, state sync) immediately responsive.
- **FR-010**: System MUST validate remote attachment and web-reader URLs against SSRF targets asynchronously off the main loop (`20 MB` cap, `30s` timeout) and confine local uploaded or generated files strictly within their designated directory via canonical path containment and short-lived signed access tokens.
- **FR-011**: System MUST log internal failures with correlation/session context server-side and return sanitized, actionable user messages without raw exception strings, file paths, or stack traces.
- **FR-012**: System MUST support deterministic startup and graceful shutdown via an explicit dependency container, cancelling all background loops and flushing queued persistence writes before exit.

### Key Entities

- **AppSettings**: Canonical user configuration tree (provider URL, model name, fallback model, voice/vision settings, appearance tokens, memory preferences) paired with OS-secured credential references.
- **AuthSessionClaim**: Verified identity claim (`subject`, `is_admin`, `token_type`, `issued_at`, `expires_at`) governing privilege level, session partitioning, and HITL approval eligibility.
- **ChatSession**: A distinct conversation thread (`id`, `title`, `preview`, `pinned`, `created_at`, `updated_at`) owning ordered `ChatMessage` records.
- **ChatMessage**: An individual conversation turn (`id`, `session_id`, `role`, `content`, `emotion`, `attachments`, `created_at`).
- **ActionAuditEntry**: Durable record of a tool invocation (`id`, `session_id`, `tool_name`, `args_summary`, `args_hash`, `status`, `detail`, `reversible`, `undo_snapshot`, `created_at`).
- **EmotionSnapshot**: Authoritative server state of Aiko's emotional axes (`dopamine`, `serotonin`, `cortisol`, `adrenaline`, `oxytocin`, `melatonin`), baselines, and dominant emotion label.
- **RealtimeEnvelope**: Standardized event wrapper (`msg_id`, `timestamp`, `type`, `session_id`, `payload`) shared by all real-time updates.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Cold startup of the core service reaches healthy readiness in under `2 seconds` on standard desktop hardware regardless of the launching working directory.
- **SC-002**: `100%` of sensitive tool invocations block without side effects (failing closed at `30 seconds` if unanswered) when unapproved, denied, or answered by a non-originating or non-administrator session, and `100%` of outcomes persist in the audit log across restarts.
- **SC-003**: `100%` of protected operations and real-time connections reject missing, expired, tampered, or under-privileged credentials, and `0` secrets or tokens appear in client-readable read responses, URLs, or logs.
- **SC-004**: Configuration reads/updates, session CRUD, and message persistence complete reliably under `20+` concurrent requests and `1,000+` stored messages without blocking active turns or corrupting files.
- **SC-005**: Automated verification covering security boundaries, contract schemas, session/memory persistence, HITL gating, and real-time event ordering reaches at least `80%` code coverage across the core spine modules with zero live external network calls.

## Assumptions

- Target environment for the Core Spine is single-owner local desktop operation (`127.0.0.1` loopback), with optional local model servers allowed over loopback HTTP and remote providers restricted to TLS (`https://`).
- Voice synthesis, local multimodal vision inference, and semantic vector embeddings attach cleanly to the core spine interfaces in subsequent feature slices while keeping `001-core-spine` focused on contracts, security, config, persistence, emotional authority, and real-time hub orchestration.
