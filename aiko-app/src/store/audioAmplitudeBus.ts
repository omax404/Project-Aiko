/**
 * Zero-re-render 60fps audio amplitude bus isolating lip-sync telemetry
 * from React/Zustand state trees while feeding Live2D directly on every frame.
 */

export type AmplitudeListener = (amplitude: number) => void;

export class AudioAmplitudeBus {
  private current = 0;
  private listeners = new Set<AmplitudeListener>();

  push(amplitude: number): void {
    const clamped = Math.max(0, Math.min(1, Number.isFinite(amplitude) ? amplitude : 0));
    this.current = clamped;
    for (const listener of this.listeners) {
      listener(clamped);
    }
  }

  getCurrent(): number {
    return this.current;
  }

  subscribe(listener: AmplitudeListener): () => void {
    this.listeners.add(listener);
    return () => {
      this.listeners.delete(listener);
    };
  }

  reset(): void {
    this.push(0);
  }
}

export const amplitudeBus = new AudioAmplitudeBus();

export function buildV3Envelope(
  type: string,
  payload: Record<string, unknown>,
  sessionId?: string | null
): string {
  const msgId =
    typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function'
      ? crypto.randomUUID()
      : `msg-${Date.now()}-${Math.random().toString(16).slice(2, 10)}`;
  return JSON.stringify({
    msg_id: msgId,
    timestamp: Date.now() / 1000,
    type,
    session_id: sessionId ?? null,
    payload,
  });
}
