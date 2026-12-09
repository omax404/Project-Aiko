import { useAikoStore, type WorkspaceTab } from '../store/useAikoStore';

interface SessionSidebarProps {
  onNewSession: () => void;
  onSelectSession: (sessionId: string) => void;
  onDeleteSession: (sessionId: string) => void;
}

const TABS: { id: WorkspaceTab; label: string }[] = [
  { id: 'chat', label: 'Chat' },
  { id: 'memory', label: 'Memory' },
  { id: 'audit', label: 'Audit' },
  { id: 'settings', label: 'Config' },
];

export function SessionSidebar({
  onNewSession,
  onSelectSession,
  onDeleteSession,
}: SessionSidebarProps) {
  const connectionStatus = useAikoStore((s) => s.connectionStatus);
  const isAdmin = useAikoStore((s) => s.isAdmin);
  const activeTab = useAikoStore((s) => s.activeTab);
  const setActiveTab = useAikoStore((s) => s.setActiveTab);
  const sessions = useAikoStore((s) => s.sessions);
  const activeSessionId = useAikoStore((s) => s.activeSessionId);

  return (
    <nav className="sidebar" aria-label="Workspace navigation">
      <div className="brand-header">
        <h1 className="brand-title">Aiko v3</h1>
        <span className="status-pill" title={isAdmin ? 'Desktop Owner (IPC Admin)' : 'Browser Session'}>
          <span className={`status-dot ${connectionStatus}`} />
          {connectionStatus}
        </span>
      </div>

      <div className="nav-tabs" role="tablist" aria-label="Workspace views">
        {TABS.map((tab) => (
          <button
            key={tab.id}
            type="button"
            role="tab"
            aria-selected={activeTab === tab.id}
            className={`nav-tab ${activeTab === tab.id ? 'active' : ''}`}
            onClick={() => setActiveTab(tab.id)}
          >
            {tab.label}
          </button>
        ))}
      </div>

      <button type="button" className="btn btn-primary" onClick={onNewSession}>
        + New Conversation
      </button>

      <div className="session-list" aria-label="Conversation sessions">
        {sessions.length === 0 ? (
          <p className="session-preview">No saved sessions yet.</p>
        ) : (
          sessions.map((session) => (
            <div
              key={session.id}
              className={`session-item ${activeSessionId === session.id ? 'active' : ''}`}
            >
              <button
                type="button"
                className="session-meta btn-sm"
                onClick={() => onSelectSession(session.id)}
              >
                <div className="session-title">
                  {session.pinned ? '★ ' : ''}
                  {session.title}
                </div>
                <div className="session-preview">{session.preview || 'Empty thread'}</div>
              </button>
              <button
                type="button"
                className="btn btn-sm btn-danger"
                aria-label={`Delete session ${session.title}`}
                onClick={() => onDeleteSession(session.id)}
              >
                ×
              </button>
            </div>
          ))
        )}
      </div>
    </nav>
  );
}
