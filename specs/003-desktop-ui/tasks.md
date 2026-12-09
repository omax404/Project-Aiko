# Tasks: Warm Cyber-Sakura Desktop Companion UI (`003-desktop-ui`)

- [x] T301 Scaffold `desktop/` Vite + React + TypeScript + Vitest workspace linked to `@aiko/contracts`
- [x] T302 Implement Warm Cyber-Sakura design tokens (`tokens.css`) and semantic workspace styles (`app.css`) matching `DESIGN.md`
- [x] T303 Implement `AudioAmplitudeBus`, `tauriBridge.ts`, `hubClient.ts` (first-frame auth + Zod validation), and `useAikoStore.ts`
- [x] T304 Implement `AvatarStage.tsx` (60fps isolated canvas), `SessionSidebar.tsx`, `ChatPanel.tsx`, `HitlApprovalModal.tsx`, `MemoryPanel.tsx`, `AuditPanel.tsx`, `SettingsPanel.tsx`, and `App.tsx`
- [x] T305 Scaffold clean Tauri v2 Rust IPC shell (`desktop/src-tauri/`) with `read_hub_bootstrap` command
- [x] T306 Write Vitest tests (`audioAmplitudeBus`, `hubClient`, `App` + `HitlApprovalModal`), update `.github/workflows/ci.yml` with `desktop-ui` job, run `tsc --noEmit`, `vitest run`, `vite build`, and commit `003-desktop-ui`
