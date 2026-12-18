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
      {/* Left Stage (68-70% width): Live2D Companion Hero */}
      <div
        className="relative flex-1 h-full overflow-hidden flex flex-col items-center justify-center select-none"
        style={{
          background: isCrtMode
            ? 'radial-gradient(circle at 50% 42%, #0c1f1c 0%, #050a0a 68%, #020505 100%)'
            : stageBgCss(stageBg),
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
        <div className="absolute top-4 left-5 z-10 flex items-center gap-2 rounded-full border border-white/10 bg-black/40 px-3.5 py-1.5 backdrop-blur-md shadow-lg shadow-black/40">
          <span
            className="h-2 w-2 rounded-full animate-pulse"
            style={{
              background: isCrtMode
                ? '#74f5d6'
                : bridgeStatus?.status === 'connected'
                  ? 'var(--accent)'
                  : '#a1a1aa',
              boxShadow: isCrtMode
                ? '0 0 10px #74f5d6'
                : bridgeStatus?.status === 'connected'
                  ? '0 0 10px var(--accent)'
                  : 'none',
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
          onClick={() => setStageAvatar({ renderMode: isCrtMode ? 'live2d' : 'crt-dither' })}
          className={`absolute top-4 right-5 z-20 flex items-center gap-1.5 rounded-full border px-3 py-1.5 text-[11px] font-mono backdrop-blur-md transition-all cursor-pointer ${
            isCrtMode
              ? 'border-emerald-400/40 bg-emerald-950/70 text-emerald-200 hover:bg-emerald-900/70'
              : 'border-white/10 bg-black/40 text-white/75 hover:text-white hover:border-white/25'
          }`}
          title="Switch between Full Live2D and CRT Dot-Matrix shader"
        >
          {isCrtMode ? <Monitor size={12} /> : <Sparkles size={12} />}
          <span>{isCrtMode ? 'CRT Matrix' : 'Live2D'}</span>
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

      {/* Right Column (30-32% width): Chat & Voice Stream */}
      <aside
        aria-label="Conversation panel"
        className="w-[380px] lg:w-[440px] xl:w-[480px] shrink-0 h-full flex flex-col border-l border-white/[0.08] bg-[#120e1a]/95 backdrop-blur-xl relative z-20"
      >
        {/* Header message */}
        <div className="px-6 pt-5 pb-3 border-b border-white/[0.05] text-center select-none">
          <h2 className="text-sm font-bold text-white tracking-wide">Say hi to Aiko</h2>
          <p className="mt-1 text-xs text-white/45">Type a message below, or tap the mic and just talk.</p>
        </div>

        {/* Vertical Message Stream */}
        <div className="relative flex-1 overflow-y-auto px-5 py-4 custom-scrollbar space-y-4">
          {messages.length === 0 ? (
            <div className="h-full flex flex-col items-center justify-center text-center p-5 text-white/40">
              <Sparkles size={24} className="text-[var(--accent)]/60 mb-2.5" />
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
          <InputDock />
          <p className="mt-2 text-center text-[10px] text-white/35 select-none">
            Tap the mic to talk hands-free, or hold it down for push-to-talk.
          </p>
        </div>
      </aside>
    </div>
  );
}

export default CinematicStage;
