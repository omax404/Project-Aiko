import { useEffect, useRef, useState } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import remarkMath from 'remark-math';
import { Zap, Sparkles, Monitor } from 'lucide-react';
import { useStageAvatar, setStageAvatar } from '../../stageAvatar';
import { ChatBubble } from '../ChatBubble';
import { InputDock } from '../InputDock';
import { NeuralNode } from '../ui/NeuralNode';
import { ThinkingDots } from '../ui/ThinkingDots';
import { Live2DAvatar } from '../Live2DAvatar';
import { DraggableAvatar } from '../DraggableAvatar';
import { AmbientParticlesCanvas } from '../ui/AmbientParticlesCanvas';
import { useStageBackground, stageBgCss, resolveStageMediaUrl, moodAmbientCss } from '../../stageBackground';
import { useNeuralStore } from '../../store/useNeuralStore';
import { useShallow } from 'zustand/react/shallow';

export function maskUnclosedLatex(text: string): string {
  // Count occurrences of $$
  const blockMathParts = text.split('$$');
  if (blockMathParts.length % 2 === 0) {
    // Unclosed block math
    blockMathParts[blockMathParts.length - 1] = ' \\dots $$';
    return blockMathParts.join('$$');
  }

  // Count occurrences of $
  const inlineMathParts = text.split(/(?<!\\)\$/);
  if (inlineMathParts.length % 2 === 0) {
    inlineMathParts[inlineMathParts.length - 1] = ' \\dots $';
    return inlineMathParts.join('$');
  }
  return text;
}

const CRT_QUICK_REACTIONS: ReadonlyArray<{
  label: string;
  expression: string;
  gesture: string;
}> = [
  { label: 'Wink', expression: 'flirty', gesture: 'wink' },
  { label: 'Laugh', expression: 'happy', gesture: 'giggle' },
  { label: 'Pat', expression: 'shy', gesture: 'headpat' },
  { label: 'Blush', expression: 'shy', gesture: 'blushMelt' },
  { label: 'Kiss', expression: 'flirty', gesture: 'blowKiss' },
  { label: 'Smug', expression: 'flirty', gesture: 'smug' },
  { label: 'Pout', expression: 'pouty', gesture: 'pout' },
  { label: 'Glare', expression: 'pouty', gesture: 'glare' },
  { label: 'Gasp', expression: 'surprised', gesture: 'surprisedJolt' },
  { label: 'Confused', expression: 'neutral', gesture: 'confused' },
  { label: 'Cry', expression: 'sad', gesture: 'teary' },
  { label: 'Sleepy', expression: 'sleepy', gesture: 'yawn' },
];

export interface CinematicStageProps {
  onOpenSettings?: () => void;
}

