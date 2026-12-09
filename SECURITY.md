# Security Policy & Architecture — Project Aiko v3

This document defines the Zero-Trust security architecture, threat model, authentication boundaries, and data-at-rest protection enforced across Project Aiko v3.

---

## 1. Zero-Trust Authentication & Privilege Boundaries

Project Aiko separates **Desktop Administrator** access from **Browser / Satellite / Mobile** access:

1. **Desktop Owner Token (`is_admin=True`)**:
   - Generated per hub startup (`HMAC-SHA256`, 24-hour TTL) and written to `<data_dir>/local_token.txt` with owner-only filesystem permissions.
   - Provisioned **strictly via Tauri IPC** (`get_local_auth_token`).
   - **Never** dispensed over unauthenticated HTTP endpoints (`/token` NEVER returns an admin token).
2. **Loopback Browser Token (`is_admin=False`)**:
   - If browser dev-mode access is enabled, `GET /token` accepts loopback connections without proxy forwarding headers and returns **only** a scoped non-admin `browser` token (`is_admin=False`).
3. **WebSocket Authentication**:
   - WebSockets authenticate exclusively via the first JSON frame (`{"type": "auth", "token": "..."}`)—never via query strings (`?token=...`) so tokens never leak to access logs.
4. **Satellite & Mobile Tokens (`is_admin=False`, Phase 4)**:
   - Satellites obtain short-lived (`1h`) non-admin `satellite` tokens.
   - Mobile clients exchange a 3-minute one-use desktop-minted QR pairing code for a `30d` non-admin `mobile` token.

---

## 2. Server-Side Human-in-the-Loop (HITL) Gate

To prevent Indirect Prompt Injection from driving host OS or sensitive privacy actions:

- **Tools Requiring Mandatory Approval**:
  - OS/GUI actions (`open_app`, `type_text`, `click_mouse`, `press_key`, `run_command`)
  - Filesystem writes/deletes (`write_file`, `delete_file`, `set_clipboard`)
  - Privacy-sensitive captures (`scan_screen`, `capture_camera`, `email_inbox`, `bio_register`)
  - Outbound communications (`email_send`)
- **Strict Enforcement Rules**:
  - **Zero Admin Bypass**: Confirmation applies to every caller, including the desktop administrator.
  - **Connection & Payload Binding**: `tool_request` is sent only to the originating WebSocket connection and verified against `request_id`, `args_hash`, and `is_admin=True` before resolving.
  - **Persistent Audit Log**: Every approved, denied, blocked, failed, or undone action is recorded in SQLite (`action_audit_log`).

---

## 3. Secrets & Configuration Protection

- All runtime settings reside in a single validated store under the resolved app-data directory (`platformdirs` / `AIKO_DATA_DIR`).
- API keys and tokens are encrypted at rest via OS Credential Manager / Windows DPAPI (with authenticated per-install Fernet fallback on non-Windows platforms).
- Settings read endpoints redact all sensitive keys (`<4-char preview>...***`) and never overwrite stored secrets when masked strings are echoed back.
- Frontend `localStorage` and browser state **never** persist API keys or credentials.

---

## 4. Network, SSRF & Input Boundaries

- HTTP and WebSocket frames are validated against canonical contracts (`packages/contracts/` -> Pydantic v2 + Zod).
- Remote URLs (attachments and web-reader targets) undergo async DNS resolution and `ipaddress` filtering to block loopback, RFC1918 LAN, link-local, and cloud metadata IPs before outbound fetch.
- Uploaded files and generated artifacts use `Path.resolve().is_relative_to(...)` containment and signed short-lived access tokens.
- Internal exception details and tracebacks are logged server-side and **never** returned in HTTP/WebSocket client responses.
