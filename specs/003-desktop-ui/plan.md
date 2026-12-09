# Implementation Plan: Warm Cyber-Sakura Desktop Companion UI (`003-desktop-ui`)

## Workspace Structure (`desktop/`)
- `desktop/package.json` (Vite + React 19 + TypeScript 5.8 + Zustand 5 + Vitest + Testing Library + `@aiko/contracts` local dependency)
- `desktop/index.html` (`Sora`, `DM Sans`, `JetBrains Mono` Google Fonts + Warm Cyber-Sakura dark theme meta)
- `desktop/src/styles/tokens.css` & `desktop/src/styles/app.css`
- `desktop/src/lib/audioAmplitudeBus.ts` (zero-re-render 60fps amplitude pub-sub + WebAudio PCM16 playback helper)
- `desktop/src/lib/tauriBridge.ts` (Tauri IPC `read_hub_bootstrap` with clean browser fallback)
- `desktop/src/lib/hubClient.ts` (Zod-validated WebSocket + REST client)
- `desktop/src/store/useAikoStore.ts` (Zustand state for sessions, messages, streaming buffer, authoritative emotion snapshot, pending HITL prompt, memories, audit log, settings — explicitly NO 60fps amplitude field!)
- `desktop/src/components/`: `AvatarStage.tsx`, `SessionSidebar.tsx`, `ChatPanel.tsx`, `HitlApprovalModal.tsx`, `MemoryPanel.tsx`, `AuditPanel.tsx`, `SettingsPanel.tsx`
- `desktop/src-tauri/`: clean Tauri v2 Rust shell (`Cargo.toml`, `tauri.conf.json`, `build.rs`, `src/main.rs`, `src/lib.rs`)
- `desktop/tests/`: Vitest unit & component tests verifying `AudioAmplitudeBus` isolation, `HubClient` first-frame auth & envelope validation, `HitlApprovalModal`, and `App` rendering.