export function CinematicStage({ onOpenSettings }: CinematicStageProps) {
  const {
    messages,
    streamingContent,
    bridgeStatus,
    currentEmotion,
    isThinking,
    isTalking,
    avatarScale,
    chemicals,
    sendMessage,
  } = useNeuralStore(
    useShallow((state) => ({
      messages: state.messages,
      streamingContent: state.streamingContent,
      bridgeStatus: state.bridgeStatus,
      currentEmotion: state.currentEmotion,
      isThinking: state.isThinking,
      isTalking: state.isTalking,
      avatarScale: state.avatarScale,
      chemicals: state.chemicals,
      sendMessage: state.sendMessage,
    }))
  );

  const stageBg = useStageBackground();
  const stageAvatar = useStageAvatar();
  const isCrtMode = stageAvatar.renderMode === 'crt-dither';
  const chatEndRef = useRef<HTMLDivElement>(null);
  const stageBoxRef = useRef<HTMLDivElement>(null);
  const [stageSize, setStageSize] = useState({ width: 720, height: 760 });
  const [crtReaction, setCrtReaction] = useState<{
    id: number;
    expression?: string;
    gesture: string;
  } | null>(null);
  const [activeReactionLabel, setActiveReactionLabel] = useState<string | null>(null);

  const fireCrtReaction = (label: string, expression: string, gesture: string) => {
    setCrtReaction((prev) => ({ id: (prev?.id ?? 0) + 1, expression, gesture }));
    setActiveReactionLabel(label);
  };

  useEffect(() => {
    if (!activeReactionLabel) return;
    const t = window.setTimeout(() => setActiveReactionLabel(null), 1650);
    return () => window.clearTimeout(t);
  }, [activeReactionLabel, crtReaction?.id]);

  // Auto-react with a curious head tilt whenever Aiko starts thinking in CRT mode
  const prevThinkingCrtRef = useRef(false);
  useEffect(() => {
    const was = prevThinkingCrtRef.current;
    prevThinkingCrtRef.current = Boolean(isThinking);
    if (isCrtMode && !was && isThinking) {
      setCrtReaction((prev) => ({
        id: (prev?.id ?? 0) + 1,
        expression: 'neutral',
        gesture: 'curiousTilt',
      }));
    }
  }, [isCrtMode, isThinking]);

  useEffect(() => {
    const el = stageBoxRef.current;
    if (!el) return;
    const measure = () => {
      const rect = el.getBoundingClientRect();
      if (rect.width > 120 && rect.height > 120) {
        setStageSize({
          width: Math.round(rect.width),
          height: Math.round(rect.height),
        });
      }
    };
    measure();
    if (typeof ResizeObserver === 'undefined') return;
    const ro = new ResizeObserver(measure);
    ro.observe(el);
    return () => ro.disconnect();
  }, []);

  useEffect(() => {
    chatEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages, streamingContent]);

  return (
    <div className="flex-1 flex w-full h-full overflow-hidden">
      {/* Left Stage (68-70% width): Full-Body Live2D Companion Hero (hidden in face-only CRT mode) */}
      {!isCrtMode && (
        <div
          className="relative flex-1 h-full overflow-hidden flex flex-col items-center justify-center select-none"
          style={{
            background: stageBgCss(stageBg),
          }}
        >
          {/* Custom picture / animated GIF background (chosen in Settings > Appearance) */}
          {stageBg.mode === 'image' && stageBg.image && (
            <>
              <div
                className="absolute inset-0 pointer-events-none"
                style={{
                  backgroundImage: `url(${resolveStageMediaUrl(stageBg.image)})`,
                  backgroundSize: 'cover',
                  backgroundPosition: 'center',
                  filter: stageBg.blur ? `blur(${stageBg.blur}px)` : undefined,
                  transform: stageBg.blur ? 'scale(1.08)' : undefined,
                }}
              />
              <div
                className="absolute inset-0 pointer-events-none"
                style={{ background: `rgba(0, 0, 0, ${stageBg.dim / 100})` }}
              />
            </>
          )}

          {/* Custom video background (.mp4 / .webm / .mov) */}
          {stageBg.mode === 'video' && stageBg.video && (
            <>
              <video
                src={resolveStageMediaUrl(stageBg.video)}
                autoPlay
                loop
                muted
                playsInline
                className="absolute inset-0 w-full h-full object-cover pointer-events-none"
                style={{
                  filter: stageBg.blur ? `blur(${stageBg.blur}px)` : undefined,
                  transform: stageBg.blur ? 'scale(1.08)' : undefined,
                }}
              />
              <div
                className="absolute inset-0 pointer-events-none"
                style={{ background: `rgba(0, 0, 0, ${stageBg.dim / 100})` }}
              />
            </>
          )}

          {/* Mood-Reactive Ambient Aura (shifts with Aiko's current emotion) */}
          {moodAmbientCss(currentEmotion, stageBg.moodReactive) && (
            <div
              className="absolute inset-0 pointer-events-none transition-all duration-1000"
              style={{
                background: moodAmbientCss(currentEmotion, stageBg.moodReactive) || undefined,
              }}
            />
          )}

          {/* Subtle stardust particles floating in cosmic backdrop */}
          <AmbientParticlesCanvas />

          {/* Floating companion status pill */}
          <div className="absolute top-4 left-5 z-20 flex items-center gap-2 rounded-full border border-white/10 bg-black/40 px-3.5 py-1.5 backdrop-blur-md shadow-lg shadow-black/40">
            <span
              className="h-2 w-2 rounded-full animate-pulse"
              style={{
                background: bridgeStatus?.status === 'connected' ? 'var(--accent)' : '#a1a1aa',
                boxShadow: bridgeStatus?.status === 'connected' ? '0 0 10px var(--accent)' : 'none',
              }}
            />
            <span className="text-xs font-semibold text-white/90 tracking-wide">
              {bridgeStatus?.status === 'connected' ? 'Aiko Active' : 'Connecting...'}
            </span>
            <span className="text-[10px] text-white/40 font-mono">
              {isThinking ? '· thinking' : isTalking ? '· speaking' : `· ${currentEmotion}`}
            </span>
          </div>

          {/* One-click Live2D ↔ CRT Dot-Matrix switch */}
          <button
            type="button"
            onClick={() => setStageAvatar({ renderMode: 'crt-dither' })}
            className="absolute top-4 right-5 z-20 flex items-center gap-1.5 rounded-full border border-white/10 bg-black/40 px-3 py-1.5 text-[11px] font-mono text-white/75 hover:text-white hover:border-[var(--accent)]/40 backdrop-blur-md transition-all cursor-pointer"
            title="Switch to CRT Face Matrix mode"
          >
            <Sparkles size={12} />
            <span>Live2D</span>
          </button>

          {/* Live2D Avatar Canvas - Responsive Full-Body Framing */}
          <div ref={stageBoxRef} className="relative z-10 w-full h-full flex items-center justify-center overflow-hidden">
            {/* Size/position chosen in Settings > Appearance */}
            <DraggableAvatar>
              <Live2DAvatar
                modelUrl="/live2d/vivian/vivian.model3.json"
                isThinking={isThinking}
                isTalking={isTalking}
                emotion={currentEmotion}
                width={stageSize.width}
                height={stageSize.height}
                scale={Math.min(avatarScale * 0.96, 1.4)}
                chemicals={chemicals}
                interactive
              />
            </DraggableAvatar>
          </div>

          {/* Subtle bottom atmospheric fog (keeps heels fully visible) */}
          <div
            className="pointer-events-none absolute inset-x-0 bottom-0 h-20 z-10"
            style={{
              background:
                'linear-gradient(to top, rgba(13, 10, 20, 0.72) 0%, rgba(13, 10, 20, 0.22) 55%, transparent 100%)',
            }}
          />
        </div>
      )}

      {/* Chat & Voice Stream (expands cleanly when CRT Face mode is active) */}
      <aside
        aria-label="Conversation panel"
        className={
          isCrtMode
            ? 'flex-1 h-full flex flex-col bg-[#120e1a]/95 backdrop-blur-xl relative z-20 overflow-hidden'
            : 'w-[380px] lg:w-[440px] xl:w-[480px] shrink-0 h-full flex flex-col border-l border-white/[0.08] bg-[#120e1a]/95 backdrop-blur-xl relative z-20'
        }
        style={
          isCrtMode
            ? {
                background:
                  'radial-gradient(ellipse 70% 45% at 50% 18%, rgba(168, 130, 255, 0.11) 0%, rgba(18, 14, 26, 0.98) 65%)',
              }
            : undefined
        }
      >
        {/* Header message */}
        <div className="relative px-6 pt-4 pb-3 border-b border-white/[0.06] flex items-center justify-between select-none">
          {isCrtMode ? (
            <div className="flex items-center gap-2 rounded-full border border-white/10 bg-white/[0.03] px-3 py-1">
              <span
                className="h-2 w-2 rounded-full animate-pulse"
                style={{
                  background: 'var(--accent)',
                  boxShadow: '0 0 10px var(--accent)',
                }}
              />
              <span className="text-[11px] font-medium text-white/80">
                {isThinking ? 'Thinking' : isTalking ? 'Speaking' : activeReactionLabel || currentEmotion}
              </span>
            </div>
          ) : (
            <div className="w-2" />
          )}

          <div className="text-center">
            <h2 className="text-sm font-bold text-white tracking-wide">Say hi to Aiko</h2>
            <p className="mt-0.5 text-xs text-white/45">Type a message below, or tap the mic and just talk.</p>
          </div>

          {isCrtMode ? (
            <button
              type="button"
              onClick={() => setStageAvatar({ renderMode: 'live2d' })}
              className="flex items-center gap-1.5 rounded-full border border-[var(--accent)]/40 bg-[var(--accent)]/15 px-3 py-1.5 text-[11px] font-mono text-[var(--accent)] hover:bg-[var(--accent)]/25 transition-all cursor-pointer"
              title="Switch back to Full-Body Live2D mode"
            >
              <Monitor size={12} />
              <span>CRT Matrix</span>
            </button>
          ) : (
            <div className="w-2" />
          )}
        </div>

        {/* Docked compact CRT Face header when messages are present */}
        {isCrtMode && messages.length > 0 && (
          <div className="flex flex-col items-center pt-3 pb-2 border-b border-white/[0.05] bg-black/15">
            <div
              className="rounded-2xl overflow-hidden"
              title="Click Aiko's face for a reaction, double-click for sparkle!"
            >
              <Live2DAvatar
                modelUrl="/live2d/vivian/vivian.model3.json"
                isThinking={isThinking}
                isTalking={isTalking}
                emotion={currentEmotion}
                width={172}
                height={172}
                scale={1.0}
                chemicals={chemicals}
                interactive
                faceOnly
                reactionTrigger={crtReaction}
              />
            </div>
            <div className="mt-1.5 flex flex-wrap items-center justify-center gap-1 px-3">
              {CRT_QUICK_REACTIONS.map((r) => (
                <button
                  key={r.label}
                  type="button"
                  onClick={() => fireCrtReaction(r.label, r.expression, r.gesture)}
                  className={`px-2 py-0.5 rounded-full text-[10px] font-mono border transition-all cursor-pointer ${
                    activeReactionLabel === r.label
                      ? 'border-[var(--accent)]/60 bg-[var(--accent)]/20 text-[var(--accent)]'
                      : 'border-white/[0.08] bg-white/[0.02] text-white/50 hover:text-white/90 hover:border-[var(--accent)]/35'
                  }`}
                >
                  {r.label}
                </button>
              ))}
            </div>
          </div>
        )}

        {/* Vertical Message Stream */}
        <div
          className={`relative flex-1 overflow-y-auto px-5 py-4 custom-scrollbar space-y-4 ${
            isCrtMode ? 'w-full max-w-2xl mx-auto' : ''
          }`}
        >
          {messages.length === 0 ? (
            <div className="h-full flex flex-col items-center justify-center text-center p-5 text-white/40">
              {isCrtMode ? (
                <div className="flex flex-col items-center mb-3">
                  <div
                    className="rounded-3xl overflow-hidden"
                    title="Click Aiko's face for a reaction, double-click for sparkle!"
                  >
                    <Live2DAvatar
                      modelUrl="/live2d/vivian/vivian.model3.json"
                      isThinking={isThinking}
                      isTalking={isTalking}
                      emotion={currentEmotion}
                      width={240}
                      height={240}
                      scale={1.0}
                      chemicals={chemicals}
                      interactive
                      faceOnly
                      reactionTrigger={crtReaction}
                    />
                  </div>
                  <div className="mt-2 flex flex-wrap items-center justify-center gap-1.5 max-w-[340px]">
                    {CRT_QUICK_REACTIONS.map((r) => (
                      <button
                        key={r.label}
                        type="button"
                        onClick={() => fireCrtReaction(r.label, r.expression, r.gesture)}
                        className={`px-2.5 py-0.5 rounded-full text-[10.5px] font-mono border transition-all cursor-pointer ${
                          activeReactionLabel === r.label
                            ? 'border-[var(--accent)]/60 bg-[var(--accent)]/20 text-[var(--accent)] shadow-[0_0_12px_rgba(184,154,255,0.25)]'
                            : 'border-white/[0.08] bg-white/[0.03] text-white/55 hover:text-white hover:border-[var(--accent)]/40 hover:bg-[var(--accent)]/10'
                        }`}
                      >
                        {r.label}
                      </button>
                    ))}
                  </div>
                </div>
              ) : (
                <Sparkles size={24} className="text-[var(--accent)]/60 mb-2.5" />
              )}
              <p className="text-xs font-semibold text-white/80">Ready when you are</p>
              <p className="text-[11px] text-white/45 mt-1 max-w-[260px]">
                Drop a course PDF, ask Aiko to help on your PC, or start a daily study / recap session:
              </p>
              <div className="mt-4 grid grid-cols-2 gap-2 w-full max-w-[320px] text-left">
                {[
                  {
                    badge: '📚 Gentle Study',
                    title: 'Teach Me Gently',
                    prompt:
                      'Teach me gently without the stress: I want to break down my study topic step-by-step. Comfort before correcting, draw it out clearly with formulas and diagrams, and check in as we go.',
                  },
                  {
                    badge: '🖥️ PC Helper',
                    title: 'Check My Screen',
                    prompt:
                      'Look at my screen and summarize what I am working on right now, plus suggest the next step.',
                  },
                  {
                    badge: '🌙 Daily Recap',
                    title: 'Evening Summary',
                    prompt:
                      'Give me a short evening recap of what we worked on today and help me plan my top 3 priorities for tomorrow.',
                  },
                  {
                    badge: '🎨 Customize',
                    title: 'Background & Persona',
                    action: () => onOpenSettings?.(),
                  },
                ].map((chip) => (
                  <button
                    key={chip.badge}
                    type="button"
                    onClick={() => (chip.action ? chip.action() : sendMessage(chip.prompt!))}
                    className="flex flex-col gap-0.5 p-2.5 rounded-xl border border-white/[0.08] bg-white/[0.03] hover:bg-white/[0.07] hover:border-[var(--accent)]/40 transition-all cursor-pointer text-left"
                  >
                    <span className="text-[10px] font-semibold text-[var(--accent)]">{chip.badge}</span>
                    <span className="text-[11.5px] font-medium text-white/85">{chip.title}</span>
                  </button>
                ))}
              </div>
            </div>
          ) : (
            <>
              <AnimatePresence mode="popLayout" initial={false}>
                {messages.map((msg: any, i: number) => (
                  <ChatBubble
                    key={(msg.id || msg.timestamp || 'msg') + '-' + i}
                    id={msg.id}
                    role={msg.role}
                    content={msg.content}
                    emotion={msg.emotion}
                    timestamp={msg.timestamp}
                    attachments={msg.attachments}
                  />
                ))}
              </AnimatePresence>

              {/* Streaming bubble */}
              <AnimatePresence>
                {streamingContent && (
                  <motion.div initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0 }} className="flex w-full">
                    <div className="flex gap-3 max-w-[95%]">
                      <div className="w-7 h-7 rounded-lg bg-[var(--acc)]/15 border border-[var(--acc)]/30 flex items-center justify-center shrink-0 mt-0.5">
                        <Zap size={13} className="text-[var(--acc)] animate-pulse" />
                      </div>
                      <div className="flex flex-col gap-1 min-w-0">
                        <span className="text-[11px] font-bold uppercase tracking-wider text-[var(--acc)]">Aiko</span>
                        <div className="text-[13px] leading-relaxed text-white/90 selectable markdown-content">
                          <ReactMarkdown remarkPlugins={[remarkGfm, remarkMath]}>
                            {maskUnclosedLatex(streamingContent)}
                          </ReactMarkdown>
                          <span className="inline-block w-1.5 h-3.5 bg-[var(--acc)] ml-1 animate-pulse align-middle" />
                        </div>
                      </div>
                    </div>
                  </motion.div>
                )}
              </AnimatePresence>

              {/* Thinking Loader */}
              <AnimatePresence>
                {isThinking && !streamingContent && (
                  <motion.div initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0 }} className="flex items-center gap-3 py-2 text-white/60">
                    <NeuralNode />
                    <span className="text-xs font-medium tracking-wide">Aiko is thinking...</span>
                    <ThinkingDots />
                  </motion.div>
                )}
              </AnimatePresence>

              <div ref={chatEndRef} className="h-2" />
            </>
          )}
        </div>

        {/* Bottom Input Dock with hands-free caption */}
        <div className="p-3 border-t border-white/[0.06] bg-black/30 backdrop-blur-md">
          <div className={isCrtMode ? 'w-full max-w-2xl mx-auto' : ''}>
            <InputDock />
            <p className="mt-2 text-center text-[10px] text-white/35 select-none">
              Tap the mic to talk hands-free, or hold it down for push-to-talk.
            </p>
          </div>
        </div>
      </aside>
    </div>
  );
}

export default CinematicStage;
