import { z } from 'zod';

export const ChemicalAxesSchema = z
  .object({
    dopamine: z.number().min(0).max(1),
    serotonin: z.number().min(0).max(1),
    cortisol: z.number().min(0).max(1),
    adrenaline: z.number().min(0).max(1),
    oxytocin: z.number().min(0).max(1),
    melatonin: z.number().min(0).max(1),
  })
  .strict();

export type ChemicalAxes = z.infer<typeof ChemicalAxesSchema>;

export const EnvelopeTypeSchema = z.enum([
  'auth',
  'auth_ok',
  'ping',
  'pong',
  'chat',
  'branch',
  'chat_start',
  'chat_token',
  'chat_end',
  'audio_chunk',
  'emotion_sync',
  'tool_request',
  'tool_response',
  'system',
  'state',
  'error',
]);

export type EnvelopeType = z.infer<typeof EnvelopeTypeSchema>;

const EnvelopeHeaderSchema = z.object({
  msg_id: z.string().min(1).max(128),
  timestamp: z.number().min(0),
  session_id: z.string().max(128).nullable().optional(),
});

export const AuthEnvelopeSchema = EnvelopeHeaderSchema.extend({
  type: z.literal('auth'),
  payload: z.object({ token: z.string().min(1) }).strict(),
}).strict();

export const AuthOkEnvelopeSchema = EnvelopeHeaderSchema.extend({
  type: z.literal('auth_ok'),
  payload: z
    .object({
      sub: z.string().min(1),
      is_admin: z.boolean(),
      token_type: z.string().min(1),
    })
    .strict(),
}).strict();

export const PingEnvelopeSchema = EnvelopeHeaderSchema.extend({
  type: z.literal('ping'),
  payload: z.object({}).strict(),
}).strict();

export const PongEnvelopeSchema = EnvelopeHeaderSchema.extend({
  type: z.literal('pong'),
  payload: z.object({}).strict(),
}).strict();

export const ChatEnvelopeSchema = EnvelopeHeaderSchema.extend({
  type: z.literal('chat'),
  payload: z
    .object({
      text: z.string().max(50000),
      attachments: z.array(z.string().max(2048)).max(16).optional(),
    })
    .strict(),
}).strict();

export const BranchEnvelopeSchema = EnvelopeHeaderSchema.extend({
  type: z.literal('branch'),
  payload: z
    .object({
      message_id: z.string().min(1).max(128),
      text: z.string().max(50000),
      attachments: z.array(z.string().max(2048)).max(16).optional(),
    })
    .strict(),
}).strict();

export const ChatStartEnvelopeSchema = EnvelopeHeaderSchema.extend({
  type: z.literal('chat_start'),
  payload: z
    .object({
      message_id: z.string().min(1),
      role: z.enum(['user', 'assistant', 'system']),
      text: z.string(),
    })
    .strict(),
}).strict();

export const ChatTokenEnvelopeSchema = EnvelopeHeaderSchema.extend({
  type: z.literal('chat_token'),
  payload: z
    .object({
      message_id: z.string().min(1),
      token: z.string(),
      emotion: z.string(),
    })
    .strict(),
}).strict();

export const ChatEndEnvelopeSchema = EnvelopeHeaderSchema.extend({
  type: z.literal('chat_end'),
  payload: z
    .object({
      message_id: z.string().min(1),
      role: z.enum(['assistant', 'system']),
      text: z.string(),
      emotion: z.string(),
      proactive: z.boolean().optional(),
    })
    .strict(),
}).strict();

export const EmotionSyncEnvelopeSchema = EnvelopeHeaderSchema.extend({
  type: z.literal('emotion_sync'),
  payload: z
    .object({
      chemicals: ChemicalAxesSchema,
      baselines: ChemicalAxesSchema,
      dominant_emotion: z.string(),
      is_flushing: z.boolean(),
    })
    .strict(),
}).strict();

export const ToolRequestEnvelopeSchema = EnvelopeHeaderSchema.extend({
  type: z.literal('tool_request'),
  payload: z
    .object({
      request_id: z.string().min(1),
      tool_name: z.string().min(1),
      args: z.record(z.string(), z.unknown()),
      args_hash: z.string().length(64),
      expires_in_seconds: z.number().int().min(1).max(120),
    })
    .strict(),
}).strict();

export const ToolResponseEnvelopeSchema = EnvelopeHeaderSchema.extend({
  type: z.literal('tool_response'),
  payload: z
    .object({
      request_id: z.string().min(1),
      approved: z.boolean(),
      args_hash: z.string().optional(),
    })
    .strict(),
}).strict();

export const SystemEnvelopeSchema = EnvelopeHeaderSchema.extend({
  type: z.literal('system'),
  payload: z
    .object({
      action: z.enum(['reload_config', 'cancel_turn', 'proactive_toggle']),
      state: z.boolean().optional(),
      interval: z.number().int().min(10).max(3600).optional(),
    })
    .strict(),
}).strict();

export const StateEnvelopeSchema = EnvelopeHeaderSchema.extend({
  type: z.literal('state'),
  payload: z
    .object({
      thinking: z.boolean().optional(),
      listening: z.boolean().optional(),
      info: z.string().optional(),
    })
    .strict(),
}).strict();

export const AudioChunkEnvelopeSchema = EnvelopeHeaderSchema.extend({
  type: z.literal('audio_chunk'),
  payload: z
    .object({
      message_id: z.string().min(1),
      seq: z.number().int().min(0),
      mime_type: z.string().min(1),
      data_b64: z.string(),
      amplitude: z.number().min(0).max(1),
      is_final: z.boolean(),
    })
    .strict(),
}).strict();

export const ErrorEnvelopeSchema = EnvelopeHeaderSchema.extend({
  type: z.literal('error'),
  payload: z
    .object({
      code: z.string().min(1),
      message: z.string().min(1),
    })
    .strict(),
}).strict();

export const RealtimeEnvelopeSchema = z.discriminatedUnion('type', [
  AuthEnvelopeSchema,
  AuthOkEnvelopeSchema,
  PingEnvelopeSchema,
  PongEnvelopeSchema,
  ChatEnvelopeSchema,
  BranchEnvelopeSchema,
  ChatStartEnvelopeSchema,
  ChatTokenEnvelopeSchema,
  ChatEndEnvelopeSchema,
  AudioChunkEnvelopeSchema,
  EmotionSyncEnvelopeSchema,
  ToolRequestEnvelopeSchema,
  ToolResponseEnvelopeSchema,
  SystemEnvelopeSchema,
  StateEnvelopeSchema,
  ErrorEnvelopeSchema,
]);

export type RealtimeEnvelope = z.infer<typeof RealtimeEnvelopeSchema>;
