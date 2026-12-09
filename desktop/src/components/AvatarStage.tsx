import { useEffect, useRef } from 'react';
import { amplitudeBus } from '../lib/audioAmplitudeBus';
import { useAikoStore } from '../store/useAikoStore';

const CHEMICAL_KEYS = [
  'dopamine',
  'serotonin',
  'oxytocin',
  'cortisol',
  'adrenaline',
  'melatonin',
] as const;

export function AvatarStage() {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const emotion = useAikoStore((s) => s.emotion);
  const emotionRef = useRef(emotion);
  emotionRef.current = emotion;

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) {
      return;
    }
    const ctx = canvas.getContext('2d');
    if (!ctx) {
      return;
    }

    let latestAmp = amplitudeBus.getCurrent();
    let smoothedAmp = latestAmp;
    const unsubscribe = amplitudeBus.subscribe((amp) => {
      latestAmp = amp;
    });

    let rafId = 0;
    let phase = 0;

    const render = () => {
      phase += 0.025;
      smoothedAmp += (latestAmp - smoothedAmp) * 0.22;

      const width = canvas.width;
      const height = canvas.height;
      const cx = width / 2;
      const cy = height / 2;
      const baseRadius = Math.min(width, height) * 0.24;
      const breath = Math.sin(phase) * 4;
      const radius = baseRadius + breath + smoothedAmp * 26;

      ctx.clearRect(0, 0, width, height);

      // Subtle layered lavender-sakura orbital rings (no harsh neon bloom)
      ctx.strokeStyle = 'rgba(180, 155, 240, 0.22)';
      ctx.lineWidth = 1.5;
      ctx.beginPath();
      ctx.arc(cx, cy, radius + 24, 0, Math.PI * 2);
      ctx.stroke();

      ctx.strokeStyle = emotionRef.current.is_flushing
        ? 'rgba(240, 163, 200, 0.45)'
        : 'rgba(180, 155, 240, 0.35)';
      ctx.lineWidth = 2;
      ctx.beginPath();
      ctx.arc(cx, cy, radius + 10, phase * 0.4, phase * 0.4 + Math.PI * 1.45);
      ctx.stroke();

      // Core Warm Cyber-Sakura presence orb
      const grad = ctx.createRadialGradient(cx - 12, cy - 16, 8, cx, cy, radius);
      grad.addColorStop(0, '#f3effa');
      grad.addColorStop(0.42, '#b49bf0');
      grad.addColorStop(1, '#31264f');
      ctx.fillStyle = grad;
      ctx.beginPath();
      ctx.arc(cx, cy, radius, 0, Math.PI * 2);
      ctx.fill();

      // Lip-sync aperture indicator driven solely by AudioAmplitudeBus
      const mouthWidth = 22 + smoothedAmp * 18;
      const mouthHeight = 3 + smoothedAmp * 18;
      ctx.fillStyle = '#0b0a10';
      ctx.beginPath();
      ctx.ellipse(cx, cy + radius * 0.28, mouthWidth / 2, mouthHeight / 2, 0, 0, Math.PI * 2);
      ctx.fill();

      rafId = window.requestAnimationFrame(render);
    };

    rafId = window.requestAnimationFrame(render);
    return () => {
      window.cancelAnimationFrame(rafId);
      unsubscribe();
    };
  }, []);

  return (
    <aside className="stage-column" aria-label="Aiko companion stage">
      <div className="stage-canvas-frame">
        <canvas
          ref={canvasRef}
          className="stage-canvas"
          width={340}
          height={340}
          aria-label={`Aiko avatar expressing ${emotion.dominant_emotion}`}
        />
      </div>

      <section className="emotion-card" aria-label="Authoritative emotional state">
        <div className="emotion-header">
          <span className="form-label">Server Mood Authority</span>
          <span className="emotion-badge">
            {emotion.dominant_emotion}
            {emotion.is_flushing ? ' · flushing' : ''}
          </span>
        </div>

        <div className="chem-grid">
          {CHEMICAL_KEYS.map((axis) => {
            const pct = Math.round(emotion.chemicals[axis] * 100);
            return (
              <div key={axis} className="chem-row">
                <div className="chem-label">
                  <span>{axis}</span>
                  <span>{pct}%</span>
                </div>
                <progress className="chem-track" max={100} value={pct} aria-label={axis} />
              </div>
            );
          })}
        </div>
      </section>
    </aside>
  );
}
