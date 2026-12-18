import { useEffect, useState } from 'react';
import { z } from 'zod';
import type { PhosphorPreset } from './animation/crtDitherFilter';

export type AvatarRenderMode = 'live2d' | 'crt-dither';

/**
 * Size, position, and display shader settings of the Live2D model on stage.
 * Validated with Zod and persisted in local storage so changes apply live at 60 fps.
 */
export const StageAvatarSchema = z.object({
  scale: z.number().min(0.4).max(2.2),
  x: z.number().min(-600).max(600),
  y: z.number().min(-600).max(600),
  renderMode: z.enum(['live2d', 'crt-dither']),
  crtCellSize: z.number().min(1.5).max(8),
  crtContrast: z.number().min(1.0).max(2.0),
  crtDitherMix: z.number().min(0).max(1),
  crtPhosphor: z.enum(['auto', 'katana-cyan', 'aiko-lavender', 'amber-crt']),
});

export type StageAvatar = {
  scale: number;
  x: number;
  y: number;
  renderMode: AvatarRenderMode;
  crtCellSize: number;
  crtContrast: number;
  crtDitherMix: number;
  crtPhosphor: PhosphorPreset;
};

export const DEFAULT_STAGE_AVATAR: StageAvatar = {
  scale: 1,
  x: 0,
  y: 0,
  renderMode: 'live2d',
  crtCellSize: 2.0,
  crtContrast: 1.4,
  crtDitherMix: 0.85,
  crtPhosphor: 'auto',
};

export const STAGE_AVATAR_LIMITS = {
  scale: { min: 0.4, max: 2.2, step: 0.05 },
  x: { min: -600, max: 600, step: 10 },
  y: { min: -600, max: 600, step: 10 },
  crtCellSize: { min: 1.5, max: 8, step: 0.25 },
  crtContrast: { min: 1.0, max: 2.0, step: 0.05 },
  crtDitherMix: { min: 0, max: 1, step: 0.05 },
};

const KEY = 'aiko.stageAvatar.v1';
const EVENT = 'aiko-stage-avatar-change';

function clamp(v: unknown, min: number, max: number, fallback: number): number {
  const n = typeof v === 'number' && Number.isFinite(v) ? v : fallback;
  return Math.min(max, Math.max(min, n));
}

export function normalizeStageAvatar(raw: Partial<StageAvatar> | null | undefined): StageAvatar {
  const L = STAGE_AVATAR_LIMITS;
  const candidate = {
    scale: clamp(raw?.scale, L.scale.min, L.scale.max, DEFAULT_STAGE_AVATAR.scale),
    x: clamp(raw?.x, L.x.min, L.x.max, DEFAULT_STAGE_AVATAR.x),
    y: clamp(raw?.y, L.y.min, L.y.max, DEFAULT_STAGE_AVATAR.y),
    renderMode: raw?.renderMode === 'crt-dither' ? 'crt-dither' : DEFAULT_STAGE_AVATAR.renderMode,
    crtCellSize: clamp(raw?.crtCellSize, L.crtCellSize.min, L.crtCellSize.max, DEFAULT_STAGE_AVATAR.crtCellSize),
    crtContrast: clamp(raw?.crtContrast, L.crtContrast.min, L.crtContrast.max, DEFAULT_STAGE_AVATAR.crtContrast),
    crtDitherMix: clamp(raw?.crtDitherMix, L.crtDitherMix.min, L.crtDitherMix.max, DEFAULT_STAGE_AVATAR.crtDitherMix),
    crtPhosphor:
      raw?.crtPhosphor === 'katana-cyan' ||
      raw?.crtPhosphor === 'aiko-lavender' ||
      raw?.crtPhosphor === 'amber-crt' ||
      raw?.crtPhosphor === 'auto'
        ? raw.crtPhosphor
        : DEFAULT_STAGE_AVATAR.crtPhosphor,
  };
  return StageAvatarSchema.parse(candidate);
}

function load(): StageAvatar {
  try {
    const raw = localStorage.getItem(KEY);
    if (raw) return normalizeStageAvatar(JSON.parse(raw));
  } catch (_) {
    /* ignore corrupt / unavailable storage */
  }
  return { ...DEFAULT_STAGE_AVATAR };
}

let current: StageAvatar = load();

export function getStageAvatar(): StageAvatar {
  return current;
}

export function setStageAvatar(next: Partial<StageAvatar>): void {
  current = normalizeStageAvatar({ ...current, ...next });
  window.dispatchEvent(new Event(EVENT));
  try {
    localStorage.setItem(KEY, JSON.stringify(current));
  } catch (_) {
    /* still applied for this session */
  }
}

export function useStageAvatar(): StageAvatar {
  const [value, setValue] = useState<StageAvatar>(current);
  useEffect(() => {
    const onChange = () => setValue({ ...current });
    window.addEventListener(EVENT, onChange);
    return () => window.removeEventListener(EVENT, onChange);
  }, []);
  return value;
}
