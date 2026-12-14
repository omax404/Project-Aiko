import { useEffect, useRef, useState, lazy, Suspense } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import { emit } from './utils/tauriBridge';
import { Sidebar } from './components/Sidebar';
import { SkeletonLoader } from './components/SkeletonLoader';
import { ErrorBoundary } from './components/ErrorBoundary';
import { announce, ScreenReaderAnnouncer } from './components/ScreenReaderAnnouncer';
import { SkipLink } from './components/SkipLink';
import { useNeuralStore, getHubUrl } from './store/useNeuralStore';
import { useShallow } from 'zustand/react/shallow';
import { Zap, AlertTriangle } from 'lucide-react';
import { TitleBar } from './components/ui/TitleBar';
import { CinematicStage } from './components/stages/CinematicStage';
import { ClassicStage } from './components/stages/ClassicStage';

// Code-split heavy views to shrink the main entry chunk
const StudyModeWorkspace = lazy(() =>
  import('./components/StudyModeWorkspace').then((m) => ({ default: m.StudyModeWorkspace }))
);
const SettingsPanel = lazy(() =>
  import('./components/SettingsPanel').then((m) => ({ default: m.SettingsPanel }))
);
const DiagnosticsScreen = lazy(() =>
  import('./components/DiagnosticsScreen').then((m) => ({ default: m.DiagnosticsScreen }))
);
const ProjectIntelligence = lazy(() =>
  import('./components/ProjectIntelligence').then((m) => ({ default: m.ProjectIntelligence }))
);
const OnboardingWizard = lazy(() =>
  import('./components/OnboardingWizard').then((m) => ({ default: m.OnboardingWizard }))
);

function extractHtmlCode(text: string): string | null {
  const match = text.match(/```html([\s\S]*?)(?:```|$)/i);
  return match?.[1] ? match[1].trim() : null;
}

