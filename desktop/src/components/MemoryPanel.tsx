import { useState, type FormEvent } from 'react';
import { useAikoStore } from '../store/useAikoStore';

interface MemoryPanelProps {
  onSearch: (query: string) => void;
  onAdd: (content: string) => void;
  onDelete: (memoryId: string) => void;
}

export function MemoryPanel({ onSearch, onAdd, onDelete }: MemoryPanelProps) {
  const [query, setQuery] = useState('');
  const [newFact, setNewFact] = useState('');
  const memories = useAikoStore((s) => s.memories);

  const handleAdd = (ev: FormEvent) => {
    ev.preventDefault();
    if (!newFact.trim()) {
      return;
    }
    onAdd(newFact.trim());
    setNewFact('');
  };

  return (
    <main className="workspace-column">
      <header className="panel-header">
        <h2 className="panel-title">Unified Memory (SQLite FTS5)</h2>
        <div className="modal-actions">
          <input
            className="text-input"
            placeholder="Search memories..."
            value={query}
            onChange={(e) => {
              setQuery(e.target.value);
              onSearch(e.target.value);
            }}
            aria-label="Search memories"
          />
        </div>
      </header>

      <div className="panel-body">
        <form className="card-row" onSubmit={handleAdd}>
          <input
            className="text-input composer-input"
            placeholder="Add a durable preference or fact..."
            value={newFact}
            onChange={(e) => setNewFact(e.target.value)}
            aria-label="New memory content"
          />
          <button type="submit" className="btn btn-primary" disabled={!newFact.trim()}>
            Save
          </button>
        </form>

        {memories.length === 0 ? (
          <div className="empty-state">No stored memories match your query.</div>
        ) : (
          memories.map((mem) => (
            <div key={mem.id} className="card-row">
              <div>
                <div className="message-role">
                  {mem.category} · importance {Math.round(mem.importance * 100)}%
                </div>
                <div>{mem.content}</div>
              </div>
              <button
                type="button"
                className="btn btn-sm btn-danger"
                onClick={() => onDelete(mem.id)}
              >
                Delete
              </button>
            </div>
          ))
        )}
      </div>
    </main>
  );
}
