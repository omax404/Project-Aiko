import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { describe, expect, it } from 'vitest';
import {
  AppSettingsSchema,
  EnvelopeTypeSchema,
  RealtimeEnvelopeSchema,
} from '../src/index.js';

const SCHEMAS_DIR = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../../schemas');

describe('Canonical JSON Schema parity', () => {
  it('matches RealtimeEnvelope enum values with JSON Schema', () => {
    const raw = JSON.parse(
      fs.readFileSync(path.join(SCHEMAS_DIR, 'realtime-envelope.schema.json'), 'utf8'),
    );
    const jsonTypes: string[] = raw.properties.type.enum;
    expect(EnvelopeTypeSchema.options).toEqual(jsonTypes);
  });

  it('validates canonical envelope variants and rejects unknown properties', () => {
    const validChat = RealtimeEnvelopeSchema.parse({
      msg_id: 'msg-1',
      timestamp: 1733512345.0,
      type: 'chat',
      session_id: 'sess-1',
      payload: { text: 'Hello Aiko', attachments: [] },
    });
    expect(validChat.type).toBe('chat');

    const badChat = RealtimeEnvelopeSchema.safeParse({
      msg_id: 'msg-2',
      timestamp: 1733512345.0,
      type: 'chat',
      payload: { text: 'Hi', sneaky: true },
    });
    expect(badChat.success).toBe(false);
  });

  it('validates AppSettings defaults and rejects invalid hex or provider', () => {
    const raw = JSON.parse(
      fs.readFileSync(path.join(SCHEMAS_DIR, 'settings.schema.json'), 'utf8'),
    );
    expect(raw.properties.llm.properties.provider.enum).toEqual([
      'ollama',
      'openai',
      'anthropic',
      'gemini',
      'openrouter',
      'custom',
    ]);

    const ok = AppSettingsSchema.safeParse({
      llm: {
        provider: 'ollama',
        url: 'http://127.0.0.1:11434/api/chat',
        model: 'gemma3:4b',
        fallback_model: null,
      },
      voice: { enabled: false, provider: 'pocket', voice_id: 'alba', speed: 1.0 },
      vision: { enabled: false, provider: 'ollama', model: 'minicpm-v', grid_overlay: true },
      appearance: {
        theme_color: '#b49bf0',
        avatar_scale: 1.0,
        dynamics_intensity: 80,
        show_animated_assets: true,
        layout_mode: 'workspace',
      },
      memory: {
        proactive_enabled: false,
        proactive_interval_seconds: 180,
        instructions_enabled: true,
        instructions: [],
      },
    });
    expect(ok.success).toBe(true);

    const badColor = AppSettingsSchema.safeParse({
      llm: { provider: 'ollama', url: 'http://127.0.0.1:11434/api/chat', model: 'gemma3:4b' },
      voice: { enabled: false, provider: 'pocket', voice_id: 'alba', speed: 1.0 },
      vision: { enabled: false, provider: 'ollama', model: 'minicpm-v', grid_overlay: true },
      appearance: {
        theme_color: 'pink',
        avatar_scale: 1.0,
        dynamics_intensity: 80,
        show_animated_assets: true,
        layout_mode: 'workspace',
      },
      memory: {
        proactive_enabled: false,
        proactive_interval_seconds: 180,
        instructions_enabled: true,
        instructions: [],
      },
    });
    expect(badColor.success).toBe(false);
  });
});
