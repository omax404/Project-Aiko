import { useEffect, useState } from 'react';
import type { PendingToolPrompt } from '../store/useAikoStore';

interface HitlApprovalModalProps {
  prompt: PendingToolPrompt;
  onDecision: (approved: boolean) => void;
}

export function HitlApprovalModal({ prompt, onDecision }: HitlApprovalModalProps) {
  const [remainingSeconds, setRemainingSeconds] = useState(prompt.expires_in_seconds);

  useEffect(() => {
    const update = () => {
      const elapsed = Math.floor((Date.now() - prompt.received_at_ms) / 1000);
      setRemainingSeconds(Math.max(0, prompt.expires_in_seconds - elapsed));
    };
    update();
    const timer = window.setInterval(update, 500);
    return () => window.clearInterval(timer);
  }, [prompt]);

  return (
    <div className="modal-backdrop" role="dialog" aria-modal="true" aria-labelledby="hitl-title">
      <div className="modal-card">
        <div className="emotion-header">
          <h2 id="hitl-title" className="panel-title">
            Confirm Sensitive Action
          </h2>
          <span className="status-pill">{remainingSeconds}s left</span>
        </div>

        <p className="session-preview">
          Aiko requested permission to run <strong>{prompt.tool_name}</strong>. Unanswered requests
          fail closed automatically.
        </p>

        <pre className="mono-code">{JSON.stringify(prompt.args, null, 2)}</pre>

        <div className="mono-code" title="SHA-256 canonical argument digest">
          args_hash: {prompt.args_hash.slice(0, 16)}…
        </div>

        <div className="modal-actions">
          <button type="button" className="btn btn-danger" onClick={() => onDecision(false)}>
            Deny
          </button>
          <button
            type="button"
            className="btn btn-primary"
            disabled={remainingSeconds === 0}
            onClick={() => onDecision(true)}
          >
            Approve Action
          </button>
        </div>
      </div>
    </div>
  );
}
