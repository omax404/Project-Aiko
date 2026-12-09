import { useState, type FormEvent } from 'react';
import { useAikoStore } from '../store/useAikoStore';

interface SettingsPanelProps {
  onSave: (patch: Record<string, unknown>) => Promise<void>;
}

export function SettingsPanel({ onSave }: SettingsPanelProps) {
  const isAdmin = useAikoStore((s) => s.isAdmin);
  const settings = useAikoStore((s) => s.settings);

  const [llmUrl, setLlmUrl] = useState(settings?.llm.url ?? 'http://127.0.0.1:11434/api/chat');
  const [llmModel, setLlmModel] = useState(settings?.llm.model ?? 'gemma3:4b');
  const [apiKey, setApiKey] = useState(settings?.llm.api_key ?? '');
  const [voiceEnabled, setVoiceEnabled] = useState(settings?.voice.enabled ?? false);
  const [savedNotice, setSavedNotice] = useState<string | null>(null);

  const handleSubmit = async (ev: FormEvent) => {
    ev.preventDefault();
    setSavedNotice(null);
    await onSave({
      llm: {
        url: llmUrl,
        model: llmModel,
        api_key: apiKey,
      },
      voice: {
        enabled: voiceEnabled,
      },
    });
    setSavedNotice('Settings saved securely.');
  };

  return (
    <main className="workspace-column">
      <header className="panel-header">
        <h2 className="panel-title">Configuration</h2>
      </header>

      <div className="panel-body">
        {!isAdmin ? (
          <div className="empty-state">
            Launch via the native Tauri desktop app to modify encrypted settings.
          </div>
        ) : (
          <form className="emotion-card" onSubmit={handleSubmit}>
            <label className="form-field">
              <span className="form-label">LLM Endpoint URL (https:// remote or loopback http://)</span>
              <input
                className="text-input"
                value={llmUrl}
                onChange={(e) => setLlmUrl(e.target.value)}
              />
            </label>

            <label className="form-field">
              <span className="form-label">Model Identifier</span>
              <input
                className="text-input"
                value={llmModel}
                onChange={(e) => setLlmModel(e.target.value)}
              />
            </label>

            <label className="form-field">
              <span className="form-label">API Key (masked values are preserved untouched)</span>
              <input
                type="password"
                className="text-input"
                value={apiKey}
                onChange={(e) => setApiKey(e.target.value)}
                placeholder="sk-...***"
              />
            </label>

            <label className="card-row">
              <span>Enable Voice Synthesis (Pocket-TTS streaming)</span>
              <input
                type="checkbox"
                checked={voiceEnabled}
                onChange={(e) => setVoiceEnabled(e.target.checked)}
              />
            </label>

            {savedNotice ? <div className="status-pill">{savedNotice}</div> : null}

            <div className="modal-actions">
              <button type="submit" className="btn btn-primary">
                Save Configuration
              </button>
            </div>
          </form>
        )}
      </div>
    </main>
  );
}
