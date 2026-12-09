import { useAikoStore } from '../store/useAikoStore';

interface AuditPanelProps {
  onRefresh: () => void;
  onUndo: (actionId: string) => void;
}

export function AuditPanel({ onRefresh, onUndo }: AuditPanelProps) {
  const isAdmin = useAikoStore((s) => s.isAdmin);
  const auditLog = useAikoStore((s) => s.auditLog);

  return (
    <main className="workspace-column">
      <header className="panel-header">
        <h2 className="panel-title">HITL Action Audit Log</h2>
        <button type="button" className="btn btn-sm" onClick={onRefresh} disabled={!isAdmin}>
          Refresh
        </button>
      </header>

      <div className="panel-body">
        {!isAdmin ? (
          <div className="empty-state">
            Administrator desktop IPC session is required to inspect or undo sensitive tool actions.
          </div>
        ) : auditLog.length === 0 ? (
          <div className="empty-state">No tool actions recorded yet.</div>
        ) : (
          auditLog.map((entry) => (
            <div key={entry.id} className="card-row">
              <div>
                <div className="message-role">
                  {entry.tool_name} · {entry.status} · {entry.actor_sub}
                </div>
                <div>{entry.detail}</div>
              </div>
              {entry.reversible && entry.status === 'executed' ? (
                <button
                  type="button"
                  className="btn btn-sm btn-primary"
                  onClick={() => onUndo(entry.id)}
                >
                  Undo
                </button>
              ) : null}
            </div>
          ))
        )}
      </div>
    </main>
  );
}
