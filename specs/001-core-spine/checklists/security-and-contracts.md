# Security & Contract Quality Checklist: Core Spine (`001-core-spine`)

**Purpose**: Validate completeness, clarity, consistency, and edge-case coverage of security, trust-boundary, and shared-contract requirements ("unit tests for English").
**Created**: 2026-12-06
**Feature**: [spec.md](file:///C:/Users/ousmo/.gemini/antigravity/scratch/Aiko-desktop/specs/001-core-spine/spec.md)

## Requirement Completeness

- [x] CHK001 Are all identity roles (`desktop_owner` admin vs `browser`/future limited non-admin) and their exact provisioning mechanisms specified without ambiguity? [FR-003, Clarifications]
- [x] CHK002 Are credential protection requirements specified for both storage at rest (OS-backed vault / authenticated encryption) and read responses (prefix+suffix masking, zero plaintext leakage)? [FR-002, US1/AC2]
- [x] CHK003 Are persistent HITL audit fields (`id`, `session_id`, `tool_name`, `args_summary`, `args_hash`, `status`, `reversible`, `undo_snapshot`, `created_at`) and reversible vs irreversible action scopes explicitly defined? [FR-005, FR-006, Key Entities, Clarifications]
- [x] CHK004 Are all core lifecycle states of a conversation turn (`start`, incremental `token`, `emotion`, `tool_request`/`tool_response`, `end`, sanitized `error`) captured in the canonical envelope requirement? [FR-007, FR-008, US4/AC2]

## Requirement Clarity & Measurability

- [x] CHK005 Are concrete numerical bounds stated for all timeouts and resource caps (`5s` handshake, `30s` HITL timeout, `24h` desktop token TTL, `50,000` char input cap, `20 MB` / `30s` remote attachment cap, `8000–8049` port scan, `5/2s` WS rate limit)? [Clarifications, Edge Cases, FR-003–FR-010]
- [x] CHK006 Is the distinction between allowed loopback unencrypted endpoints (`127.0.0.1`, `localhost`, `::1`) and forbidden remote unencrypted endpoints unambiguous? [Edge Cases, Assumptions]
- [x] CHK007 Are startup latency (`<2s`), concurrency (`20+` concurrent requests, `1,000+` stored messages), and test coverage (`>=80%`) criteria objective and measurable without naming implementation libraries? [SC-001–SC-005]

## Consistency & Edge-Case Coverage

- [x] CHK008 Do all requirements align with Constitution v2.0.0 Principles I–VIII (single config store, single emotional state authority, zero global singletons, zero raw error leaks)? [FR-001–FR-012]
- [x] CHK009 Are disconnect-mid-turn, missing-session-ID initialization, prompt-injection stripping, and occupied-port recovery behaviors explicitly specified? [US3/AC1, Edge Cases]
- [x] CHK010 Is there zero technology/framework leakage inside `spec.md` (concrete libraries, SQL engines, and HTTP status codes deferred to `plan.md` and `contracts/`)? [Content Quality]

## Notes

- All 10 domain requirement quality checks pass (`10/10`) after removing residual implementation terms from `spec.md` and locking numeric boundaries in the Clarifications and Edge Cases sections.
- Next step: execute `/speckit-plan` to produce `research.md`, `data-model.md`, `contracts/`, `quickstart.md`, and `plan.md`.
