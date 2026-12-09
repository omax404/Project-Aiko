import { useEffect, useRef } from 'react';
import { AuditPanel } from './components/AuditPanel';
import { AvatarStage } from './components/AvatarStage';
import { ChatPanel } from './components/ChatPanel';
import { HitlApprovalModal } from './components/HitlApprovalModal';
import { MemoryPanel } from './components/MemoryPanel';
import { SessionSidebar } from './components/SessionSidebar';
import { SettingsPanel } from './components/SettingsPanel';
import { HubClient } from './lib/hubClient';
import { resolveHubBootstrap } from './lib/tauriBridge';
import { useAikoStore } from './store/useAikoStore';

export function App({ autoConnect = true }: { autoConnect?: boolean }) {
  const clientRef = useRef<HubClient | null>(null);

  const activeTab = useAikoStore((s) => s.activeTab);
  const layoutMode = useAikoStore((s) => s.layoutMode);
  const activeSessionId = useAikoStore((s) => s.activeSessionId);
  const pendingTool = useAikoStore((s) => s.pendingTool);

  useEffect(() => {
    if (!autoConnect) {
      return;
    }
    let disposed = false;

    const boot = async () => {
      try {
        const bootInfo = await resolveHubBootstrap();
        if (disposed) {
          return;
        }
        useAikoStore.getState().setIsAdmin(bootInfo.isAdmin);
        const client = new HubClient(bootInfo.baseUrl, bootInfo.wsUrl, bootInfo.token);
        clientRef.current = client;

        client.connect(
          (env) => useAikoStore.getState().applyEnvelope(env),
          (status) => useAikoStore.getState().setConnectionStatus(status),
        );

        const [sessions, memories] = await Promise.all([
          client.listSessions(),
          client.listMemories(),
        ]);
        if (!disposed) {
          useAikoStore.getState().setSessions(sessions);
          useAikoStore.getState().setMemories(memories);
        }
        if (bootInfo.isAdmin && !disposed) {
          const [settings, audit] = await Promise.all([
            client.getSettings(),
            client.listAuditLog(),
          ]);
          useAikoStore.getState().setSettings(settings);
          useAikoStore.getState().setAuditLog(audit);
        }
      } catch (err) {
        if (!disposed) {
          useAikoStore
            .getState()
            .setLastError(err instanceof Error ? err.message : 'Unable to connect to Neural Hub.');
          useAikoStore.getState().setConnectionStatus('error');
        }
      }
    };

    void boot();
    return () => {
      disposed = true;
      clientRef.current?.disconnect();
    };
  }, [autoConnect]);

  const handleNewSession = async () => {
    const client = clientRef.current;
    if (!client) {
      return;
    }
    const created = await client.createSession();
    const state = useAikoStore.getState();
    state.setSessions([created, ...state.sessions]);
    state.setActiveSessionId(created.id);
    state.setMessages([]);
    state.setActiveTab('chat');
  };

  const handleSelectSession = async (sessionId: string) => {
    const client = clientRef.current;
    useAikoStore.getState().setActiveSessionId(sessionId);
    useAikoStore.getState().setActiveTab('chat');
    if (!client) {
      return;
    }
    const msgs = await client.listMessages(sessionId);
    useAikoStore.getState().setMessages(
      msgs.map((m) => ({
        id: m.id,
        session_id: m.session_id,
        role: m.role,
        content: m.content,
        emotion: m.emotion,
      })),
    );
  };

  const handleDeleteSession = async (sessionId: string) => {
    const client = clientRef.current;
    if (!client) {
      return;
    }
    await client.deleteSession(sessionId);
    const state = useAikoStore.getState();
    state.setSessions(state.sessions.filter((s) => s.id !== sessionId));
    if (state.activeSessionId === sessionId) {
      state.setActiveSessionId(null);
      state.setMessages([]);
    }
  };

  const handleToolDecision = (approved: boolean) => {
    if (!pendingTool) {
      return;
    }
    clientRef.current?.sendToolResponse(
      pendingTool.request_id,
      approved,
      pendingTool.args_hash,
      pendingTool.session_id,
    );
    useAikoStore.getState().clearPendingTool();
  };

  return (
    <div className={`app-shell ${layoutMode === 'pet' ? 'pet-mode' : ''}`}>
      <SessionSidebar
        onNewSession={() => void handleNewSession()}
        onSelectSession={(id) => void handleSelectSession(id)}
        onDeleteSession={(id) => void handleDeleteSession(id)}
      />

      <AvatarStage />

      {activeTab === 'chat' ? (
        <ChatPanel
          onSend={(text) => clientRef.current?.sendChat(text, activeSessionId)}
          onCancel={() => clientRef.current?.sendCancelTurn(activeSessionId)}
        />
      ) : null}

      {activeTab === 'memory' ? (
        <MemoryPanel
          onSearch={(q) =>
            void clientRef.current
              ?.listMemories(q)
              .then((items) => useAikoStore.getState().setMemories(items))
          }
          onAdd={(content) =>
            void clientRef.current?.createMemory(content).then((rec) => {
              const state = useAikoStore.getState();
              state.setMemories([rec, ...state.memories]);
            })
          }
          onDelete={(id) =>
            void clientRef.current?.deleteMemory(id).then(() => {
              const state = useAikoStore.getState();
              state.setMemories(state.memories.filter((m) => m.id !== id));
            })
          }
        />
      ) : null}

      {activeTab === 'audit' ? (
        <AuditPanel
          onRefresh={() =>
            void clientRef.current
              ?.listAuditLog()
              .then((items) => useAikoStore.getState().setAuditLog(items))
          }
          onUndo={(actionId) =>
            void clientRef.current
              ?.undoAction(actionId)
              .then(() => clientRef.current?.listAuditLog())
              .then((items) => {
                if (items) {
                  useAikoStore.getState().setAuditLog(items);
                }
              })
          }
        />
      ) : null}

      {activeTab === 'settings' ? (
        <SettingsPanel
          onSave={async (patch) => {
            if (!clientRef.current) {
              return;
            }
            const updated = await clientRef.current.patchSettings(patch);
            useAikoStore.getState().setSettings(updated);
          }}
        />
      ) : null}

      {pendingTool ? (
        <HitlApprovalModal prompt={pendingTool} onDecision={handleToolDecision} />
      ) : null}
    </div>
  );
}
