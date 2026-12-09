import { z } from 'zod';

export const LlmProviderSchema = z.enum([
  'ollama',
  'openai',
  'anthropic',
  'gemini',
  'openrouter',
  'custom',
]);

export const LlmSettingsSchema = z
  .object({
    provider: LlmProviderSchema,
    url: z.string().max(2048),
    model: z.string().min(1).max(256),
    fallback_model: z.string().max(256).nullable().optional(),
    api_key: z.string().max(1024).optional(),
    timeout_seconds: z.number().int().min(5).max(300).optional(),
  })
  .strict();

export const VoiceSettingsSchema = z
  .object({
    enabled: z.boolean(),
    provider: z.enum(['pocket', 'disabled']),
    voice_id: z.string().min(1).max(64),
    speed: z.number().min(0.5).max(2.0),
  })
  .strict();

export const VisionSettingsSchema = z
  .object({
    enabled: z.boolean(),
    provider: z.enum(['ollama', 'cloud', 'disabled']),
    model: z.string().max(256),
    grid_overlay: z.boolean(),
  })
  .strict();

export const AppearanceSettingsSchema = z
  .object({
    theme_color: z.string().regex(/^#[0-9A-Fa-f]{6}$/),
    avatar_scale: z.number().min(0.4).max(2.0),
    dynamics_intensity: z.number().int().min(0).max(100),
    show_animated_assets: z.boolean(),
    layout_mode: z.enum(['workspace', 'pet']),
  })
  .strict();

export const MemorySettingsSchema = z
  .object({
    proactive_enabled: z.boolean(),
    proactive_interval_seconds: z.number().int().min(10).max(3600),
    instructions_enabled: z.boolean(),
    instructions: z.array(z.string().min(1).max(500)).max(50),
  })
  .strict();

export const AppSettingsSchema = z
  .object({
    llm: LlmSettingsSchema,
    voice: VoiceSettingsSchema,
    vision: VisionSettingsSchema,
    appearance: AppearanceSettingsSchema,
    memory: MemorySettingsSchema,
  })
  .strict();

export type AppSettings = z.infer<typeof AppSettingsSchema>;
