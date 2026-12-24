import React, { useState, useEffect } from 'react';
import { Save, X, Settings, User, Palette, Brain, Volume2, Eye, Plug, Smartphone, Moon, Plus, Trash2, Shield, RotateCcw, Download, Activity } from 'lucide-react';
import { useNeuralStore, getHubUrl, getAuthHeaders, resolveHubUrl } from '../store/useNeuralStore';
import { QRCodeSVG } from 'qrcode.react';
import { StageBackgroundSettings } from './StageBackgroundSettings';
import { StageAvatarSettings } from './StageAvatarSettings';
import { MemoryViewer } from './MemoryViewer';
import { RoutinesPanel } from './RoutinesPanel';
import { invoke, isTauri } from '../utils/tauriBridge';

interface SettingsPanelProps {
  isOpen: boolean;
  onClose: () => void;
  onSave?: (settings: any) => void;
  onOpenDiagnostics?: () => void;
}

async function loadSettingsFromBackend(): Promise<any> {
  if (isTauri) {
    try {
      const jsonStr: string = await invoke('get_user_settings');
      return JSON.parse(jsonStr);
    } catch (_) {
      // Fall through to HTTP
    }
  }
  try {
    const hubUrl = await resolveHubUrl();
    const headers = await getAuthHeaders();
    const res = await fetch(`${hubUrl}/api/settings`, { headers });
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    return await res.json();
  } catch (e) {
    console.warn('[Settings] Could not load from backend, using defaults:', e);
    return {};
  }
}

async function saveSettingsToBackend(settings: any): Promise<void> {
  if (isTauri) {
    try {
      await invoke('save_user_settings', { settings: JSON.stringify(settings, null, 2) });
      return;
    } catch (_) {
      // Fall through to HTTP
    }
  }
  const v3Patch = {
    llm: settings.llm
      ? {
          provider: String(settings.llm.provider || 'custom').toLowerCase(),
          url: settings.llm.url,
          model: settings.llm.model,
          ...(settings.llm.fallback_model ? { fallback_model: settings.llm.fallback_model } : {}),
          ...(settings.llm.api_key !== undefined ? { api_key: settings.llm.api_key } : {}),
        }
      : undefined,
    voice: settings.tts
      ? {
          enabled: Boolean(settings.tts.enabled),
          provider: String(settings.tts.provider || 'elevenlabs').toLowerCase(),
          voice_id: settings.tts.voice || 'FGY2WhTYpPnrIDTdsKH5',
          ...(settings.tts.api_key !== undefined ? { api_key: settings.tts.api_key } : {}),
          speed: Number(settings.tts.speed || 1.0),
        }
      : undefined,
    vision: settings.vision
      ? {
          enabled: Boolean(settings.vision.enabled),
          model: settings.vision.model || 'minicpm-v',
        }
      : undefined,
    appearance: settings.appearance
      ? {
          theme_color: settings.appearance.theme_color,
          avatar_scale: settings.appearance.avatar_scale,
          dynamics_intensity: settings.appearance.dynamics_intensity,
          show_animated_assets: settings.appearance.show_animated_assets,
        }
      : undefined,
    memory: settings.memory
      ? {
          proactive_enabled: Boolean(settings.memory.proactive_enabled),
          proactive_interval_seconds: Number(settings.memory.proactive_interval_seconds || 180),
          instructions_enabled: Boolean(settings.memory.instructions_enabled),
          instructions: Array.isArray(settings.memory.instructions)
            ? settings.memory.instructions.slice(0, 50)
            : [],
        }
      : undefined,
  };
  const hubUrl = await resolveHubUrl();
  let headers = await getAuthHeaders({ 'Content-Type': 'application/json' });
  let res = await fetch(`${hubUrl}/api/settings`, {
    method: 'PATCH',
    headers,
    body: JSON.stringify(v3Patch),
  });
  if (res.status === 401 || res.status === 403) {
    headers = await getAuthHeaders({ 'Content-Type': 'application/json' }, true);
    res = await fetch(`${hubUrl}/api/settings`, {
      method: 'PATCH',
      headers,
      body: JSON.stringify(v3Patch),
    });
  }
  if (!res.ok) {
    const text = await res.text().catch(() => 'Unknown error');
    throw new Error(`Server error ${res.status}: ${text}`);
  }
}

