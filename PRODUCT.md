# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Stack

delegated: Desktop shell built with Tauri v2 + React 19 + strict TypeScript + Tailwind CSS v4 + PixiJS/Live2D; Python 3.11+ `aiohttp` Neural Hub managed by `uv` with SQLite (WAL) + async vector memory and canonical JSON Schema/Zod/Pydantic contracts in `packages/contracts/`.

## Users

Developers, students, creators, and daily desktop users who want an expressive, private, always-available AI companion that feels alive on their screen rather than living in a disconnected browser tab.

## Product Purpose

Project Aiko is an open-source, local-first Live2D desktop companion equipped with a backend-authoritative emotion engine, long-term memory palace, streaming speech synthesis, and screen vision. She bridges the gap between cold conversational LLMs and interactive desktop character presence.

## Positioning

Unlike cloud-locked character chatbots or generic developer copilots, Aiko runs completely local (or via user-owned API keys stored in the OS credential vault), renders responsive Live2D physics without browser-tab friction, enforces server-side Human-in-the-Loop approval for system tools, and keeps all conversation history and memory strictly on the user's machine.

## Operating Context

- Primary MVP environment: Windows desktop application (Full Workspace mode and always-on-top Floating Companion / Pet Mode) rendered in Tauri v2 WebView2.
- Local LLM inference (Ollama) or user-configured OpenAI-compatible / Anthropic / Gemini / OpenRouter cloud backends.
- Background Neural Hub daemon bound to loopback (`127.0.0.1`, dynamic port `8000–8049`) with desktop owner authentication provisioned solely via Tauri IPC.
- Real-time WebSocket event streaming, audio amplitude lip-sync, and off-loop multimodal vision.

## Capabilities and Constraints

- **Live2D Physics**: Real-time eye-tracking, idle dynamics, lip-sync, and expression blending driven by server-authoritative emotional states.
- **Unified Memory**: Dual-tier storage combining SQLite (WAL mode) for episodic sessions, audit logs, and reminders with an async-queued vector RAG index.
- **Proactive Awareness**: Rate-clamped contextual nudges and screen observation gated by user consent and desktop administrator privileges.
- **Screen Vision & HITL Tools**: Multimodal vision analysis and structured tool calls (`open`, `type`, `click`, `read`, `write`, `clipboard`, `web`) protected by a mandatory server-side Human-in-the-Loop confirmation gate with zero admin bypasses.
- **Local Voice**: Streaming local Pocket-TTS speech synthesis (with optional external asset/model downloads documented in `THIRD_PARTY_NOTICES.md`).
- **Strict Privacy**: Zero telemetry; all memories stay in the resolved local app-data directory, and secrets live in OS-backed secure storage (DPAPI / Keyring).
- **MVP Scope Boundary**: Phases 1–3 deliver the Desktop Companion Core (`packages/contracts/`, `backend/`, `desktop/`). Chat satellites (Discord/Telegram/Twitch), mobile clients, and optional external bridges are deferred to Phase 4+.

## Brand Commitments

- **Name**: Aiko (never refer to the companion persona as "Vivian" in product copy or system prompts).
- **Visual Identity**: Warm Cyber-Sakura & Tactile Minimalist UI. Crisp readable typography, tactile 1px hairline borders, directional overhead shadows, and restraint—avoiding neon purple AI halos and gradient-clipped headings.
- **Voice & Tone**: Warm, intelligent, playful, encouraging, and honest.

## Product Principles

1. **Local & Autonomous**: The companion belongs to the user and runs independently on their hardware.
2. **Physicality & Presence**: An animated character that breathes, reacts smoothly at 60 FPS, and speaks naturally in sync with streamed replies.
3. **Impeccable Craft**: Intentional typography, WCAG AA contrast, tactile depth, and zero generic AI UI slop.
4. **Zero-Trust Simplicity**: Single-command setup via `uv` and Tauri with no split-brain config files or unauthenticated admin endpoints.

## Accessibility & Inclusion

- Functional typography floor: Minimum `11px` for metadata/labels, `13–15px` for interactive controls and chat messages.
- High-contrast color tokens adhering to WCAG AA (`>= 4.5:1` body text) on dark slate surfaces.
- Screen reader live announcements for thinking, response, and HITL confirmation events.
- Full keyboard navigation and hotkeys (`Ctrl+Shift+D` diagnostics, `F1` sidebar, `Escape` dismiss overlays).
