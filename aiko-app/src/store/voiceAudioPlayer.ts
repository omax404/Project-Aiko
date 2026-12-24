/**
 * Real-time WebAudio streaming player for Aiko's voice output (ElevenLabs MP3 & PCM16).
 * Feeds live 60 fps RMS amplitude from an AnalyserNode directly into `amplitudeBus`
 * with zero React re-renders, and supports instant barge-in interruption.
 */

import { amplitudeBus } from './audioAmplitudeBus';

interface QueuedClip {
  dataB64: string;
  mimeType: string;
}

type TalkingListener = (talking: boolean) => void;

function decodeBase64ToBytes(b64: string): Uint8Array {
  const binary = atob(b64);
  const bytes = new Uint8Array(binary.length);
  for (let i = 0; i < binary.length; i += 1) {
    bytes[i] = binary.charCodeAt(i);
  }
  return bytes;
}

function parseSampleRate(mimeType: string): number {
  const match = mimeType.match(/rate=(\d+)/i);
  const parsed = match?.[1] ? Number.parseInt(match[1], 10) : 24000;
  return Number.isFinite(parsed) && parsed >= 8000 && parsed <= 96000 ? parsed : 24000;
}

class VoiceAudioPlayer {
  private ctx: AudioContext | null = null;
  private analyser: AnalyserNode | null = null;
  private gain: GainNode | null = null;
  private activeSource: AudioBufferSourceNode | null = null;
  private queue: QueuedClip[] = [];
  private isPlaying = false;
  private muted = false;
  private rafId: number | null = null;
  private timeData: Uint8Array<ArrayBuffer> | null = null;
  private talkingListener: TalkingListener | null = null;
  private generation = 0;

  public setTalkingListener(listener: TalkingListener | null): void {
    this.talkingListener = listener;
  }

  public setMuted(muted: boolean): void {
    this.muted = muted;
    if (this.gain && this.ctx) {
      this.gain.gain.setValueAtTime(muted ? 0 : 1, this.ctx.currentTime);
    }
    if (muted) {
      this.interrupt();
    }
  }

  public isMuted(): boolean {
    return this.muted;
  }

  public enqueue(dataB64: string, mimeType: string): void {
    if (this.muted || !dataB64) return;
    this.queue.push({ dataB64, mimeType });
    if (!this.isPlaying) {
      void this.drainNext();
    }
  }

  /** Instant barge-in: stop active speech, drop queued chunks, and silence lip-sync. */
  public interrupt(): void {
    this.generation += 1;
    this.queue = [];
    if (this.activeSource) {
      try {
        this.activeSource.onended = null;
        this.activeSource.stop();
        this.activeSource.disconnect();
      } catch {
        /* source may have already finished */
      }
      this.activeSource = null;
    }
    this.isPlaying = false;
    this.stopMeter();
    amplitudeBus.push(0);
    this.talkingListener?.(false);
  }

  private ensureContext(): AudioContext | null {
    if (typeof window === 'undefined') return null;
    if (!this.ctx) {
      const AudioCtx = window.AudioContext || (window as any).webkitAudioContext;
      if (!AudioCtx) return null;
      this.ctx = new AudioCtx();
      this.analyser = this.ctx.createAnalyser();
      this.analyser.fftSize = 256;
      this.analyser.smoothingTimeConstant = 0.55;
      this.gain = this.ctx.createGain();
      this.gain.gain.value = this.muted ? 0 : 1;
      this.analyser.connect(this.gain);
      this.gain.connect(this.ctx.destination);
      this.timeData = new Uint8Array(new ArrayBuffer(this.analyser.frequencyBinCount));
    }
    if (this.ctx.state === 'suspended') {
      void this.ctx.resume().catch(() => {});
    }
    return this.ctx;
  }

  private startMeter(): void {
    if (this.rafId !== null || typeof window === 'undefined') return;
    const tick = () => {
      if (!this.isPlaying || !this.analyser || !this.timeData) {
        this.rafId = null;
        amplitudeBus.push(0);
        return;
      }
      this.analyser.getByteTimeDomainData(this.timeData);
      let sumSq = 0;
      for (let i = 0; i < this.timeData.length; i += 1) {
        const centered = ((this.timeData[i] ?? 128) - 128) / 128;
        sumSq += centered * centered;
      }
      const rms = Math.sqrt(sumSq / this.timeData.length);
      // Boost gentle speech RMS cleanly into 0..1 lip-sync range
      amplitudeBus.push(Math.min(1, rms * 3.2));
      this.rafId = window.requestAnimationFrame(tick);
    };
    this.rafId = window.requestAnimationFrame(tick);
  }

  private stopMeter(): void {
    if (this.rafId !== null && typeof window !== 'undefined') {
      window.cancelAnimationFrame(this.rafId);
      this.rafId = null;
    }
  }

  private async decodeClip(ctx: AudioContext, clip: QueuedClip): Promise<AudioBuffer | null> {
    const bytes = decodeBase64ToBytes(clip.dataB64);
    if (bytes.byteLength === 0) return null;

    if (clip.mimeType.toLowerCase().includes('pcm')) {
      const sampleCount = Math.floor(bytes.byteLength / 2);
      if (sampleCount <= 0) return null;
      const sampleRate = parseSampleRate(clip.mimeType);
      const buffer = ctx.createBuffer(1, sampleCount, sampleRate);
      const channel = buffer.getChannelData(0);
      const view = new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength);
      for (let i = 0; i < sampleCount; i += 1) {
        channel[i] = view.getInt16(i * 2, true) / 32768;
      }
      return buffer;
    }

    const arrayCopy = bytes.buffer.slice(bytes.byteOffset, bytes.byteOffset + bytes.byteLength);
    return await ctx.decodeAudioData(arrayCopy as ArrayBuffer);
  }

  private async drainNext(): Promise<void> {
    const myGen = this.generation;
    const next = this.queue.shift();
    if (!next) {
      this.isPlaying = false;
      this.stopMeter();
      amplitudeBus.push(0);
      this.talkingListener?.(false);
      return;
    }

    const ctx = this.ensureContext();
    if (!ctx || !this.analyser) {
      this.queue = [];
      this.isPlaying = false;
      return;
    }

    this.isPlaying = true;
    this.talkingListener?.(true);

    try {
      const buffer = await this.decodeClip(ctx, next);
      if (myGen !== this.generation) return;
      if (!buffer) {
        void this.drainNext();
        return;
      }

      const source = ctx.createBufferSource();
      source.buffer = buffer;
      source.connect(this.analyser);
      this.activeSource = source;
      this.startMeter();

      source.onended = () => {
        if (this.activeSource === source) {
          this.activeSource = null;
        }
        if (myGen === this.generation) {
          void this.drainNext();
        }
      };
      source.start(0);
    } catch (err) {
      console.warn('[VoiceAudioPlayer] Failed to decode/play chunk:', err);
      if (myGen === this.generation) {
        void this.drainNext();
      }
    }
  }
}

export const voiceAudioPlayer = new VoiceAudioPlayer();