/* ── Main App Shell (~250 lines) ─────────────────────────── */
function App() {
  const {
    messages, streamingContent, connect, activeSessionId, sessions,
    isThinking, triggerPurge, loadSessions, fetchBridgeStatus, fetchSettings,
    isSidebarOpen, toggleSidebar, themeColor, dynamicsIntensity,
    showAnimatedAssets, layoutMode, apiConfig, pendingToolRequest,
    respondToToolRequest, uploadFile, sendMessage
  } = useNeuralStore(useShallow((state) => ({
    messages: state.messages,
    streamingContent: state.streamingContent,
    connect: state.connect,
    activeSessionId: state.activeSessionId,
    sessions: state.sessions,
    isThinking: state.isThinking,
    triggerPurge: state.triggerPurge,
    loadSessions: state.loadSessions,
    fetchBridgeStatus: state.fetchBridgeStatus,
    fetchSettings: state.fetchSettings,
    isSidebarOpen: state.isSidebarOpen,
    toggleSidebar: state.toggleSidebar,
    themeColor: state.themeColor,
    dynamicsIntensity: state.dynamicsIntensity,
    showAnimatedAssets: state.showAnimatedAssets,
    layoutMode: state.layoutMode,
    apiConfig: state.apiConfig,
    pendingToolRequest: state.pendingToolRequest,
    respondToToolRequest: state.respondToToolRequest,
    uploadFile: state.uploadFile,
    sendMessage: state.sendMessage,
  })));

  const [activeArtifactCode, setActiveArtifactCode] = useState<string | null>(null);
  const [settingsLoaded, setSettingsLoaded] = useState(false);
  const [isSettingsOpen, setIsSettingsOpen] = useState(false);
  const [isDiagnosticsOpen, setIsDiagnosticsOpen] = useState(false);
  const [isProjectOpen, setIsProjectOpen] = useState(false);
  const [isPurgeConfirmOpen, setIsPurgeConfirmOpen] = useState(false);
  const [isDraggingFile, setIsDraggingFile] = useState(false);

  useEffect(() => {
    if (streamingContent) {
      const code = extractHtmlCode(streamingContent);
      if (code) setActiveArtifactCode(code);
    } else {
      const lastAiMsg = [...messages].reverse().find(
        (m: any) => m.role === 'assistant' && /```html[\s\S]*?/i.test(m.content)
      );
      setActiveArtifactCode(lastAiMsg ? extractHtmlCode(lastAiMsg.content) : null);
    }
  }, [messages, streamingContent]);

  const activeSession = (sessions || []).find((s) => s.id === activeSessionId);
  const sessionLabel = activeSession?.title || 'New chat';

  useEffect(() => {
    emit('app-ready').catch(() => {});
    document.documentElement.style.setProperty('--acc', themeColor);
    document.documentElement.style.setProperty('--accent', themeColor);
    document.documentElement.style.setProperty('--acc2', themeColor);
    document.documentElement.style.setProperty('--acc-soft', `${themeColor}1f`);
    document.documentElement.style.setProperty('--acc-glow', `${themeColor}40`);

    try { connect(getHubUrl()); } catch (e) {}
    fetchSettings().finally(() => setSettingsLoaded(true));
    fetchBridgeStatus();
    loadSessions();
    const t = setInterval(() => {
      fetchBridgeStatus();
      fetchSettings();
    }, 30000);
    return () => clearInterval(t);
  }, []);

  // Accessibility announcements
  useEffect(() => {
    if (isThinking) announce('Aiko is thinking', 'polite');
  }, [isThinking]);

  const lastMessageCount = useRef(messages.length);
  useEffect(() => {
    if (messages.length > lastMessageCount.current) {
      const lastMsg = messages[messages.length - 1];
      if (lastMsg && lastMsg.role === 'assistant') {
        const text = lastMsg.content?.substring(0, 100) || 'Aiko responded';
        announce(`Aiko: ${text}`, 'polite');
      }
    }
    lastMessageCount.current = messages.length;
  }, [messages]);

  // Global Keyboard shortcuts
  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        if (isSettingsOpen) setIsSettingsOpen(false);
        if (isDiagnosticsOpen) setIsDiagnosticsOpen(false);
        if (isProjectOpen) setIsProjectOpen(false);
        if (isPurgeConfirmOpen) setIsPurgeConfirmOpen(false);
      }
      if ((e.ctrlKey || e.metaKey) && e.shiftKey && (e.key === 'D' || e.key === 'd')) {
        e.preventDefault();
        setIsDiagnosticsOpen((prev) => !prev);
      }
      if (e.key === 'F1') {
        e.preventDefault();
        toggleSidebar();
      }
    };
    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [isSettingsOpen, isDiagnosticsOpen, isProjectOpen, isPurgeConfirmOpen, toggleSidebar]);

  const handleDragOver = (e: React.DragEvent) => {
    e.preventDefault();
    e.stopPropagation();
    if (!isDraggingFile) setIsDraggingFile(true);
  };

  const handleDragLeave = (e: React.DragEvent) => {
    e.preventDefault();
    e.stopPropagation();
    if (e.clientX <= 0 || e.clientY <= 0 || e.clientX >= window.innerWidth || e.clientY >= window.innerHeight) {
      setIsDraggingFile(false);
    }
  };

  const handleDrop = async (e: React.DragEvent) => {
    e.preventDefault();
    e.stopPropagation();
    setIsDraggingFile(false);

    const files = e.dataTransfer.files;
    if (!files || files.length === 0) return;

    const uploadedUrls: string[] = [];
    for (const file of Array.from(files)) {
      try {
        const res = await uploadFile(file);
        if (res && res.url) uploadedUrls.push(res.url);
      } catch (err) {
        console.error('Dropzone upload failed:', err);
      }
    }

    if (uploadedUrls.length > 0) {
      sendMessage('Analyze these attachments for me, Aiko.', uploadedUrls);
    }
  };

  return (
    <>
      <SkipLink targetId="main-content" />
      <ScreenReaderAnnouncer />
      <div 
        onDragOver={handleDragOver}
        onDragLeave={handleDragLeave}
        onDrop={handleDrop}
        className={`aiko-app-shell${activeArtifactCode ? ' has-artifact' : ''}`}
        style={{
          width: '100%', height: '100dvh', minWidth: 0, minHeight: 0, display: 'flex', flexDirection: 'column',
          overflow: 'hidden', background: 'var(--bg-base)', color: 'var(--t1)',
          borderRadius: '24px', border: '1px solid rgba(255, 255, 255, 0.08)',
          boxShadow: '0 15px 35px rgba(0, 0, 0, 0.6)', position: 'relative'
        }}
      >
        {/* Full-Screen Drag and Drop Overlay */}
        <AnimatePresence>
          {isDraggingFile && (
            <motion.div
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              exit={{ opacity: 0 }}
              className="absolute inset-0 z-[150] flex flex-col items-center justify-center bg-[#0B060F]/85 backdrop-blur-xl border-2 border-dashed border-[var(--acc)] rounded-[24px] pointer-events-none"
            >
              <div className="flex flex-col items-center gap-4 p-8 rounded-3xl bg-white/[0.03] border border-white/10 shadow-2xl">
                <Zap size={48} className="text-[var(--acc)] animate-pulse" />
                <p className="text-lg font-semibold text-[#f0ebe3] tracking-wide">
                  Drop file to analyze with Aiko
                </p>
                <p className="text-xs text-[var(--acc)] opacity-80 uppercase tracking-widest">
                  Images • Code Snippets • Documents
                </p>
              </div>
            </motion.div>
          )}
        </AnimatePresence>

        {/* ONE titlebar — session name + action icons + window controls */}
        <TitleBar
          sessionLabel={sessionLabel}
          showAnimatedAssets={showAnimatedAssets}
          onSettings={() => setIsSettingsOpen(true)}
          onToggleSidebar={toggleSidebar}
          onOpenDiagnostics={() => setIsDiagnosticsOpen(true)}
        />

        {/* Onboarding Overlay */}
        {(settingsLoaded && !apiConfig.apiKey && apiConfig.provider !== 'Ollama') && (
          <div className="absolute inset-0 z-[100]">
            <Suspense fallback={<div className="flex items-center justify-center h-full"><SkeletonLoader /></div>}>
              <OnboardingWizard />
            </Suspense>
          </div>
        )}

        {/* Body row */}
        <div className="aiko-workspace-row" style={{ display: 'flex', flex: 1, overflow: 'hidden', minHeight: 0 }}>
          {/* Left sidebar — animated collapse */}
          <AnimatePresence initial={false}>
            {isSidebarOpen && (
              <motion.div
                initial={{ width: 0, opacity: 0 }}
                animate={{ width: 240, opacity: 1 }}
                exit={{ width: 0, opacity: 0 }}
                transition={{
                  type: 'spring',
                  damping: 20 + (dynamicsIntensity / 10),
                  stiffness: 100 + (dynamicsIntensity / 2)
                }}
                className="aiko-sidebar-shell"
                style={{ overflow: 'hidden', flexShrink: 0 }}
              >
                <Sidebar onOpenSettings={() => setIsSettingsOpen(true)} />
              </motion.div>
            )}
          </AnimatePresence>

          {/* Dual pane container */}
          <div className="aiko-main-panes flex-1 flex overflow-hidden">
            {layoutMode === 'cinematic' ? (
              <CinematicStage onOpenSettings={() => setIsSettingsOpen(true)} />
            ) : layoutMode === 'study' ? (
              <Suspense fallback={<div className="flex-1 flex items-center justify-center p-8"><SkeletonLoader /></div>}>
                <StudyModeWorkspace />
              </Suspense>
            ) : (
              <ClassicStage activeArtifactCode={activeArtifactCode} />
            )}

            <AnimatePresence>
              {activeArtifactCode && (
                <motion.div
                  initial={{ width: 0, opacity: 0 }}
                  animate={{ width: '58%', opacity: 1 }}
                  exit={{ width: 0, opacity: 0 }}
                  transition={{
                    type: 'spring',
                    damping: 25,
                    stiffness: 120
                  }}
                  className="aiko-artifact-pane h-full flex flex-col bg-[#141211] overflow-hidden"
                >
                  <div className="h-10 px-4 bg-[#0e0d0c] border-b border-white/[0.04] flex items-center justify-between shrink-0 select-none">
                    <span className="text-[11px] font-bold tracking-widest text-[var(--acc)] uppercase">
                      Neural Artifact Preview
                    </span>
                    <button
                      onClick={() => setActiveArtifactCode(null)}
                      className="text-[#5a5248] hover:text-[var(--acc)] transition-colors text-[10px] uppercase font-bold tracking-wider"
                      title="Close preview"
                    >
                      Close
                    </button>
                  </div>
                  <div className="flex-1 bg-white relative">
                    <iframe
                      title="Artifact Simulation"
                      sandbox="allow-scripts"
                      srcDoc={activeArtifactCode}
                      className="w-full h-full border-none bg-white"
                    />
                  </div>
                </motion.div>
              )}
            </AnimatePresence>
          </div>
        </div>

        {/* Modals with lazy loading and SkeletonLoader fallback */}
        <Suspense fallback={<div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 backdrop-blur-sm pointer-events-none"><SkeletonLoader /></div>}>
          {isSettingsOpen && (
            <SettingsPanel 
              isOpen={isSettingsOpen} 
              onClose={() => setIsSettingsOpen(false)} 
              onOpenDiagnostics={() => setIsDiagnosticsOpen(true)}
              onSave={() => {
                const { reloadConfig } = useNeuralStore.getState();
                reloadConfig();
              }}
            />
          )}
          {isDiagnosticsOpen && (
            <DiagnosticsScreen
              isOpen={isDiagnosticsOpen}
              onClose={() => setIsDiagnosticsOpen(false)}
            />
          )}
          {isProjectOpen && (
            <ProjectIntelligence isOpen={isProjectOpen} onClose={() => setIsProjectOpen(false)} />
          )}
        </Suspense>

        {isPurgeConfirmOpen && (
          <div className="absolute inset-0 z-50 flex items-center justify-center bg-black/80 backdrop-blur-md" role="dialog" aria-modal="true" aria-labelledby="purge-title">
            <div className="glass-pane rounded-[32px] p-10 max-w-sm w-full mx-4 text-center">
              <AlertTriangle className="mx-auto text-red-400 mb-4" size={32} />
              <h2 id="purge-title" className="text-[14px] font-semibold text-[#f0ebe3] mb-4">Initialize Purge?</h2>
              <p className="text-[13px] text-[#9a8f7e] leading-relaxed mb-8">Reset current session state.</p>
              <div className="flex gap-4">
                <button onClick={() => setIsPurgeConfirmOpen(false)}
                  className="flex-1 py-3 rounded-xl bg-white/[0.03] border border-white/5 text-[13px] font-medium text-[#9a8f7e] hover:bg-white/5 hover:text-[#f0ebe3] transition-all">
                  Cancel
                </button>
                <button onClick={async () => { setIsPurgeConfirmOpen(false); await triggerPurge(); }}
                  className="flex-1 py-3 rounded-xl bg-[#f87171]/20 border border-[#f87171]/30 text-[13px] font-medium text-[#f87171] hover:bg-[#f87171]/30 transition-all">
                  Proceed
                </button>
              </div>
            </div>
          </div>
        )}

        {pendingToolRequest && (
          <div className="absolute inset-0 z-50 flex items-center justify-center bg-black/80 backdrop-blur-md" role="dialog" aria-modal="true" aria-labelledby="tool-title">
            <div className="glass-pane rounded-[32px] p-10 max-w-sm w-full mx-4 text-center">
              <Zap className="mx-auto text-[var(--acc)] mb-4 animate-pulse" size={32} />
              <h2 id="tool-title" className="text-[14px] font-semibold text-[#f0ebe3] mb-2 uppercase tracking-widest">Aiko Requests Control</h2>
              <div className="text-[13px] text-[#9a8f7e] leading-relaxed mb-6">
                Aiko wants to execute tool <strong className="text-[var(--acc)]">{pendingToolRequest.toolName}</strong> with arguments:
                <pre className="mt-3 p-3 bg-white/[0.02] border border-white/5 rounded-lg text-left text-[11px] font-mono text-[#c9c5bd] overflow-x-auto whitespace-pre-wrap">
                  {JSON.stringify(pendingToolRequest.args, null, 2)}
                </pre>
              </div>
              <div className="flex gap-4">
                <button onClick={() => respondToToolRequest(pendingToolRequest.requestId, false)}
                  className="flex-1 py-3 rounded-xl bg-white/[0.03] border border-white/5 text-[13px] font-medium text-[#9a8f7e] hover:bg-white/5 hover:text-[#f0ebe3] transition-all">
                  Deny
                </button>
                <button onClick={() => respondToToolRequest(pendingToolRequest.requestId, true)}
                  className="flex-1 py-3 rounded-xl bg-[var(--acc)]/20 border border-[var(--acc)]/30 text-[13px] font-medium text-[var(--acc)] hover:bg-[var(--acc)]/30 transition-all">
                  Allow
                </button>
              </div>
            </div>
          </div>
        )}
      </div>
    </>
  );
}

export default function AppWithErrorBoundary() {
  return (
    <ErrorBoundary>
      <App />
    </ErrorBoundary>
  );
}
