/**
 * Zero-re-render 60fps audio amplitude bus isolating lip-sync telemetry
 * from React/Zustand state trees.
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
