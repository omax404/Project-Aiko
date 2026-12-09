# Quickstart & Validation Guide: Core Spine (`001-core-spine`)

## Prerequisites

- `uv` (`>=0.10`) installed on PATH (`uv --version`)
- Python `3.11` or `3.12` (managed by `uv`)
- Node.js `20+` and `npm`

## Setup & Verification Commands

```powershell
# 1. Sync canonical Python dependencies (core + dev)
cd backend
uv sync --dev

# 2. Run static quality gates (lint, format, strict typecheck, security scan)
uv run ruff check src tests
uv run ruff format --check src tests
uv run mypy src
uv run bandit -r src -lll

# 3. Run unit, contract, and integration test suite with coverage floor (>=80%)
uv run pytest --cov=aiko_hub --cov-report=term-missing --cov-fail-under=80

# 4. Run TypeScript/Zod canonical contract parity tests
cd ..\packages\contracts\ts
npm ci
npm test
npx tsc --noEmit
```

## End-to-End Validation Scenarios

1. **CWD-Independent Boot & Port Publishing**:
   - Launch `uv run python -m aiko_hub --data-dir <temp_dir>` from `C:\Windows\Temp` (or another directory).
   - Verify `<temp_dir>\port.json` is written atomically and `GET http://127.0.0.1:<port>/health` returns `200 OK` within `2s`.
2. **Privilege Boundary Isolation**:
   - Call `GET /token` over loopback -> decode JWT -> verify `is_admin == false` and `token_type == "browser"`.
   - Call `GET /api/settings` with the browser token -> verify `403 Forbidden`.
   - Call `GET /api/settings` with `local_token.txt` (`is_admin=true`) -> verify `200 OK` with masked `api_key`.
3. **HITL Connection Binding & Persistent Audit**:
   - Open two authenticated WebSocket connections (`WS_A` admin, `WS_B` admin).
   - Trigger a sensitive HITL action in `WS_A`'s context -> confirm `tool_request` arrives ONLY on `WS_A`.
   - Send `tool_response` from `WS_B` -> verify ignored/rejected; approve from `WS_A` -> verify tool runs and persists in `GET /api/actions/log` across hub restart.
4. **Reversible Undo**:
   - Trigger a reversible `write_file` or `set_clipboard` action, approve on `WS_A`, call `POST /api/actions/{id}/undo`, and verify original state is restored and audit status transitions to `undone`.
