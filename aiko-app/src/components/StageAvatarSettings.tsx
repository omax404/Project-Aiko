import React from 'react';
import { Monitor, RotateCcw, ScanFace } from 'lucide-react';
import type { PhosphorPreset } from '../animation/crtDitherFilter';
import {
  DEFAULT_STAGE_AVATAR,
  STAGE_AVATAR_LIMITS,
  StageAvatar,
  setStageAvatar,
  useStageAvatar,
} from '../stageAvatar';

const PHOSPHOR_PRESETS: ReadonlyArray<{ id: PhosphorPreset; label: string; dot: string }> = [
  { id: 'auto', label: 'Auto Mood', dot: '#b49bf0' },
  { id: 'katana-cyan', label: 'Katana Cyan', dot: '#bdfaf0' },
  { id: 'aiko-lavender', label: 'Aiko Lavender', dot: '#d1adff' },
  { id: 'amber-crt', label: 'Amber CRT', dot: '#ffc76b' },
];

/** Appearance-tab section: 2D model size, position, and CRT Dot-Matrix display controls. */
export const StageAvatarSettings: React.FC = () => {
  const avatar = useStageAvatar();
  const L = STAGE_AVATAR_LIMITS;

  const update = (patch: Partial<StageAvatar>) => setStageAvatar({ ...avatar, ...patch });

  const slider = (
    label: string,
    value: number,
    display: string,
    limits: { min: number; max: number; step: number },
    onChange: (v: number) => void,
  ) => (
    <div className="flex flex-col gap-1">
      <div className="flex justify-between text-[11px] text-[#9a8f7e]">
        <span>{label}</span>
        <span className="font-mono text-[var(--accent)]">{display}</span>
      </div>
      <input
        type="range"
        min={limits.min}
        max={limits.max}
        step={limits.step}
        value={value}
        onChange={(e) => onChange(parseFloat(e.target.value))}
        className="w-full accent-[var(--accent)]"
        aria-label={label}
      />
    </div>
  );

  return (
    <div className="flex flex-col gap-3 p-3 rounded-lg bg-[var(--bg-base)] border border-white/[0.06]">
      <div className="flex items-center justify-between">
        <label className="text-[12px] font-medium text-[#9a8f7e]">2D Model Display & Position</label>
        <button
          type="button"
          onClick={() => setStageAvatar({ ...DEFAULT_STAGE_AVATAR })}
          className="flex items-center gap-1 text-[11px] text-[#9a8f7e] hover:text-[var(--accent)]"
          title="Reset avatar settings"
        >
          <RotateCcw size={12} /> Reset
        </button>
      </div>

      {/* Avatar Render Mode */}
      <div className="grid grid-cols-2 gap-2">
        <button
          type="button"
          onClick={() => update({ renderMode: 'live2d' })}
          className={`flex items-center justify-center gap-1.5 px-2.5 py-2 rounded-lg border text-[12px] font-medium transition-all ${
            avatar.renderMode === 'live2d'
              ? 'border-[var(--accent)]/60 bg-[var(--accent)]/15 text-[#f0ebe3]'
              : 'border-white/[0.06] bg-white/[0.02] text-[#9a8f7e] hover:text-[#f0ebe3]'
          }`}
          aria-pressed={avatar.renderMode === 'live2d'}
        >
          <ScanFace size={13} /> Full Live2D
        </button>
        <button
          type="button"
          onClick={() => update({ renderMode: 'crt-dither' })}
          className={`flex items-center justify-center gap-1.5 px-2.5 py-2 rounded-lg border text-[12px] font-medium transition-all ${
            avatar.renderMode === 'crt-dither'
              ? 'border-[var(--accent)]/60 bg-[var(--accent)]/15 text-[#f0ebe3]'
              : 'border-white/[0.06] bg-white/[0.02] text-[#9a8f7e] hover:text-[#f0ebe3]'
          }`}
          aria-pressed={avatar.renderMode === 'crt-dither'}
        >
          <Monitor size={13} /> CRT Dot-Matrix
        </button>
      </div>

      {/* CRT Dot-Matrix Shader Tuning */}
      {avatar.renderMode === 'crt-dither' && (
        <div className="flex flex-col gap-2.5 p-2.5 rounded-lg bg-[#120e1a]/90 border border-[var(--accent)]/20">
          <div className="flex flex-col gap-1.5">
            <span className="text-[11px] text-[#9a8f7e]">Phosphor Tint</span>
            <div className="grid grid-cols-2 gap-1.5">
              {PHOSPHOR_PRESETS.map((preset) => (
                <button
                  key={preset.id}
                  type="button"
                  onClick={() => update({ crtPhosphor: preset.id })}
                  className={`flex items-center gap-2 px-2 py-1.5 rounded-md border text-[11px] transition-all ${
                    avatar.crtPhosphor === preset.id
                      ? 'border-emerald-400/50 bg-emerald-400/10 text-[#f0ebe3]'
                      : 'border-white/[0.06] bg-white/[0.02] text-[#9a8f7e] hover:text-[#f0ebe3]'
                  }`}
                >
                  <span
                    className="w-2.5 h-2.5 rounded-full shrink-0"
                    style={{ background: preset.dot }}
                  />
                  <span className="truncate">{preset.label}</span>
                </button>
              ))}
            </div>
          </div>

          {slider(
            'Dot Size',
            avatar.crtCellSize,
            `${avatar.crtCellSize.toFixed(1)} px`,
            L.crtCellSize,
            (v) => update({ crtCellSize: v }),
          )}
          {slider(
            'Contrast Boost',
            avatar.crtContrast,
            `${avatar.crtContrast.toFixed(2)}×`,
            L.crtContrast,
            (v) => update({ crtContrast: v }),
          )}
          {slider(
            'Bayer Dither Mix',
            avatar.crtDitherMix,
            `${Math.round(avatar.crtDitherMix * 100)}%`,
            L.crtDitherMix,
            (v) => update({ crtDitherMix: v }),
          )}
        </div>
      )}

      {slider('Size', avatar.scale, `${Math.round(avatar.scale * 100)}%`, L.scale, (v) => update({ scale: v }))}
      {slider(
        'Horizontal (left / right)',
        avatar.x,
        avatar.x === 0 ? 'center' : `${avatar.x > 0 ? '→' : '←'} ${Math.abs(avatar.x)}px`,
        L.x,
        (v) => update({ x: v }),
      )}
      {slider(
        'Vertical (up / down)',
        avatar.y,
        avatar.y === 0 ? 'center' : `${avatar.y > 0 ? '↓' : '↑'} ${Math.abs(avatar.y)}px`,
        L.y,
        (v) => update({ y: v }),
      )}

      <span className="text-[10px] text-[#5a5248] uppercase tracking-tight">
        Applies live without reloading. Use Reset to restore defaults.
      </span>
    </div>
  );
};
