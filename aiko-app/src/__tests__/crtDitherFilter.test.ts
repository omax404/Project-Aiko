import { describe, expect, it } from 'vitest';
import { PHOSPHOR_TINTS, resolveMoodPhosphorTint } from '../animation/crtDitherFilter';
import { DEFAULT_STAGE_AVATAR, normalizeStageAvatar } from '../stageAvatar';

describe('CRT halftone / Bayer dither filter & stageAvatar settings', () => {
  it('maps moods and active thinking/streaming states to the expected phosphor tints', () => {
    expect(
      resolveMoodPhosphorTint({
        preset: 'katana-cyan',
        isThinking: true,
        isStreaming: false,
        emotion: 'angry',
      }),
    ).toEqual(PHOSPHOR_TINTS['katana-cyan']);

    expect(
      resolveMoodPhosphorTint({
        preset: 'auto',
        isThinking: true,
        isStreaming: false,
        emotion: 'neutral',
      }),
    ).toEqual(PHOSPHOR_TINTS['amber-crt']);

    expect(
      resolveMoodPhosphorTint({
        preset: 'auto',
        isThinking: false,
        isStreaming: false,
        emotion: 'happy',
        chemicals: { dopamine: 0.8 },
      }),
    ).toEqual(PHOSPHOR_TINTS['aiko-lavender']);

    expect(
      resolveMoodPhosphorTint({
        preset: 'auto',
        isThinking: false,
        isStreaming: false,
        emotion: 'neutral',
        chemicals: { cortisol: 0.72 },
      }),
    ).toEqual(PHOSPHOR_TINTS.flustered);

    expect(
      resolveMoodPhosphorTint({
        preset: 'auto',
        isThinking: false,
        isStreaming: false,
        emotion: 'neutral',
      }),
    ).toEqual(PHOSPHOR_TINTS['katana-cyan']);
  });

  it('normalizes and clamps StageAvatar CRT settings safely via Zod', () => {
    const clean = normalizeStageAvatar({
      renderMode: 'crt-dither',
      crtCellSize: 12,
      crtContrast: 0.2,
      crtDitherMix: 2.5,
      crtPhosphor: 'amber-crt',
    });

    expect(clean.renderMode).toBe('crt-dither');
    expect(clean.crtCellSize).toBe(8);
    expect(clean.crtContrast).toBe(1.0);
    expect(clean.crtDitherMix).toBe(1);
    expect(clean.crtPhosphor).toBe('amber-crt');

    const fallback = normalizeStageAvatar(undefined);
    expect(fallback).toEqual(DEFAULT_STAGE_AVATAR);
  });
});
