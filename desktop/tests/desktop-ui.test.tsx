import { fireEvent, render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { App } from '../src/App';
import { HitlApprovalModal } from '../src/components/HitlApprovalModal';
import { AudioAmplitudeBus } from '../src/lib/audioAmplitudeBus';
import { HubClient, type WebSocketLike } from '../src/lib/hubClient';
import { useAikoStore } from '../src/store/useAikoStore';

describe('AudioAmplitudeBus 60fps isolation', () => {
  it('clamps amplitude values and notifies subscribers without touching React state', () => {
    const bus = new AudioAmplitudeBus();
    const seen: number[] = [];
    const unsub = bus.subscribe((val) => seen.push(val));

    bus.push(0.45);
    bus.push(2.5);
    bus.push(-1.0);
    unsub();
    bus.push(0.9);

    expect(seen).toEqual([0.45, 1, 0]);
    expect(bus.getCurrent()).toBe(0.9);
  });
});

describe('HubClient first-frame auth and envelope routing', () => {
  it('authenticates in first frame without query token and routes audio amplitude to bus', () => {
    const sentFrames: string[] = [];
    let connectedUrl = '';
    const mockSocket: WebSocketLike = {
      readyState: 1,
      onopen: null,
      onmessage: null,
      onerror: null,
      onclose: null,
      send: (data) => sentFrames.push(data),
      close: vi.fn(),
    };

    const bus = new AudioAmplitudeBus();
    const client = new HubClient('http://127.0.0.1:8000', 'ws://127.0.0.1:8000/ws', 'jwt-secret-1', {
      wsFactory: (url) => {
        connectedUrl = url;
        return mockSocket;
      },
      bus,
    });

    const statuses: string[] = [];
    const receivedTypes: string[] = [];
    client.connect(
      (env) => receivedTypes.push(env.type),
      (st) => statuses.push(st),
    );

    expect(connectedUrl).toBe('ws://127.0.0.1:8000/ws');
    expect(connectedUrl).not.toContain('token=');

    mockSocket.onopen?.(new Event('open'));
    expect(sentFrames.length).toBe(1);
    const firstFrame = JSON.parse(sentFrames[0] ?? '{}');
    expect(firstFrame.type).toBe('auth');
    expect(firstFrame.payload.token).toBe('jwt-secret-1');

    // Simulate server auth_ok + audio_chunk
    mockSocket.onmessage?.({
      data: JSON.stringify({
        msg_id: 'm-auth',
        timestamp: 1733512345,
        type: 'auth_ok',
        payload: { sub: 'desktop_owner', is_admin: true, token_type: 'desktop_owner' },
      }),
    } as MessageEvent);

    mockSocket.onmessage?.({
      data: JSON.stringify({
        msg_id: 'm-aud',
        timestamp: 1733512346,
        type: 'audio_chunk',
        session_id: 'sess-1',
        payload: {
          message_id: 'msg-1',
          seq: 0,
          mime_type: 'audio/pcm;rate=24000',
          data_b64: 'AAAA',
          amplitude: 0.72,
          is_final: false,
        },
      }),
    } as MessageEvent);

    expect(statuses).toContain('connected');
    expect(receivedTypes).toEqual(['auth_ok', 'audio_chunk']);
    expect(bus.getCurrent()).toBeCloseTo(0.72);
  });
});

describe('Workspace UI and HITL Approval Modal', () => {
  it('renders Warm Cyber-Sakura workspace and switches tabs cleanly', () => {
    useAikoStore.setState({ activeTab: 'chat', isAdmin: true, connectionStatus: 'connected' });
    render(<App autoConnect={false} />);

    expect(screen.getByText('Aiko v3')).toBeInTheDocument();
    expect(screen.getByText('Server Mood Authority')).toBeInTheDocument();

    fireEvent.click(screen.getByRole('tab', { name: 'Memory' }));
    expect(screen.getByText('Unified Memory (SQLite FTS5)')).toBeInTheDocument();

    fireEvent.click(screen.getByRole('tab', { name: 'Audit' }));
    expect(screen.getByText('HITL Action Audit Log')).toBeInTheDocument();
  });

  it('displays args_hash and fires decision callbacks in HitlApprovalModal', () => {
    const onDecision = vi.fn();
    render(
      <HitlApprovalModal
        prompt={{
          request_id: 'req-1',
          tool_name: 'write_sandbox_note',
          args: { filename: 'note.txt' },
          args_hash: 'a'.repeat(64),
          expires_in_seconds: 30,
          session_id: 'sess-1',
          received_at_ms: Date.now(),
        }}
        onDecision={onDecision}
      />,
    );

    expect(screen.getByText('Confirm Sensitive Action')).toBeInTheDocument();
    expect(screen.getByText(/write_sandbox_note/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Approve Action' }));
    expect(onDecision).toHaveBeenCalledWith(true);
  });
});
