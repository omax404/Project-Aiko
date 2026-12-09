---
name: Project Aiko
description: Devoted Neural Companion — Warm Cyber-Sakura & Tactile Minimalist UI
colors:
  primary: "#b49bf0"
  primary-hover: "#c8b4f8"
  primary-deep: "#8e6ed6"
  neutral-bg: "#0b0a10"
  neutral-surface: "#14121b"
  neutral-elevated: "#1b1825"
  neutral-card: "#181521"
  neutral-border: "rgba(247, 244, 252, 0.08)"
  neutral-border-subtle: "rgba(247, 244, 252, 0.04)"
  text-high: "#f7f4fc"
  text-medium: "#c5bdd4"
  text-muted: "#948aab"
  text-subtle: "#73688b"
  status-online: "#34d399"
  status-warn: "#fbbf24"
  status-err: "#f87171"
typography:
  display:
    fontFamily: "'Sora', system-ui, -apple-system, sans-serif"
    fontSize: "2.75rem"
    fontWeight: 700
    lineHeight: 1.15
    letterSpacing: "-0.03em"
  headline:
    fontFamily: "'Sora', system-ui, -apple-system, sans-serif"
    fontSize: "1.75rem"
    fontWeight: 600
    lineHeight: 1.25
    letterSpacing: "-0.02em"
  title-lg:
    fontFamily: "'Sora', system-ui, -apple-system, sans-serif"
    fontSize: "1.25rem"
    fontWeight: 600
    lineHeight: 1.3
    letterSpacing: "-0.01em"
  title:
    fontFamily: "'DM Sans', system-ui, -apple-system, sans-serif"
    fontSize: "1.125rem"
    fontWeight: 600
    lineHeight: 1.35
    letterSpacing: "-0.01em"
  body-lg:
    fontFamily: "'DM Sans', system-ui, -apple-system, sans-serif"
    fontSize: "1rem"
    fontWeight: 400
    lineHeight: 1.55
    letterSpacing: "0em"
  body:
    fontFamily: "'DM Sans', system-ui, -apple-system, sans-serif"
    fontSize: "0.9375rem"
    fontWeight: 400
    lineHeight: 1.55
    letterSpacing: "0em"
  body-sm:
    fontFamily: "'DM Sans', system-ui, -apple-system, sans-serif"
    fontSize: "0.875rem"
    fontWeight: 400
    lineHeight: 1.5
    letterSpacing: "0em"
  label:
    fontFamily: "'DM Sans', system-ui, -apple-system, sans-serif"
    fontSize: "0.75rem"
    fontWeight: 500
    lineHeight: 1.4
    letterSpacing: "0.02em"
  code:
    fontFamily: "'JetBrains Mono', ui-monospace, monospace"
    fontSize: "0.8125rem"
    fontWeight: 400
    lineHeight: 1.5
    letterSpacing: "0em"
rounded:
  sm: "6px"
  md: "10px"
  lg: "16px"
  xl: "24px"
  full: "9999px"
spacing:
  xs: "4px"
  sm: "8px"
  md: "16px"
  lg: "24px"
  xl: "32px"
  2xl: "48px"
components:
  button-primary:
    backgroundColor: "{colors.primary}"
    textColor: "{colors.neutral-bg}"
    rounded: "{rounded.md}"
    padding: "10px 20px"
  button-primary-hover:
    backgroundColor: "{colors.primary-hover}"
  button-secondary:
    backgroundColor: "{colors.neutral-elevated}"
    textColor: "{colors.text-high}"
    rounded: "{rounded.md}"
    padding: "10px 18px"
  card-base:
    backgroundColor: "{colors.neutral-card}"
    rounded: "{rounded.lg}"
    padding: "20px"
---

## Overview

Project Aiko's visual language is **Warm Cyber-Sakura & Tactile Minimalist**. It rejects common AI tropes: neon purple chromatic halos, decorative tiled grids, gradient-masked headings, and unreadable micro-labels below `11px`. Instead, it balances high-clarity typography with physical tactile depth, subtle organic warmth, and accessible contrast.

## Colors

- **Primary Accent (`#b49bf0`)**: Intentional warm wisteria/sakura violet used sparingly for active tabs, focus indicators, and primary actions.
- **Deep Slate Backgrounds (`#0b0a10` -> `#14121b` -> `#1b1825`)**: Neutral deep carbon surfaces creating natural depth without saturated purple backwashes.
- **Text & Contrast Contracts**:
  - `text-high` (`#f7f4fc`): Primary reading ink (~14:1 contrast against base surfaces).
  - `text-medium` (`#c5bdd4`): Secondary descriptions and body paragraphs (~8:1 contrast).
  - `text-muted` (`#948aab`): Metadata, timestamps, and status labels (~5:1 contrast, exceeding WCAG AA 4.5:1).
  - Minimum functional text size: **`11px`**; minimum body/chat text size: **`14px`–`15px`**.

## Typography

- **Display & Headings**: `Sora` (self-hosted or clean geometric fallback), rendered in solid high-contrast ink with zero gradient clipping.
- **Body & Controls**: `DM Sans`, crisp readability with `1.5–1.55` line height and clean optical tracking.
- **Technical & Metrics**: `JetBrains Mono` with tabular numerals for diagnostics, telemetry, and code blocks.

## Layout

- Desktop App operates in two responsive modes:
  1. **Full Workspace**: Balanced 3-zone layout (Collapsible Session Sidebar, Live2D Character Stage, Chat & Action/Diagnostic Dock).
  2. **Floating Companion (Pet Mode)**: Compact transparent always-on-top viewport housing the Live2D model and minimal HUD controls.
- Consistent spacing rhythm built on multiples of `4px` / `8px`.

## Elevation & Depth

- **Tactile Borders**: `1px` crisp hairlines (`rgba(247, 244, 252, 0.08)`) define boundaries rather than glow halos.
- **Directional Shadows**: Neutral vertical drop-shadows (`box-shadow: 0 10px 30px rgba(0, 0, 0, 0.45)`) simulating overhead light.
- Zero-offset chromatic halos (such as `box-shadow: 0 0 20px #9b6bff`) are banned.

## Shapes

- Smooth squircle radius progression:
  - Small tags/badges: `6px`
  - Action buttons and inputs: `10px`
  - Component cards and dialogs: `16px`–`24px`
- Consistent nesting: outer radius equals inner radius plus padding.

## Components

- **Action Buttons**: Solid tactile fills with crisp hover/focus transitions (`140ms cubic-bezier(0.16, 1, 0.3, 1)`).
- **Status Pills**: Steady green/amber/red indicators paired with clear semantic text (no decorative infinite pulsing dots).
- **Diagnostics & Audit Cards**: Monospace tabular telemetry with explicit 1-click remediation or undo controls.

## Do's and Don'ts

### Do
- Use solid crisp ink (`#f7f4fc`) on headings for maximum legibility.
- Keep all interactive labels, badges, and metadata at `11px` (`0.6875rem`) or larger.
- Style browser/webview defaults (selection, carets, custom scrollbars, focus rings) from the palette tokens.
- Keep 60 FPS animation/audio ticks out of React state.

### Don't
- Don't use `background-clip: text` gradient fills on headings.
- Don't use decorative tiled grid backgrounds or noise overlays.
- Don't use zero-offset neon glow halos or inline `style={{...}}` sprawl.
- Don't invent competing color palettes (`#e8a87c` gold, `#C9A8D9` legacy lavender, or pink-500).
