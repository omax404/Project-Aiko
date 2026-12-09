/**
 * Low-frequency Zustand application state.
 * Audio amplitude & 60fps animation stay strictly isolated in AudioAmplitudeBus.
 */

import type { AppSettings, ChemicalAxes, MemoryRecord, RealtimeEnvelope } from '@aiko/contracts';
import { create } from 'zustand';

export type WorkspaceTab = 'chat' | 'memory' | 'audit' | 'settings';

export interface SessionItem {
  id: string;
  title: string;
  preview: string;
  pinned: boolean;
  created_at: number;
  updated_at: number;
}

export interface ChatMessageItem {
  id: string;
  session_id: string;
  role: 'user' | 'assistant' | 'system';
  content: string;
  emotion: string;
  proactive?: boolean;
}

export interface AuditEntryItem {
  id: string;
  session_id: string;
  actor_sub: string;
  tool_name: string;
  args_summary: Record<string, unknown>;
  args_hash: string;
  status: 'pending' | 'executed' | 'denied' | 'blocked' | 'error' | 'undone';
  detail: string;
  reversible: boolean;
  undo_type?: string | null;
  created_at: number;
  updated_at: number;
}

export interface PendingToolPrompt {
  request_id: string;
  tool_name: string;
  args: Record<string, unknown>;
  args_hash: string;
  expires_in_seconds: number;
  session_id: string | null;
  received_at_ms: number;
}

export interface EmotionViewState {
  chemicals: ChemicalAxes;
  baselines: ChemicalAxes;
  dominant_emotion: string;
  is_flushing: boolean;
}

const DEFAULT_AXES: ChemicalAxes = {
  dopamine: 0.5,
  serotonin: 0.55,
  cortisol: 0.2,
  adrenaline: 0.15,
  oxytocin: 0.4,
  melatonin: 0.15,
};

interface AikoStoreState {
  connectionStatus: 'connecting' | 'connected' | 'disconnected' | 'error';
  isAdmin: boolean;
  activeTab: WorkspaceTab;
  layoutMode: 'workspace' | 'pet';
  sessions: SessionItem[];
  activeSessionId: string | null;
  messages: ChatMessageItem[];
  streamingText: string;
  streamingMessageId: string | null;
  emotion: EmotionViewState;
  pendingTool: PendingToolPrompt | null;
  memories: MemoryRecord[];
  auditLog: AuditEntryItem[];
  settings: AppSettings | null;
  lastError: string | null;

  setConnectionStatus: (status: AikoStoreState['connectionStatus']) => void;
  setIsAdmin: (isAdmin: boolean) => void;
  setActiveTab: (tab: WorkspaceTab) => void;
  setLayoutMode: (mode: 'workspace' | 'pet') => void;
  setSessions: (sessions: SessionItem[]) => void;
  setActiveSessionId: (id: string | null) => void;
  setMessages: (messages: ChatMessageItem[]) => void;
  setMemories: (memories: MemoryRecord[]) => void;
  setAuditLog: (entries: AuditEntryItem[]) => void;
  setSettings: (settings: AppSettings | null) => void;
  clearPendingTool: () => void;
  setLastError: (err: string | null) => void;
  applyEnvelope: (env: RealtimeEnvelope) => void;
}

export const useAikoStore = create<AikoStoreState>((set) => ({
  connectionStatus: 'disconnected',
  isAdmin: false,
  activeTab: 'chat',
  layoutMode: 'workspace',
  sessions: [],
  activeSessionId: null,
  messages: [],
  streamingText: '',
  streamingMessageId: null,
  emotion: {
    chemicals: DEFAULT_AXES,
    baselines: DEFAULT_AXES,
    dominant_emotion: 'neutral',
    is_flushing: false,
  },
  pendingTool: null,
  memories: [],
  auditLog: [],
  settings: null,
  lastError: null,

  setConnectionStatus: (connectionStatus) => set({ connectionStatus }),
  setIsAdmin: (isAdmin) => set({ isAdmin }),
  setActiveTab: (activeTab) => set({ activeTab }),
  setLayoutMode: (layoutMode) => set({ layoutMode }),
  setSessions: (sessions) => set({ sessions }),
  setActiveSessionId: (activeSessionId) => set({ activeSessionId }),
  setMessages: (messages) => set({ messages }),
  setMemories: (memories) => set({ memories }),
  setAuditLog: (auditLog) => set({ auditLog }),
  setSettings: (settings) => set({ settings }),
  clearPendingTool: () => set({ pendingTool: null }),
  setLastError: (lastError) => set({ lastError }),

  applyEnvelope: (env) =>
    set((state) => {
      switch (env.type) {
        case 'auth_ok':
          return {
            connectionStatus: 'connected',
            isAdmin: env.payload.is_admin,
            lastError: null,
          };
        case 'chat_start': {
          const sid = env.session_id ?? state.activeSessionId ?? 'default';
          return {
            activeSessionId: sid,
            streamingText: '',
            streamingMessageId: null,
            messages: [
              ...state.messages,
              {
                id: env.payload.message_id,
                session_id: sid,
                role: env.payload.role,
                content: env.payload.text,
                emotion: state.emotion.dominant_emotion,
              },
            ],
          };
        }
        case 'chat_token':
          return {
            streamingMessageId: env.payload.message_id,
            streamingText:
              state.streamingMessageId === env.payload.message_id
                ? state.streamingText + env.payload.token
                : env.payload.token,
          };
        case 'chat_end': {
          const sid = env.session_id ?? state.activeSessionId ?? 'default';
          return {
            streamingText: '',
            streamingMessageId: null,
            messages: [
              ...state.messages,
              {
                id: env.payload.message_id,
                session_id: sid,
                role: env.payload.role,
                content: env.payload.text,
                emotion: env.payload.emotion,
                proactive: env.payload.proactive ?? false,
              },
            ],
          };
        }
        case 'emotion_sync':
          return {
            emotion: {
              chemicals: env.payload.chemicals,
              baselines: env.payload.baselines,
              dominant_emotion: env.payload.dominant_emotion,
              is_flushing: env.payload.is_flushing,
            },
          };
        case 'tool_request':
          return {
            pendingTool: {
              request_id: env.payload.request_id,
              tool_name: env.payload.tool_name,
              args: env.payload.args,
              args_hash: env.payload.args_hash,
              expires_in_seconds: env.payload.expires_in_seconds,
              session_id: env.session_id ?? null,
              received_at_ms: Date.now(),
            },
          };
        case 'error':
          return { lastError: `${env.payload.code}: ${env.payload.message}` };
        default:
          return state;
      }
    }),
}));
