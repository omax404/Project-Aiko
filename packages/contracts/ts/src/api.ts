import { z } from 'zod';

export const StatusResponseSchema = z
  .object({
    status: z.literal('online'),
    version: z.string(),
    hub_port: z.number().int().min(1).max(65535),
  })
  .strict();

export const TokenResponseSchema = z
  .object({
    token: z.string().min(1),
    is_admin: z.boolean(),
    token_type: z.string().min(1),
    expires_hours: z.number().int().min(1),
  })
  .strict();

export const SessionSummarySchema = z
  .object({
    id: z.string(),
    title: z.string(),
    preview: z.string(),
    pinned: z.boolean(),
    created_at: z.number(),
    updated_at: z.number(),
  })
  .strict();

export const MessageRecordSchema = z
  .object({
    id: z.string(),
    session_id: z.string(),
    seq: z.number().int(),
    role: z.enum(['user', 'assistant', 'system']),
    content: z.string(),
    emotion: z.string(),
    attachments: z.array(z.string()),
    created_at: z.number(),
  })
  .strict();

export const ActionAuditRecordSchema = z
  .object({
    id: z.string(),
    session_id: z.string(),
    actor_sub: z.string(),
    tool_name: z.string(),
    args_summary: z.record(z.string(), z.unknown()),
    args_hash: z.string(),
    status: z.enum(['pending', 'executed', 'denied', 'blocked', 'error', 'undone']),
    detail: z.string(),
    reversible: z.boolean(),
    undo_type: z.string().nullable().optional(),
    created_at: z.number(),
    updated_at: z.number(),
  })
  .strict();

export const MemoryCategorySchema = z.enum(['fact', 'preference', 'episode', 'instruction']);

export const MemoryCreateRequestSchema = z
  .object({
    content: z.string().min(1).max(2000),
    category: MemoryCategorySchema.default('fact'),
    importance: z.number().min(0).max(1).default(0.5),
  })
  .strict();

export const MemoryRecordSchema = z
  .object({
    id: z.string(),
    owner_sub: z.string(),
    content: z.string(),
    category: MemoryCategorySchema,
    importance: z.number().min(0).max(1),
    created_at: z.number(),
    updated_at: z.number(),
  })
  .strict();

export type MemoryRecord = z.infer<typeof MemoryRecordSchema>;