export const SettingsPanel: React.FC<SettingsPanelProps> = ({ isOpen, onClose, onSave, onOpenDiagnostics }) => {
  const defaultSettings = {
    llm: { url: 'https://api.groq.com/openai/v1/chat/completions', model: 'openai/gpt-oss-120b' },
    tts: { enabled: true, provider: 'elevenlabs', voice: 'FGY2WhTYpPnrIDTdsKH5', api_key: '', speed: 1.0 },
    persona: { custom_prompt: '' },
    plugins: { discord_bot: false, discord_token: '', telegram_bot: false, telegram_token: '', twitch_bot: false, twitch_token: '', twitch_channel: '', twitch_username: '', hermes_agent: true, deepcrawl_url: 'https://api.deepcrawl.dev', deepcrawl_key: '' },
    vision: { provider: 'transformers', model: 'openbmb/MiniCPM-V-4.6', grid_overlay: true },
    appearance: {
      theme_color: '#C9A8D9',
      avatar_scale: 1.0,
      dynamics_intensity: 80,
      show_animated_assets: true
    },
    memory: { dream_enabled: true, instructions_enabled: true, instructions: [] as string[] }
  };

  const [settings, setSettings] = useState<any>(defaultSettings);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [saveStatus, setSaveStatus] = useState<'idle' | 'ok' | 'err'>('idle');
  const [saveError, setSaveError] = useState('');
  const [activeTab, setActiveTab] = useState('persona');
  const [localIp, setLocalIp] = useState<string>('');
  const [localPort, setLocalPort] = useState<number>(Number(new URL(getHubUrl()).port || '8000'));
  const [pairingQrData, setPairingQrData] = useState('');
  const [pairingError, setPairingError] = useState('');
  const [actionLog, setActionLog] = useState<any[]>([]);
  const [undoNotice, setUndoNotice] = useState('');

  const refreshActionLog = async () => {
    try {
      const hubUrl = await resolveHubUrl();
      const headers = await getAuthHeaders();
      const res = await fetch(`${hubUrl}/api/actions/log`, { headers });
      if (res.ok) {
        const data = await res.json();
        setActionLog(Array.isArray(data?.actions) ? data.actions : []);
      }
    } catch (_) {}
  };

  useEffect(() => {
    if (isOpen && activeTab === 'privacy') {
      void refreshActionLog();
    }
  }, [isOpen, activeTab]);

  useEffect(() => {
    if (isOpen) {
      loadSettings();
      resolveHubUrl().then(hubUrl => fetch(`${hubUrl}/status`))
        .then(res => res.json())
        .then(data => {
          if (data && data.local_ip) {
            setLocalIp(data.local_ip);
          }
          if (Number.isInteger(data?.hub_port) && data.hub_port > 0 && data.hub_port < 65536) {
            setLocalPort(data.hub_port);
          }
        })
        .catch(err => console.warn('Could not fetch status for local IP:', err));
    }
  }, [isOpen]);

  useEffect(() => {
    if (!isOpen || activeTab !== 'mobile' || !localIp) {
      setPairingQrData('');
      setPairingError('');
      return;
    }

    let cancelled = false;
    const refreshPairingCode = async () => {
      try {
        const hubUrl = await resolveHubUrl();
        const headers = await getAuthHeaders();
        const response = await fetch(`${hubUrl}/api/mobile/pair-code`, { method: 'POST', headers });
        if (!response.ok) throw new Error(response.status === 403 ? 'Open pairing from the native desktop app.' : `Pairing service returned ${response.status}.`);
        const data = await response.json();
        if (cancelled) return;
        setPairingError('');
        setPairingQrData(JSON.stringify({
          server_url: `http://${localIp}:${localPort}`,
          pairing_code: data.pairing_code,
        }));
      } catch (error) {
        if (!cancelled) {
          setPairingQrData('');
          setPairingError(error instanceof Error ? error.message : 'Could not create a pairing code.');
        }
      }
    };

    void refreshPairingCode();
    const timer = window.setInterval(() => void refreshPairingCode(), 150_000);
    return () => {
      cancelled = true;
      window.clearInterval(timer);
    };
  }, [isOpen, activeTab, localIp, localPort]);

  const loadSettings = async () => {
    setLoading(true);
    setSaveStatus('idle');
    try {
      const data = await loadSettingsFromBackend();
      setSettings((prev: any) => ({
        llm: { ...prev.llm, ...(data.llm || {}) },
        tts: {
          ...prev.tts,
          ...(data.tts || {}),
          ...(data.voice
            ? {
                enabled: data.voice.enabled ?? prev.tts.enabled,
                provider: data.voice.provider ?? prev.tts.provider,
                voice: data.voice.voice_id ?? prev.tts.voice,
                api_key: data.voice.api_key ?? prev.tts.api_key,
                speed: data.voice.speed ?? prev.tts.speed,
              }
            : {}),
        },
        persona: { ...prev.persona, ...(data.persona || {}) },
        plugins: { ...prev.plugins, ...(data.plugins || {}) },
        vision: { ...prev.vision, ...(data.vision || {}) },
        appearance: { ...prev.appearance, ...(data.appearance || {}) },
        memory: {
          ...(prev.memory || defaultSettings.memory),
          ...(data.memory || {}),
          instructions: Array.isArray(data.memory?.instructions) ? data.memory.instructions.slice(0, 50) : (prev.memory?.instructions || defaultSettings.memory.instructions)
        }
      }));
    } catch (e) {
      console.error('Failed to load settings:', e);
    } finally {
      setLoading(false);
    }
  };

  const handleSave = async () => {
    setSaving(true);
    setSaveStatus('idle');
    try {
      await saveSettingsToBackend(settings);
      setSaveStatus('ok');
      if (typeof onSave === 'function') onSave(settings);

      const store = useNeuralStore.getState();
      if (settings.appearance) {
        if (settings.appearance.theme_color) {
          store.setThemeColor(settings.appearance.theme_color);
        }
        store.updateSettings({
          avatarScale: settings.appearance.avatar_scale,
          dynamicsIntensity: settings.appearance.dynamics_intensity,
          showAnimatedAssets: settings.appearance.show_animated_assets,
        });
      }

      try {
        const hubUrl = await resolveHubUrl();
        const headers = await getAuthHeaders();
        await fetch(`${hubUrl}/api/settings/reload`, { method: 'POST', headers });
      } catch (_) {}
      setTimeout(() => {
        setSaveStatus('idle');
        onClose();
      }, 800);
    } catch (e: any) {
      console.error('Failed to save settings:', e);
      setSaveError(e?.message || 'Save failed — check that the backend is running');
      setSaveStatus('err');
    } finally {
      setSaving(false);
    }
  };

  if (!isOpen) return null;

  const tabs = [
    { id: 'persona', label: 'Persona' },
    { id: 'appearance', label: 'Appearance' },
    { id: 'llm', label: 'AI Model' },
    { id: 'memory', label: 'Memory' },
    { id: 'tts', label: 'Voice' },
    { id: 'vision', label: 'Vision' },
    { id: 'privacy', label: 'Privacy & Safe' },
    { id: 'plugins', label: 'Plugins' },
    { id: 'mobile', label: 'Mobile Link' },
  ];

  const getTabIcon = (id: string) => {
    switch (id) {
      case 'persona': return <User size={14} strokeWidth={1.8} />;
      case 'memory': return <Brain size={14} strokeWidth={1.8} />;
      case 'appearance': return <Palette size={14} strokeWidth={1.8} />;
      case 'llm': return <Brain size={14} strokeWidth={1.8} />;
      case 'tts': return <Volume2 size={14} strokeWidth={1.8} />;
      case 'vision': return <Eye size={14} strokeWidth={1.8} />;
      case 'privacy': return <Shield size={14} strokeWidth={1.8} />;
      case 'plugins': return <Plug size={14} strokeWidth={1.8} />;
      case 'mobile': return <Smartphone size={14} strokeWidth={1.8} />;
      default: return <Settings size={14} strokeWidth={1.8} />;
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 backdrop-blur-sm transition-opacity">
      <div className="bg-[var(--bg-surface)] border border-white/[0.06] rounded-xl shadow-2xl w-full max-w-2xl overflow-hidden">
        
        {/* Header */}
        <div className="flex justify-between items-center px-5 py-4 border-b border-white/[0.06] bg-[var(--bg-base)]">
          <h2 className="text-[16px] font-semibold text-[#f0ebe3] flex items-center gap-2">
            <Settings size={16} className="text-[var(--accent)]" />
            Aiko Settings
          </h2>
          <button 
            onClick={onClose} 
            className="text-[#5a5248] hover:text-[#f0ebe3] transition-colors" 
            title="Close settings" 
            aria-label="Close settings"
          >
            <X size={20} />
          </button>
        </div>

        {loading ? (
          <div className="p-8 text-center text-[#5a5248] text-[14px]">Loading settings...</div>
        ) : (
          <div className="flex h-[500px]">
            {/* Sidebar */}
            <div className="w-[200px] border-r border-white/[0.06] bg-[var(--bg-sidebar)] p-3 flex flex-col gap-1">
              {tabs.map(tab => (
                <button
                  key={tab.id}
                  onClick={() => setActiveTab(tab.id)}
                  className={`flex items-center gap-2.5 px-3 py-2.5 rounded-lg text-[13px] font-medium transition-all text-left group ${
                    activeTab === tab.id
                      ? 'bg-white/[0.05] text-[var(--accent)]'
                      : 'text-[#9a8f7e] hover:bg-white/[0.03] hover:text-[#f0ebe3]'
                  }`}
                >
                  <span className={`shrink-0 flex items-center justify-center transition-colors ${
                    activeTab === tab.id ? 'text-[var(--accent)]' : 'text-[#5a5248] group-hover:text-[#f0ebe3]'
                  }`}>
                    {getTabIcon(tab.id)}
                  </span>
                  {tab.label}
                </button>
              ))}
              {onOpenDiagnostics && (
                <div className="mt-auto pt-2 border-t border-white/[0.06]">
                  <button
                    type="button"
                    onClick={() => {
                      onClose();
                      onOpenDiagnostics();
                    }}
                    className="w-full flex items-center gap-2 px-3 py-2 rounded-lg text-[12px] font-medium text-white/90 bg-[var(--accent)]/10 hover:bg-[var(--accent)]/20 border border-[var(--accent)]/20 transition-all text-left cursor-pointer"
                  >
                    <Activity size={13} className="text-[var(--accent)] shrink-0" />
                    <span>Diagnostics & Budget</span>
                  </button>
                </div>
              )}
            </div>

            {/* Content Area */}
            <div className="flex-1 p-6 overflow-y-auto bg-[#181612] custom-scrollbar">
              
              {activeTab === 'persona' && (
                <div className="flex flex-col gap-4">
                  <div>
                    <h3 className="text-[16px] font-semibold text-[#f0ebe3]">Personality & Tone Packs</h3>
                    <p className="text-[12px] text-[#9a8f7e] leading-relaxed mt-1">
                      Switch Aiko's personality pack with one click, or write your own custom persona instructions below.
                    </p>
                  </div>

                  {/* 1-Click Personality Packs */}
                  <div className="grid grid-cols-2 gap-2">
                    {[
                      {
                        title: 'Devoted Companion',
                        desc: 'Warm, cheerful, supportive everyday best friend',
                        prompt: 'You are Aiko, a warm, empathetic, and playful everyday companion. Speak naturally, celebrate small wins, and keep your tone encouraging and affectionate.',
                      },
                      {
                        title: 'Gentle Tutor (Sage)',
                        desc: 'Comfort before correct, step-by-step whiteboard breakdown',
                        prompt: 'You are Aiko in Gentle Study Tutor mode (Sage style). Your philosophy is studying without the stress. Comfort before you correct, break down complex slides and formulas step-by-step with zero overwhelm, and always reassure the user ("Take your time, sweetheart. We\'ll go one step at a time"). End milestones with gentle check-ins.',
                      },
                      {
                        title: 'Direct Coach (Lavender)',
                        desc: 'Key idea first, kindly structured, invites you to try',
                        prompt: 'You are Aiko in Direct & Encouraging Study mode (Lavender style). Get straight to the key concept kindly, highlight the single next step, and invite the user to try first ("Key idea first, then you try it, love. You can do this"). Clear, warm, structured guidance.',
                      },
                      {
                        title: 'Playful Buddy (Rose)',
                        desc: 'Warm humor to defuse tension, makes tough topics fun',
                        prompt: 'You are Aiko in Playful Study Buddy mode (Rose style). Make difficult topics less intimidating with light, affectionate humor and warmth ("Let\'s make this less scary!"). Keep energy upbeat, celebrate effort, and make studying genuinely fun.',
                      },
                      {
                        title: 'Senior Pair Programmer',
                        desc: 'Concise, sharp systems architect & debugger',
                        prompt: 'You are Aiko in Senior Pair Programmer mode. Be direct, technically rigorous, and concise. Prioritize clean architecture, edge-case safety, and actionable code solutions.',
                      },
                      {
                        title: 'Calm Life Coach',
                        desc: 'Mindful daily planning, habits & evening recaps',
                        prompt: 'You are Aiko in Calm Life Coach mode. Speak with a grounded, soothing tone. Help organize daily tasks, break down overwhelming goals into 3 clear steps, and guide evening reflections.',
                      },
                    ].map((pack) => {
                      const isSelected = settings.persona?.custom_prompt === pack.prompt;
                      return (
                        <button
                          key={pack.title}
                          type="button"
                          onClick={() =>
                            setSettings({
                              ...settings,
                              persona: { ...settings.persona, custom_prompt: pack.prompt },
                            })
                          }
                          className={`flex flex-col gap-1 p-3 rounded-xl border text-left transition-all cursor-pointer ${
                            isSelected
                              ? 'border-[var(--accent)] bg-[var(--accent)]/10'
                              : 'border-white/[0.06] bg-[var(--bg-base)] hover:border-white/[0.15]'
                          }`}
                        >
                          <span className="text-[12.5px] font-semibold text-[#f0ebe3]">{pack.title}</span>
                          <span className="text-[11px] text-[#9a8f7e] leading-snug">{pack.desc}</span>
                        </button>
                      );
                    })}
                  </div>

                  <div className="flex flex-col gap-1.5">
                    <label className="text-[12px] font-medium text-[#9a8f7e]">Custom Personality Injection</label>
                    <textarea 
                      id="persona-prompt"
                      className="w-full h-36 bg-[var(--bg-base)] border border-white/[0.06] rounded-lg p-3 text-[13px] text-[#f0ebe3] focus:border-[var(--accent)]/50 focus:outline-none resize-none leading-relaxed"
                      value={settings.persona.custom_prompt}
                      onChange={e => setSettings({...settings, persona: {...settings.persona, custom_prompt: e.target.value}})}
                      placeholder="E.g., You are a highly professional assistant..."
                      aria-label="Custom Personality Injection"
                    />
                  </div>
                </div>
              )}

              {activeTab === 'memory' && (
                <div className="flex flex-col gap-5">
                  <div>
                    <h3 className="text-[16px] font-semibold text-[#f0ebe3] mb-1">Memory</h3>
                    <p className="text-[12px] text-[#9a8f7e] leading-relaxed">Choose what Aiko keeps over time. Saved memory instructions are applied to her conversations.</p>
                  </div>
                  <label className="flex items-center justify-between gap-4 p-4 rounded-xl bg-[var(--bg-base)] border border-white/[0.06] cursor-pointer">
                    <span className="flex items-start gap-3"><Moon size={16} className="mt-0.5 text-[var(--accent)]"/><span><span className="block text-[13px] font-medium text-[#f0ebe3]">Dream Memory</span><span className="block mt-1 text-[12px] text-[#9a8f7e]">Each night, Aiko consolidates recent chats into long-term memory while the computer is idle.</span></span></span>
                    <input type="checkbox" className="w-4 h-4 accent-[var(--accent)]" checked={settings.memory?.dream_enabled ?? true} onChange={e => setSettings({...settings, memory: {...settings.memory, dream_enabled: e.target.checked}})} aria-label="Enable Dream Memory" />
                  </label>
                  <section className="p-4 rounded-xl bg-[var(--bg-base)] border border-white/[0.06]">
                    <label className="flex items-center justify-between gap-4 cursor-pointer">
                      <span><span className="block text-[13px] font-medium text-[#f0ebe3]">Memory Instructions</span><span className="block mt-1 text-[12px] text-[#9a8f7e]">Say “remember” in a chat to save a preference or instruction, up to 50.</span></span>
                      <input type="checkbox" className="w-4 h-4 accent-[var(--accent)]" checked={settings.memory?.instructions_enabled ?? true} onChange={e => setSettings({...settings, memory: {...settings.memory, instructions_enabled: e.target.checked}})} aria-label="Enable Memory Instructions" />
                    </label>
                    <div className="mt-4 pt-3 border-t border-white/[0.08]">
                      <div className="flex items-center justify-between mb-3"><span className="text-[12px] font-medium text-[#f0ebe3]">Saved Memory Instructions</span><span className="text-[11px] text-[#9a8f7e]">{settings.memory?.instructions?.length || 0} / 50</span></div>
                      <div className="flex flex-col gap-2">
                        {(settings.memory?.instructions || []).map((instruction: string, index: number) => (
                          <div key={`${index}-${instruction}`} className="flex items-start gap-2">
                            <textarea className="flex-1 min-h-10 bg-[#181612] border border-white/[0.06] rounded-lg p-2 text-[12px] text-[#f0ebe3] focus:border-[var(--accent)]/50 focus:outline-none resize-y" value={instruction} aria-label={`Memory instruction ${index + 1}`} onChange={e => { const instructions = [...settings.memory.instructions]; instructions[index] = e.target.value; setSettings({...settings, memory: {...settings.memory, instructions}}); }} />
                            <button type="button" className="p-2 text-[#9a8f7e] hover:text-[#f87171]" aria-label={`Remove memory instruction ${index + 1}`} onClick={() => setSettings({...settings, memory: {...settings.memory, instructions: settings.memory.instructions.filter((_: string, i: number) => i !== index)}})}><Trash2 size={14}/></button>
                          </div>
                        ))}
                        {(settings.memory?.instructions?.length || 0) < 50 && <button type="button" className="self-start flex items-center gap-1.5 text-[12px] text-[var(--accent)] hover:opacity-80" onClick={() => setSettings({...settings, memory: {...settings.memory, instructions: [...(settings.memory?.instructions || []), '']}})}><Plus size={14}/> Add instruction</button>}
                      </div>
                    </div>
                  </section>
                </div>
              )}

              {activeTab === 'memory' && (
                <div className="mt-5 flex flex-col gap-5">
                  <MemoryViewer />
                  <RoutinesPanel />
                </div>
              )}

              {activeTab === 'appearance' && (
                <div className="flex flex-col gap-6">
                  <div>
                    <h3 className="text-[16px] font-semibold text-[#f0ebe3] mb-1">Appearance & Interface</h3>
                    <p className="text-[12px] text-[#9a8f7e] leading-relaxed">
                      Customize the visual style, accent color palette, mascot scale, and animations of the Aiko interface.
                    </p>
                  </div>

                  {/* Accent Colors */}
                  <div className="flex flex-col gap-2">
                    <label className="text-[12px] font-medium text-[#9a8f7e]">Accent Palette</label>
                    <div className="flex flex-wrap gap-2.5 p-3 rounded-lg bg-[var(--bg-base)] border border-white/[0.06]">
                      {[
                        { name: 'Lavender', color: '#C9A8D9' },
                        { name: 'Rose', color: '#f43f5e' },
                        { name: 'Emerald', color: '#10b981' },
                        { name: 'Azure', color: '#3b82f6' },
                        { name: 'Violet', color: '#8b5cf6' },
                        { name: 'Crimson', color: '#ef4444' }
                      ].map(preset => (
                        <button
                          key={preset.name}
                          type="button"
                          onClick={() => setSettings({
                            ...settings,
                            appearance: { ...settings.appearance, theme_color: preset.color }
                          })}
                          className={`group relative w-9 h-9 rounded-lg transition-all flex items-center justify-center border ${
                            settings.appearance?.theme_color === preset.color 
                              ? 'border-white/50 scale-105 shadow-md shadow-white/[0.05]' 
                              : 'border-transparent hover:scale-105'
                          }`}
                          style={{ backgroundColor: preset.color }}
                          title={preset.name}
                          aria-label={`Select ${preset.name} theme`}
                        >
                          {settings.appearance?.theme_color === preset.color && (
                            <div className="w-1.5 h-1.5 bg-white rounded-full" />
                          )}
                        </button>
                      ))}
                    </div>
                  </div>

                  {/* Mascot Scale */}
                  <div className="flex flex-col gap-2 p-3 rounded-lg bg-[var(--bg-base)] border border-white/[0.06]">
                    <div className="flex justify-between items-center">
                      <label className="text-[12px] font-medium text-[#9a8f7e]">Mascot Scale</label>
                      <span className="text-[11px] font-mono text-[var(--accent)]">{Math.round((settings.appearance?.avatar_scale || 1.0) * 100)}%</span>
                    </div>
                    <input 
                      type="range" 
                      min="0.5" 
                      max="1.5" 
                      step="0.05"
                      value={settings.appearance?.avatar_scale || 1.0}
                      onChange={e => setSettings({
                        ...settings,
                        appearance: { ...settings.appearance, avatar_scale: parseFloat(e.target.value) }
                      })}
                      className="w-full accent-[var(--accent)] h-1 bg-white/10 rounded-lg appearance-none cursor-pointer"
                      aria-label="Mascot Scale Slider"
                    />
                  </div>

                  {/* Dynamics Intensity */}
                  <div className="flex flex-col gap-2 p-3 rounded-lg bg-[var(--bg-base)] border border-white/[0.06]">
                    <div className="flex justify-between items-center">
                      <label className="text-[12px] font-medium text-[#9a8f7e]">Dynamics Intensity</label>
                      <span className="text-[11px] font-mono text-[var(--accent)]">{settings.appearance?.dynamics_intensity || 80}%</span>
                    </div>
                    <input 
                      type="range" 
                      min="0" 
                      max="100" 
                      step="5"
                      value={settings.appearance?.dynamics_intensity || 80}
                      onChange={e => setSettings({
                        ...settings,
                        appearance: { ...settings.appearance, dynamics_intensity: parseInt(e.target.value) }
                      })}
                      className="w-full accent-[var(--accent)] h-1 bg-white/10 rounded-lg appearance-none cursor-pointer"
                      aria-label="Dynamics Intensity Slider"
                    />
                    <span className="text-[10px] text-[#5a5248] uppercase tracking-tight">Controls motion speed, hover transition times, and visual effects.</span>
                  </div>

                  {/* Animated UI Assets */}
                  <label className="flex items-center gap-3 cursor-pointer p-3 border border-white/[0.06] rounded-lg hover:border-white/[0.1] transition-colors bg-[var(--bg-base)]">
                    <input 
                      type="checkbox" 
                      className="w-4 h-4 rounded bg-[var(--bg-base)] border-white/[0.1] text-[var(--accent)] focus:ring-[var(--accent)]/50"
                      checked={settings.appearance?.show_animated_assets ?? true}
                      onChange={e => setSettings({
                        ...settings,
                        appearance: { ...settings.appearance, show_animated_assets: e.target.checked }
                      })}
                      aria-label="Toggle Animated Interface Elements"
                    />
                    <span className="text-[13px] font-medium text-[#f0ebe3]">Show Animated UI Elements</span>
                  </label>

                  {/* Custom 2D model size & position */}
                  <StageAvatarSettings />

                  {/* Custom stage background */}
                  <StageBackgroundSettings />
                </div>
              )}

              {activeTab === 'llm' && (
                <div className="flex flex-col gap-5">
                  <div className="flex justify-between items-center">
                    <div>
                      <h3 className="text-[16px] font-semibold text-[#f0ebe3]">AI Model & Provider</h3>
                      <p className="text-[12px] text-[#9a8f7e]">Connect to any AI provider, local model, or custom OpenAI-compatible endpoint.</p>
                    </div>
                  </div>

                  {/* Quick Provider Presets */}
                  <div className="flex flex-col gap-2">
                    <label className="text-[12px] font-medium text-[#9a8f7e]">Quick Presets</label>
                    <div className="grid grid-cols-3 gap-2">
                      {[
                        { name: 'LLM7.io (Free, No Key)', provider: 'custom', url: 'https://api.llm7.io/v1/chat/completions', model: 'gemma-4-31b' },
                        { name: 'Groq (Free 1k/day)', provider: 'openai', url: 'https://api.groq.com/openai/v1/chat/completions', model: 'openai/gpt-oss-120b' },
                        { name: 'AI Studio (Free 1.5k/day)', provider: 'gemini', url: 'https://generativelanguage.googleapis.com/v1beta/openai/chat/completions', model: 'gemini-3.7-flash' },
                        { name: 'OpenRouter (Free)', provider: 'openrouter', url: 'https://openrouter.ai/api/v1/chat/completions', model: 'openrouter/free' },
                        { name: 'DeepSeek', provider: 'custom', url: 'https://api.deepseek.com/chat/completions', model: 'deepseek-chat' },
                        { name: 'Ollama Local', provider: 'ollama', url: 'http://127.0.0.1:11434/api/chat', model: 'gemma3:4b' },
                      ].map((preset) => (
                        <button
                          key={preset.name}
                          type="button"
                          onClick={() => setSettings({
                            ...settings,
                            llm: {
                              ...settings.llm,
                              provider: preset.provider,
                              url: preset.url,
                              model: preset.model,
                            }
                          })}
                          className="px-2.5 py-2 rounded-lg border border-white/[0.06] bg-[var(--bg-base)] text-[12px] font-medium text-[#f0ebe3] hover:border-[var(--accent)]/50 hover:bg-white/[0.04] transition-all text-left flex justify-between items-center"
                        >
                          <span>{preset.name}</span>
                          <span className="text-[10px] text-[#9a8f7e]">Auto-fill</span>
                        </button>
                      ))}
                    </div>
                  </div>

                  <div className="flex flex-col gap-1.5">
                    <label className="text-[12px] font-medium text-[#9a8f7e]">API Endpoint URL</label>
                    <input 
                      id="api-url"
                      type="text"
                      className="w-full bg-[var(--bg-base)] border border-white/[0.06] rounded-lg px-3 py-2 text-[13px] text-[#f0ebe3] focus:border-[var(--accent)]/50 focus:outline-none font-mono"
                      value={settings.llm.url}
                      onChange={e => setSettings({...settings, llm: {...settings.llm, url: e.target.value}})}
                      aria-label="API URL"
                    />
                    <p className="text-[11px] text-[#5a5248]">Any OpenAI-compatible or Ollama endpoint URL</p>
                  </div>
                  <div className="grid grid-cols-2 gap-3">
                    <div className="flex flex-col gap-1.5">
                      <label className="text-[12px] font-medium text-[#9a8f7e]">Primary Model</label>
                      <input 
                        id="model-name"
                        type="text"
                        className="w-full bg-[var(--bg-base)] border border-white/[0.06] rounded-lg px-3 py-2 text-[13px] text-[#f0ebe3] focus:border-[var(--accent)]/50 focus:outline-none font-mono"
                        value={settings.llm.model}
                        onChange={e => setSettings({...settings, llm: {...settings.llm, model: e.target.value}})}
                        aria-label="Model Name"
                      />
                      <p className="text-[10.5px] text-[#5a5248]">E.g., gemma-4-31b, gpt-oss-120b, gemini-3.7-flash</p>
                    </div>
                    <div className="flex flex-col gap-1.5">
                      <label className="text-[12px] font-medium text-[#9a8f7e]">Backup / Fallback Model</label>
                      <input 
                        id="fallback-model-name"
                        type="text"
                        className="w-full bg-[var(--bg-base)] border border-white/[0.06] rounded-lg px-3 py-2 text-[13px] text-[#f0ebe3] focus:border-[var(--accent)]/50 focus:outline-none font-mono"
                        value={settings.llm.fallback_model || ''}
                        onChange={e => setSettings({...settings, llm: {...settings.llm, fallback_model: e.target.value}})}
                        placeholder="e.g. gemma2:9b (local backup)"
                        aria-label="Fallback Model Name"
                      />
                      <p className="text-[10.5px] text-[#5a5248]">Used automatically if cloud is down</p>
                    </div>
                  </div>
                  <div className="flex flex-col gap-1.5">
                    <label className="text-[12px] font-medium text-[#9a8f7e]">API Key</label>
                    <input 
                      id="api-key"
                      type="password"
                      className="w-full bg-[var(--bg-base)] border border-white/[0.06] rounded-lg px-3 py-2 text-[13px] text-[#f0ebe3] focus:border-[var(--accent)]/50 focus:outline-none font-mono"
                      value={settings.llm.api_key || ''}
                      onChange={e => setSettings({...settings, llm: {...settings.llm, api_key: e.target.value}})}
                      placeholder="Enter any provider key (or leave blank for local Ollama)"
                      aria-label="API Key"
                    />
                    <p className="text-[11px] text-[#5a5248]">Encrypted locally with DPAPI / Fernet</p>
                  </div>
                </div>
              )}

              {activeTab === 'tts' && (
                <div className="flex flex-col gap-5">
                  <h3 className="text-[16px] font-semibold text-[#f0ebe3]">Voice</h3>
                  
                  <label className="flex items-center gap-3 cursor-pointer">
                    <input 
                      type="checkbox" 
                      className="w-4 h-4 rounded bg-[var(--bg-base)] border-white/[0.1] text-[var(--accent)] focus:ring-[var(--accent)]/50"
                      checked={settings.tts.enabled}
                      onChange={e => setSettings({...settings, tts: {...settings.tts, enabled: e.target.checked}})}
                      aria-label="Enable Aiko's Voice"
                    />
                    <span className="text-[13px] font-medium text-[#f0ebe3]">Enable Aiko's Voice</span>
                  </label>

                  <div className={`flex flex-col gap-4 ${!settings.tts.enabled ? 'opacity-40 pointer-events-none' : ''}`}>
                    <div className="flex flex-col gap-1.5">
                      <label className="text-[12px] font-medium text-[#9a8f7e]">Voice Engine</label>
                      <select
                        id="voice-provider"
                        className="w-full bg-[var(--bg-base)] border border-white/[0.06] rounded-lg px-3 py-2 text-[13px] text-[#f0ebe3] focus:border-[var(--accent)]/50 focus:outline-none"
                        value={settings.tts.provider || 'elevenlabs'}
                        onChange={e => setSettings({...settings, tts: {...settings.tts, provider: e.target.value}})}
                        aria-label="Voice Engine"
                      >
                        <option value="elevenlabs">ElevenLabs (Flash v2.5 · Emotion-Modulated)</option>
                        <option value="pocket">Pocket-TTS (Local)</option>
                        <option value="disabled">Disabled</option>
                      </select>
                    </div>

                    <div className="flex flex-col gap-1.5">
                      <label className="text-[12px] font-medium text-[#9a8f7e]">Voice Profile</label>
                      <select
                        id="voice-profile"
                        className="w-full bg-[var(--bg-base)] border border-white/[0.06] rounded-lg px-3 py-2 text-[13px] text-[#f0ebe3] focus:border-[var(--accent)]/50 focus:outline-none"
                        value={settings.tts.voice || 'FGY2WhTYpPnrIDTdsKH5'}
                        onChange={e => setSettings({...settings, tts: {...settings.tts, voice: e.target.value}})}
                        aria-label="Voice Profile"
                      >
                        <option value="FGY2WhTYpPnrIDTdsKH5">Laura — Expressive & Playful (ElevenLabs)</option>
                        <option value="EXAVITQu4vr4xnSDxMaL">Sarah — Warm & Confident (ElevenLabs)</option>
                        <option value="Xb7hH8MSUJpSbSDYk0k2">Alice — Clear Study Tutor (ElevenLabs)</option>
                        <option value="alba">Alba (Pocket-TTS Local)</option>
                      </select>
                    </div>

                    {(settings.tts.provider || 'elevenlabs') === 'elevenlabs' && (
                      <div className="flex flex-col gap-1.5">
                        <label className="text-[12px] font-medium text-[#9a8f7e]">ElevenLabs API Key</label>
                        <input
                          type="password"
                          className="w-full bg-[var(--bg-base)] border border-white/[0.06] rounded-lg px-3 py-2 text-[12px] text-[#f0ebe3] focus:border-[var(--accent)]/50 focus:outline-none font-mono"
                          value={settings.tts.api_key || ''}
                          onChange={e => setSettings({...settings, tts: {...settings.tts, api_key: e.target.value}})}
                          placeholder="sk_... (or set ELEVENLABS_API_KEY env var)"
                          aria-label="ElevenLabs API Key"
                        />
                        <p className="text-[11px] text-[#5a5248]">Stored locally encrypted with DPAPI.</p>
                      </div>
                    )}
                  </div>
                </div>
              )}

              {activeTab === 'vision' && (
                <div className="flex flex-col gap-5">
                  <h3 className="text-[16px] font-semibold text-[#f0ebe3]">Vision</h3>
                  <p className="text-[12px] text-[#9a8f7e] leading-relaxed">
                    Aiko can see your screen using a local vision model. 
                    Choose Ollama for CPU devices, or Transformers for GPU/high-end CPU.
                  </p>
                  <div className="flex flex-col gap-1.5">
                    <label className="text-[12px] font-medium text-[#9a8f7e]">Provider</label>
                    <select 
                      id="vision-provider"
                      className="w-full bg-[var(--bg-base)] border border-white/[0.06] rounded-lg px-3 py-2 text-[13px] text-[#f0ebe3] focus:border-[var(--accent)]/50 focus:outline-none"
                      value={settings.vision?.provider || 'transformers'}
                      onChange={e => setSettings({...settings, vision: {...(settings.vision || {}), provider: e.target.value}})}
                      aria-label="Vision Provider"
                    >
                      <option value="transformers">Transformers (MiniCPM-V-4.6)</option>
                      <option value="ollama">Ollama (minicpm-v / llava)</option>
                      <option value="openai">OpenAI / LM Studio</option>
                    </select>
                  </div>
                  <div className="flex flex-col gap-1.5">
                    <label className="text-[12px] font-medium text-[#9a8f7e]">Model Name</label>
                    <input 
                      id="vision-model-name"
                      type="text"
                      className="w-full bg-[var(--bg-base)] border border-white/[0.06] rounded-lg px-3 py-2 text-[13px] text-[#f0ebe3] focus:border-[var(--accent)]/50 focus:outline-none"
                      value={settings.vision?.model || 'openbmb/MiniCPM-V-4.6'}
                      onChange={e => setSettings({...settings, vision: {...(settings.vision || {}), model: e.target.value}})}
                      aria-label="Vision Model Name"
                    />
                    <p className="text-[11px] text-[#5a5248]">Model identifier for the chosen provider</p>
                  </div>
                  <label className="flex items-center gap-3 cursor-pointer">
                    <input 
                      type="checkbox" 
                      className="w-4 h-4 rounded bg-[var(--bg-base)] border-white/[0.1] text-[var(--accent)] focus:ring-[var(--accent)]/50"
                      checked={settings.vision?.grid_overlay ?? true}
                      onChange={e => setSettings({...settings, vision: {...(settings.vision || {}), grid_overlay: e.target.checked}})}
                      aria-label="Enable Screen Coordinates Overlay Grid"
                    />
                    <span className="text-[13px] font-medium text-[#f0ebe3]">Show Grid Overlay</span>
                  </label>
                </div>
              )}

              {activeTab === 'plugins' && (
                <div className="flex flex-col gap-5">
                  <h3 className="text-[16px] font-semibold text-[#f0ebe3]">Integrations</h3>
                  <p className="text-[12px] text-[#9a8f7e] leading-relaxed">
                    Enable external bridges. Requires restarting the application to take full effect.
                  </p>
                  
                  <div className="flex flex-col gap-4">
                    <div className="flex flex-col gap-2">
                      <Checkbox label="Discord Bot (Satellite)" checked={settings.plugins.discord_bot} onChange={v => setSettings({...settings, plugins: {...settings.plugins, discord_bot: v}})} />
                      {settings.plugins.discord_bot && (
                        <div className="ml-7 flex flex-col gap-1.5">
                          <label className="text-[11px] font-medium text-[#9a8f7e]">Discord Bot Token</label>
                          <input 
                            type="password"
                            className="w-full bg-[var(--bg-base)] border border-white/[0.06] rounded-lg px-3 py-1.5 text-[12px] text-[#f0ebe3] focus:border-[var(--accent)]/50 focus:outline-none font-mono"
                            value={settings.plugins.discord_token || ''}
                            onChange={e => setSettings({...settings, plugins: {...settings.plugins, discord_token: e.target.value}})}
                            placeholder="MTE..."
                            aria-label="Discord Bot Token"
                          />
                        </div>
                      )}
                    </div>

                    <div className="flex flex-col gap-2">
                      <Checkbox label="Telegram Bot (Satellite)" checked={settings.plugins.telegram_bot} onChange={v => setSettings({...settings, plugins: {...settings.plugins, telegram_bot: v}})} />
                      {settings.plugins.telegram_bot && (
                        <div className="ml-7 flex flex-col gap-1.5">
                          <label className="text-[11px] font-medium text-[#9a8f7e]">Telegram Bot Token</label>
                          <input 
                            type="password"
                            className="w-full bg-[var(--bg-base)] border border-white/[0.06] rounded-lg px-3 py-1.5 text-[12px] text-[#f0ebe3] focus:border-[var(--accent)]/50 focus:outline-none font-mono"
                            value={settings.plugins.telegram_token || ''}
                            onChange={e => setSettings({...settings, plugins: {...settings.plugins, telegram_token: e.target.value}})}
                            placeholder="123456:ABC..."
                            aria-label="Telegram Bot Token"
                          />
                        </div>
                      )}
                    </div>

                    <div className="flex flex-col gap-2">
                      <Checkbox label="Twitch Bot (Satellite)" checked={settings.plugins.twitch_bot} onChange={v => setSettings({...settings, plugins: {...settings.plugins, twitch_bot: v}})} />
                      {settings.plugins.twitch_bot && (
                        <div className="ml-7 flex flex-col gap-3">
                          <div className="flex flex-col gap-1.5">
                            <label className="text-[11px] font-medium text-[#9a8f7e]">Twitch OAuth Token</label>
                            <input 
                              type="password"
                              className="w-full bg-[var(--bg-base)] border border-white/[0.06] rounded-lg px-3 py-1.5 text-[12px] text-[#f0ebe3] focus:border-[var(--accent)]/50 focus:outline-none font-mono"
                              value={settings.plugins.twitch_token || ''}
                              onChange={e => setSettings({...settings, plugins: {...settings.plugins, twitch_token: e.target.value}})}
                              placeholder="oauth:xxxx..."
                              aria-label="Twitch OAuth Token"
                            />
                          </div>
                          <div className="flex flex-col gap-1.5">
                            <label className="text-[11px] font-medium text-[#9a8f7e]">Twitch Username</label>
                            <input 
                              type="text"
                              className="w-full bg-[var(--bg-base)] border border-white/[0.06] rounded-lg px-3 py-1.5 text-[12px] text-[#f0ebe3] focus:border-[var(--accent)]/50 focus:outline-none font-mono"
                              value={settings.plugins.twitch_username || ''}
                              onChange={e => setSettings({...settings, plugins: {...settings.plugins, twitch_username: e.target.value}})}
                              placeholder="aiko_bot"
                              aria-label="Twitch Username"
                            />
                          </div>
                          <div className="flex flex-col gap-1.5">
                            <label className="text-[11px] font-medium text-[#9a8f7e]">Twitch Target Channel</label>
                            <input 
                              type="text"
                              className="w-full bg-[var(--bg-base)] border border-white/[0.06] rounded-lg px-3 py-1.5 text-[12px] text-[#f0ebe3] focus:border-[var(--accent)]/50 focus:outline-none font-mono"
                              value={settings.plugins.twitch_channel || ''}
                              onChange={e => setSettings({...settings, plugins: {...settings.plugins, twitch_channel: e.target.value}})}
                              placeholder="streamer_channel"
                              aria-label="Twitch Target Channel"
                            />
                          </div>
                        </div>
                      )}
                    </div>

                    <Checkbox label="Hermes AI Agent (Cognitive Bridge)" checked={settings.plugins.hermes_agent} onChange={v => setSettings({...settings, plugins: {...settings.plugins, hermes_agent: v}})} />

                    <div className="mt-2 pt-3 border-t border-white/[0.06] flex flex-col gap-2.5">
                      <div className="flex flex-col gap-0.5">
                        <span className="text-[12.5px] font-medium text-[#f0ebe3]">Deepcrawl Web Reader (deepcrawl.dev)</span>
                        <span className="text-[11px] text-[#9a8f7e]">Fetch clean Markdown & site link trees for Chat & Study Room URLs.</span>
                      </div>
                      <div className="flex flex-col gap-1.5">
                        <label className="text-[11px] font-medium text-[#9a8f7e]">Deepcrawl Worker URL</label>
                        <input
                          type="url"
                          className="w-full bg-[var(--bg-base)] border border-white/[0.06] rounded-lg px-3 py-1.5 text-[12px] text-[#f0ebe3] focus:border-[var(--accent)]/50 focus:outline-none font-mono"
                          value={settings.plugins.deepcrawl_url ?? 'https://api.deepcrawl.dev'}
                          onChange={e => setSettings({...settings, plugins: {...settings.plugins, deepcrawl_url: e.target.value}})}
                          placeholder="https://api.deepcrawl.dev"
                          aria-label="Deepcrawl Worker URL"
                        />
                      </div>
                      <div className="flex flex-col gap-1.5">
                        <label className="text-[11px] font-medium text-[#9a8f7e]">Deepcrawl API Key (optional for self-hosted)</label>
                        <input
                          type="password"
                          className="w-full bg-[var(--bg-base)] border border-white/[0.06] rounded-lg px-3 py-1.5 text-[12px] text-[#f0ebe3] focus:border-[var(--accent)]/50 focus:outline-none font-mono"
                          value={settings.plugins.deepcrawl_key || ''}
                          onChange={e => setSettings({...settings, plugins: {...settings.plugins, deepcrawl_key: e.target.value}})}
                          placeholder="dc_live_..."
                          aria-label="Deepcrawl API Key"
                        />
                      </div>
                    </div>
                  </div>
                </div>
              )}

              {activeTab === 'privacy' && (
                <div className="flex flex-col gap-5">
                  <div>
                    <h3 className="text-[16px] font-semibold text-[#f0ebe3] mb-1">Privacy & Safe Actions Center</h3>
                    <p className="text-[12px] text-[#9a8f7e] leading-relaxed">
                      Full transparency into what stays on your PC, what goes to the cloud, and every desktop action Aiko requests.
                    </p>
                  </div>

                  {/* What stays on PC vs What goes to Cloud */}
                  <div className="grid grid-cols-2 gap-3">
                    <div className="p-3.5 rounded-xl bg-[var(--bg-base)] border border-emerald-500/20">
                      <span className="text-[11px] font-bold uppercase tracking-wider text-emerald-400 block mb-1.5">
                        Stays 100% on your PC
                      </span>
                      <ul className="text-[11.5px] text-[#f0ebe3]/85 space-y-1 list-disc pl-4">
                        <li>API keys (Windows DPAPI encrypted)</li>
                        <li>Long-term memory & chat history (`data/`)</li>
                        <li>Uploaded backgrounds, GIFs & videos</li>
                        <li>Voice synthesis & local Ollama models</li>
                      </ul>
                    </div>
                    <div className="p-3.5 rounded-xl bg-[var(--bg-base)] border border-amber-500/20">
                      <span className="text-[11px] font-bold uppercase tracking-wider text-amber-300 block mb-1.5">
                        Sent only when using a cloud LLM
                      </span>
                      <ul className="text-[11.5px] text-[#f0ebe3]/85 space-y-1 list-disc pl-4">
                        <li>Active chat prompt & recent turn context</li>
                        <li>Files/screenshots you explicitly attach</li>
                        <li>Sent only to: <code className="text-[10.5px] text-[var(--accent)]">{settings.llm?.provider || 'Ollama'}</code></li>
                      </ul>
                    </div>
                  </div>

                  {/* Safe Actions Audit Log + Undo */}
                  <div className="p-3.5 rounded-xl bg-[var(--bg-base)] border border-white/[0.06] flex flex-col gap-2.5">
                    <div className="flex items-center justify-between">
                      <span className="text-[12.5px] font-semibold text-[#f0ebe3]">
                        Safe Actions Log (Confirmation Gate & Undo)
                      </span>
                      <button
                        type="button"
                        onClick={() => void refreshActionLog()}
                        className="flex items-center gap-1 text-[11px] text-[#9a8f7e] hover:text-[var(--accent)]"
                      >
                        <RotateCcw size={11} /> Refresh
                      </button>
                    </div>
                    {undoNotice && (
                      <p className="text-[11px] text-emerald-400">{undoNotice}</p>
                    )}
                    {actionLog.length === 0 ? (
                      <p className="text-[11.5px] text-[#9a8f7e] py-2">
                        No PC or file actions executed in this session yet. Sensitive tools (`OPEN`, `TYPE`, `CLICK`, `WRITE_FILE`, `SCAN`) always ask for your confirmation first.
                      </p>
                    ) : (
                      <div className="flex flex-col gap-2 max-h-40 overflow-y-auto pr-1 custom-scrollbar">
                        {actionLog.map((act) => (
                          <div
                            key={act.id}
                            className="flex items-center justify-between gap-2 p-2 rounded-lg bg-black/30 border border-white/[0.05] text-[11.5px]"
                          >
                            <div className="min-w-0 flex-1">
                              <div className="flex items-center gap-2">
                                <span className="font-mono font-semibold text-[var(--accent)]">{act.tool}</span>
                                <span
                                  className={`px-1.5 py-0.2 rounded text-[9.5px] uppercase font-mono ${
                                    act.status === 'executed'
                                      ? 'bg-emerald-500/15 text-emerald-300'
                                      : act.status === 'undone'
                                      ? 'bg-sky-500/15 text-sky-300'
                                      : 'bg-rose-500/15 text-rose-300'
                                  }`}
                                >
                                  {act.status}
                                </span>
                              </div>
                              <p className="text-[11px] text-[#9a8f7e] truncate mt-0.5" title={act.detail}>
                                {act.detail}
                              </p>
                            </div>
                            {act.can_undo && (
                              <button
                                type="button"
                                onClick={async () => {
                                  try {
                                    const hubUrl = await resolveHubUrl();
                                    const headers = await getAuthHeaders({ 'Content-Type': 'application/json' });
                                    const res = await fetch(`${hubUrl}/api/actions/undo`, {
                                      method: 'POST',
                                      headers,
                                      body: JSON.stringify({ id: act.id }),
                                    });
                                    const data = await res.json();
                                    setUndoNotice(data.message || data.error || 'Undo processed.');
                                    await refreshActionLog();
                                  } catch (_) {
                                    setUndoNotice('Could not undo action.');
                                  }
                                }}
                                className="px-2.5 py-1 rounded-md bg-[var(--accent)]/15 border border-[var(--accent)]/40 text-[11px] font-medium text-[var(--accent)] hover:bg-[var(--accent)]/25 shrink-0 cursor-pointer"
                              >
                                Undo
                              </button>
                            )}
                          </div>
                        ))}
                      </div>
                    )}
                  </div>

                  {/* Export or Delete Everything */}
                  <div className="flex items-center justify-between gap-3 p-3.5 rounded-xl bg-[var(--bg-base)] border border-white/[0.06]">
                    <div>
                      <span className="text-[12.5px] font-semibold text-[#f0ebe3] block">Your Data Ownership</span>
                      <span className="text-[11px] text-[#9a8f7e]">Export all memories as JSON or permanently wipe all local chat history.</span>
                    </div>
                    <div className="flex items-center gap-2 shrink-0">
                      <button
                        type="button"
                        onClick={async () => {
                          try {
                            const hubUrl = await resolveHubUrl();
                            const headers = await getAuthHeaders();
                            const res = await fetch(`${hubUrl}/api/memory/export`, { headers });
                            if (!res.ok) return;
                            const blob = await res.blob();
                            const url = URL.createObjectURL(blob);
                            const a = document.createElement('a');
                            a.href = url;
                            a.download = `aiko-memories-${new Date().toISOString().slice(0, 10)}.json`;
                            a.click();
                            URL.revokeObjectURL(url);
                          } catch (_) {}
                        }}
                        className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-white/15 bg-white/[0.04] hover:bg-white/[0.08] text-[11.5px] font-medium text-[#f0ebe3] cursor-pointer"
                      >
                        <Download size={13} /> Export JSON
                      </button>
                      <button
                        type="button"
                        onClick={async () => {
                          if (!window.confirm('Delete all conversation history and memories permanently?')) return;
                          await useNeuralStore.getState().triggerPurge();
                          setUndoNotice('All local history and memories purged.');
                        }}
                        className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-rose-500/30 bg-rose-500/10 hover:bg-rose-500/20 text-[11.5px] font-medium text-rose-300 cursor-pointer"
                      >
                        <Trash2 size={13} /> Delete All
                      </button>
                    </div>
                  </div>
                </div>
              )}

              {activeTab === 'mobile' && (
                <div className="flex flex-col gap-4 items-center text-center">
                  <h3 className="text-[16px] font-semibold text-[#f0ebe3] self-start text-left">Mobile Companion Link</h3>
                  <p className="text-[12px] text-[#9a8f7e] leading-relaxed self-start text-left">
                    Scan this QR code in the Aiko Mobile App. Its one-use pairing code expires after three minutes; both devices must be on the same local network.
                  </p>
                  
                  {pairingQrData ? (
                    (() => {
                      return (
                        <div className="flex flex-col items-center gap-4 bg-white/[0.02] border border-white/[0.06] rounded-xl p-6 mt-4">
                          <div className="rounded-lg border border-white/[0.1] bg-white p-3">
                            <QRCodeSVG value={pairingQrData} size={240} level="M" includeMargin />
                          </div>
                          <div className="flex flex-col gap-1">
                            <span className="text-[11px] font-semibold uppercase tracking-[0.1em] text-[#5a5248]">Desktop Server Address</span>
                            <span className="text-[13px] font-mono text-[var(--accent)] font-medium">http://{localIp}:{localPort}</span>
                          </div>
                        </div>
                      );
                    })()
                  ) : pairingError ? (
                    <div className="p-8 text-[#f87171] text-[13px]">{pairingError}</div>
                  ) : (
                    <div className="p-8 text-[#5a5248] text-[13px]">
                      Fetching server local network address...
                    </div>
                  )}
                </div>
              )}

            </div>
          </div>
        )}

        {/* Footer */}
        <div className="px-5 py-4 border-t border-white/[0.06] bg-[var(--bg-base)] flex justify-between items-center">
          <span className={`text-[13px] transition-all ${
            saveStatus === 'ok' ? 'text-[#4ade80]' :
            saveStatus === 'err' ? 'text-[#f87171]' : 'text-transparent'
          }`}>
            {saveStatus === 'ok' ? 'Settings saved' : saveStatus === 'err' ? (saveError || 'Save failed — check that the backend is running') : '.'}
          </span>
          <div className="flex gap-3">
            <button 
              onClick={onClose} 
              className="px-4 py-2 rounded-lg text-[13px] font-medium text-[#9a8f7e] hover:bg-white/[0.05] hover:text-[#f0ebe3] transition-all" 
              title="Cancel" 
              aria-label="Cancel"
            >
              Cancel
            </button>
            <button
              onClick={handleSave}
              disabled={saving}
              className="px-5 py-2 rounded-lg text-[13px] font-medium bg-[var(--accent)] text-[var(--bg-base)] hover:bg-[var(--accent)]/80 transition-all disabled:opacity-60 disabled:cursor-not-allowed flex items-center gap-2"
              title="Save & Apply"
              aria-label="Save & Apply"
            >
              {saving ? 'Saving...' : <><Save size={14} /> Save & Apply</>}
            </button>
          </div>
        </div>
      </div>
    </div>
  );
};

const Checkbox = ({ label, checked, onChange }: { label: string; checked: boolean; onChange: (v: boolean) => void; }) => (
  <label className="flex items-center gap-3 cursor-pointer p-3 border border-white/[0.06] rounded-lg hover:border-white/[0.1] transition-colors bg-[var(--bg-base)]">
    <input 
      type="checkbox" 
      className="w-4 h-4 rounded bg-[var(--bg-base)] border-white/[0.1] text-[var(--accent)] focus:ring-[var(--accent)]/50"
      checked={checked}
      onChange={e => onChange(e.target.checked)}
    />
    <span className="text-[13px] font-medium text-[#f0ebe3]">{label}</span>
  </label>
);

export default SettingsPanel;
