import { describe, expect, it } from 'vitest';
import { AudioAmplitudeBus, buildV3Envelope } from '../store/audioAmplitudeBus';

describe('v3 protocol bridge & 60fps AudioAmplitudeBus', () => {
  it('builds canonical RealtimeEnvelope JSON frames', () => {
    const raw = buildV3Envelope('chat', { text: 'Hello Aiko', attachments: [] }, 'sess-42');
    const parsed = JSON.parse(raw);
    expect(parsed.type).toBe('chat');
    expect(parsed.session_id).toBe('sess-42');
    expect(typeof parsed.msg_id).toBe('string');
    expect(typeof parsed.timestamp).toBe('number');
    expect(parsed.payload).toEqual({ text: 'Hello Aiko', attachments: [] });
  });

  it('clamps and dispatches lip-sync amplitude without React state updates', () => {
    const bus = new AudioAmplitudeBus();
    const seen: number[] = [];
    const unsub = bus.subscribe((v) => seen.push(v));

    bus.push(0.62);
    bus.push(4.0);
    bus.push(-0.2);
    unsub();
    bus.push(0.8);

    expect(seen).toEqual([0.62, 1, 0]);
    expect(bus.getCurrent()).toBe(0.8);
  });
});
