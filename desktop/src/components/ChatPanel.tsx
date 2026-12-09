import { useState, type FormEvent, type KeyboardEvent } from 'react';
import { useAikoStore } from '../store/useAikoStore';

interface ChatPanelProps {
  onSend: (text: string) => void;
  onCancel: () => void;
}

export function ChatPanel({ onSend, onCancel }: ChatPanelProps) {
  const [draft, setDraft] = useState('');
  const messages = useAikoStore((s) => s.messages);
  const streamingText = useAikoStore((s) => s.streamingText);
  const connectionStatus = useAikoStore((s) => s.connectionStatus);
  const lastError = useAikoStore((s) => s.lastError);

  const submit = () => {
    const trimmed = draft.trim();
    if (!trimmed) {
      return;
    }
    onSend(trimmed);
    setDraft('');
  };

  const handleSubmit = (ev: FormEvent) => {
    ev.preventDefault();
    submit();
  };

  const handleKeyDown = (ev: KeyboardEvent<HTMLTextAreaElement>) => {
    if (ev.key === 'Enter' && !ev.shiftKey) {
      ev.preventDefault();
      submit();
    }
  };

  return (
    <main className="workspace-column">
      <header className="panel-header">
        <h2 className="panel-title">Conversation</h2>
        {streamingText ? (
          <button type="button" className="btn btn-sm btn-danger" onClick={onCancel}>
            Stop Turn
          </button>
        ) : null}
      </header>

      <div className="panel-body" role="log" aria-live="polite">
        {lastError ? (
          <div className="card-row" role="alert">
            <span>{lastError}</span>
          </div>
        ) : null}

        {messages.length === 0 && !streamingText ? (
          <div className="empty-state">
            <h3 className="panel-title">Ready when you are</h3>
            <p>
              Messages stream over a first-frame authenticated WebSocket with server-authoritative
              emotion and local SQLite FTS5 memory.
            </p>
          </div>
        ) : null}

        {messages.map((msg) => (
          <article key={msg.id} className={`message-bubble ${msg.role}`}>
            <div className="message-role">
              {msg.role === 'user' ? 'You' : `Aiko · ${msg.emotion}`}
              {msg.proactive ? ' · reminder' : ''}
            </div>
            <div>{msg.content}</div>
          </article>
        ))}

        {streamingText ? (
          <article className="message-bubble assistant">
            <div className="message-role">Aiko · streaming</div>
            <div>{streamingText}</div>
          </article>
        ) : null}
      </div>

      <form className="composer-bar" onSubmit={handleSubmit}>
        <textarea
          className="composer-input"
          placeholder="Message Aiko (Enter to send, Shift+Enter for newline)..."
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
          onKeyDown={handleKeyDown}
          rows={1}
          aria-label="Message input"
        />
        <button
          type="submit"
          className="btn btn-primary"
          disabled={connectionStatus !== 'connected' || !draft.trim()}
        >
          Send
        </button>
      </form>
    </main>
  );
}
