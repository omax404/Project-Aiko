/**
 * Contract-validated REST + WebSocket client using first-frame auth handshake.
 * Never attaches JWT tokens to WebSocket query strings.
 */

import {
  ActionAuditRecordSchema,
  AppSettingsSchema,
  MemoryRecordSchema,
  MessageRecordSchema,
  RealtimeEnvelopeSchema,
  SessionSummarySchema,
  type AppSettings,
  type MemoryRecord,
  type RealtimeEnvelope,
} from '@aiko/contracts';
import { z } from 'zod';
import { amplitudeBus, type AudioAmplitudeBus } from './audioAmplitudeBus';

export type EnvelopeHandler = (envelope: RealtimeEnvelope) => void;
export type StatusHandler = (status: 'connecting' | 'connected' | 'disconnected' | 'error') => void;

export interface WebSocketLike {
  readyState: number;
  onopen: ((ev: Event) => void) | null;
  onmessage: ((ev: MessageEvent) => void) | null;
  onerror: ((ev: Event) => void) | null;
  onclose: ((ev: CloseEvent) => void) | null;
  send(data: string): void;
  close(code?: number, reason?: string): void;
}

export type WebSocketFactory = (url: string) => WebSocketLike;

function makeEnvelopeId(): string {
  if (typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function') {
    return crypto.randomUUID();
  }
  return `msg-${Date.now()}-${Math.random().toString(16).slice(2, 10)}`;
}

export class HubClient {
  private ws: WebSocketLike | null = null;
  private readonly wsFactory: WebSocketFactory;
  private readonly bus: AudioAmplitudeBus;

  constructor(
    private readonly baseUrl: string,
    private readonly wsUrl: string,
    private readonly token: string,
    options?: { wsFactory?: WebSocketFactory; bus?: AudioAmplitudeBus },
  ) {
    this.wsFactory = options?.wsFactory ?? ((url) => new WebSocket(url));
    this.bus = options?.bus ?? amplitudeBus;
  }

  connect(onEnvelope: EnvelopeHandler, onStatus: StatusHandler): void {
    this.disconnect();
    onStatus('connecting');
    // Strictly never include ?token= in URL
    const socket = this.wsFactory(this.wsUrl);
    this.ws = socket;

    socket.onopen = () => {
      this.sendEnvelope('auth', { token: this.token });
    };

    socket.onmessage = (event) => {
      if (typeof event.data !== 'string') {
        return;
      }
      let json: unknown;
      try {
        json = JSON.parse(event.data);
      } catch {
        return;
      }
      const parsed = RealtimeEnvelopeSchema.safeParse(json);
      if (!parsed.success) {
        return;
      }
      const env = parsed.data;
      if (env.type === 'auth_ok') {
        onStatus('connected');
      } else if (env.type === 'audio_chunk') {
        this.bus.push(env.payload.is_final ? 0 : env.payload.amplitude);
      }
      onEnvelope(env);
    };

    socket.onerror = () => {
      onStatus('error');
    };

    socket.onclose = () => {
      this.bus.reset();
      onStatus('disconnected');
    };
  }

  disconnect(): void {
    if (this.ws) {
      this.ws.close(1000, 'Client disconnect');
      this.ws = null;
    }
    this.bus.reset();
  }

  sendEnvelope(
    type: RealtimeEnvelope['type'],
    payload: Record<string, unknown>,
    sessionId?: string | null,
  ): void {
    if (!this.ws) {
      return;
    }
    const raw = {
      msg_id: makeEnvelopeId(),
      timestamp: Date.now() / 1000,
      type,
      session_id: sessionId ?? null,
      payload,
    };
    const validated = RealtimeEnvelopeSchema.parse(raw);
    this.ws.send(JSON.stringify(validated));
  }

  sendChat(text: string, sessionId?: string | null): void {
    this.sendEnvelope('chat', { text, attachments: [] }, sessionId);
  }

  sendCancelTurn(sessionId?: string | null): void {
    this.sendEnvelope('system', { action: 'cancel_turn' }, sessionId);
  }

  sendToolResponse(requestId: string, approved: boolean, argsHash: string, sessionId?: string | null): void {
    this.sendEnvelope(
      'tool_response',
      { request_id: requestId, approved, args_hash: argsHash },
      sessionId,
    );
  }

  private async requestJson<T>(path: string, schema: z.ZodType<T>, init?: RequestInit): Promise<T> {
    const resp = await fetch(`${this.baseUrl}${path}`, {
      ...init,
      headers: {
        Authorization: `Bearer ${this.token}`,
        'Content-Type': 'application/json',
        ...(init?.headers ?? {}),
      },
    });
    if (!resp.ok) {
      throw new Error(`HTTP ${resp.status} on ${path}`);
    }
    return schema.parse(await resp.json());
  }

  listSessions() {
    return this.requestJson('/api/sessions', z.array(SessionSummarySchema));
  }

  createSession(title = 'New Conversation') {
    return this.requestJson('/api/sessions', SessionSummarySchema, {
      method: 'POST',
      body: JSON.stringify({ title }),
    });
  }

  async deleteSession(sessionId: string): Promise<void> {
    await this.requestJson(`/api/sessions/${encodeURIComponent(sessionId)}`, z.unknown(), {
      method: 'DELETE',
    });
  }

  listMessages(sessionId: string) {
    return this.requestJson(
      `/api/sessions/${encodeURIComponent(sessionId)}/messages`,
      z.array(MessageRecordSchema),
    );
  }

  listMemories(query = ''): Promise<MemoryRecord[]> {
    const qs = query.trim() ? `?q=${encodeURIComponent(query.trim())}` : '';
    return this.requestJson(`/api/memories${qs}`, z.array(MemoryRecordSchema));
  }

  createMemory(content: string, category: MemoryRecord['category'] = 'fact', importance = 0.7) {
    return this.requestJson('/api/memories', MemoryRecordSchema, {
      method: 'POST',
      body: JSON.stringify({ content, category, importance }),
    });
  }

  async deleteMemory(memoryId: string): Promise<void> {
    await this.requestJson(`/api/memories/${encodeURIComponent(memoryId)}`, z.unknown(), {
      method: 'DELETE',
    });
  }

  listAuditLog() {
    return this.requestJson('/api/actions/log', z.array(ActionAuditRecordSchema));
  }

  async undoAction(actionId: string): Promise<void> {
    await this.requestJson(`/api/actions/${encodeURIComponent(actionId)}/undo`, z.unknown(), {
      method: 'POST',
    });
  }

  getSettings(): Promise<AppSettings> {
    return this.requestJson('/api/settings', AppSettingsSchema);
  }

  patchSettings(patch: Record<string, unknown>): Promise<AppSettings> {
    return this.requestJson('/api/settings', AppSettingsSchema, {
      method: 'PATCH',
      body: JSON.stringify(patch),
    });
  }
}
