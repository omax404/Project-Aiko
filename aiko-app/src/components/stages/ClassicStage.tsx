import { useEffect, useRef } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import remarkMath from 'remark-math';
import rehypeKatex from 'rehype-katex';
import 'katex/dist/katex.min.css';
import { Zap } from 'lucide-react';
import { ChatBubble } from '../ChatBubble';
import { InputDock } from '../InputDock';
import { WelcomeScreen } from '../ui/WelcomeScreen';
import { NeuralNode } from '../ui/NeuralNode';
import { ThinkingDots } from '../ui/ThinkingDots';
import { SkeletonLoader } from '../SkeletonLoader';
import { DashboardStats } from '../ui/DashboardStats';
import { useNeuralStore, getHubUrl } from '../../store/useNeuralStore';
import { useShallow } from 'zustand/react/shallow';
import { maskUnclosedLatex } from './CinematicStage';

export interface ClassicStageProps {
  activeArtifactCode?: string | null;
}

export function ClassicStage({ activeArtifactCode }: ClassicStageProps) {
  const {
    messages,
    streamingContent,
    loadSessions,
    isSidebarOpen,
    toggleSidebar,
    sendMessage,
    isThinking,
    bridgeStatus,
    isTalking,
    currentEmotion,
    avatarScale,
    setAvatarScale,
    chemicals,
  } = useNeuralStore(
    useShallow((state) => ({
      messages: state.messages,
      streamingContent: state.streamingContent,
      loadSessions: state.loadSessions,
      isSidebarOpen: state.isSidebarOpen,
      toggleSidebar: state.toggleSidebar,
      sendMessage: state.sendMessage,
      isThinking: state.isThinking,
      bridgeStatus: state.bridgeStatus,
      isTalking: state.isTalking,
      currentEmotion: state.currentEmotion,
      avatarScale: state.avatarScale,
      setAvatarScale: state.setAvatarScale,
      chemicals: state.chemicals,
    }))
  );

  const chatEndRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    chatEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages, streamingContent]);

  return (
    <motion.div
      animate={{
        width: activeArtifactCode ? '42%' : '100%',
      }}
      transition={{
        type: 'spring',
        damping: 25,
        stiffness: 120,
      }}
      className="h-full flex overflow-hidden border-r border-white/[0.04]"
      style={{ flex: '0 0 auto', minWidth: 0, flexShrink: 1 }}
    >
      {/* Chat area */}
      <main
        id="main-content"
        tabIndex={-1}
        aria-label="Chat conversation"
        style={{
          flex: 1,
          display: 'flex',
          flexDirection: 'column',
          overflow: 'hidden',
          position: 'relative',
          background: 'var(--bg-base)',
        }}
        className="group/chat"
      >
        {/* Messages */}
        <div className="relative z-10 flex-1 overflow-y-auto custom-scrollbar" style={{ padding: '24px 24px 0' }}>
          <div style={{ maxWidth: 680, margin: '0 auto', display: 'flex', flexDirection: 'column', paddingBottom: 160 }}>
            {messages.length === 0 ? (
              <WelcomeScreen
                onRecall={async () => {
                  await loadSessions();
                  if (!isSidebarOpen) toggleSidebar();
                }}
                onStartPrompt={sendMessage}
              />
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
                    <motion.div initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0 }}
                      className="flex w-full mb-12">
                      <div className="flex gap-6 max-w-[85%]">
                        <div className="w-9 h-9 rounded-xl bg-[var(--acc)]/10 border border-[var(--acc)]/30 shadow-accent-glow flex items-center justify-center flex-shrink-0 mt-1">
                          <Zap size={16} className="text-[var(--acc)] animate-pulse" />
                        </div>
                        <div className="flex flex-col gap-1">
                          <span className="text-[12px] font-bold uppercase tracking-widest text-[var(--acc)] px-1">Aiko</span>
                          <div className="text-[15px] leading-[1.8] text-[var(--t1)] selectable markdown-content">
                            <ReactMarkdown 
                              remarkPlugins={[remarkGfm, remarkMath]}
                              rehypePlugins={[[rehypeKatex, { throwOnError: false }]]}
                              components={{
                                img: ({ node, src, alt, ...props }) => {
                                  if (!src) return null;
                                  const hubUrl = getHubUrl();
                                  const absoluteSrc = src.startsWith('http') || src.startsWith('data:') ? src : `${hubUrl}${src}`;
                                  
                                  const isSticker = src.includes('/stickers/') && !src.includes('selfie') && !src.includes('gen_');
                                  if (isSticker) {
                                    return (
                                      <img 
                                        src={absoluteSrc} 
                                        alt={alt || "sticker"} 
                                        className="w-28 h-28 object-contain my-2 inline-block transition-transform hover:scale-110 duration-200 cursor-pointer drop-shadow-[0_4px_12px_rgba(0,0,0,0.15)]"
                                        {...props}
                                      />
                                    );
                                  }
                                  return <img src={absoluteSrc} alt={alt} className="max-w-[320px] max-h-[480px] rounded-xl my-2 object-cover shadow-lg border border-white/10" {...props} />;
                                }
                              }}
                            >
                              {maskUnclosedLatex(streamingContent)}
                            </ReactMarkdown>
                            <span className="inline-block w-0.5 h-4 bg-[var(--acc)] ml-0.5 animate-pulse align-middle" />
                          </div>
                        </div>
                      </div>
                    </motion.div>
                  )}
                </AnimatePresence>

                {/* Thinking Loader — Advanced Neural Style */}
                <AnimatePresence>
                  {isThinking && !streamingContent && (
                    <motion.div
                      initial={{ opacity: 0, y: 10 }}
                      animate={{ opacity: 1, y: 0 }}
                      exit={{ opacity: 0, transition: { duration: 0.2 } }}
                      className="flex items-start gap-6 px-1 py-6 w-full"
                      aria-live="polite"
                      aria-busy="true"
                    >
                      <div className="w-9 h-9 flex items-center justify-center flex-shrink-0 mt-0.5">
                        <NeuralNode />
                      </div>
                      <div className="flex flex-col gap-2.5 flex-1">
                        <div className="flex items-center gap-3">
                          <span className="text-[12px] font-semibold uppercase tracking-wider text-[var(--accent)]/60">Neural_Synthesis</span>
                          <ThinkingDots />
                        </div>
                        <SkeletonLoader />
                      </div>
                    </motion.div>
                  )}
                </AnimatePresence>
                <div ref={chatEndRef} className="h-4" />
              </>
            )}
          </div>
        </div>

        {/* Input bar — floating at bottom */}
        <div className="absolute bottom-0 left-0 w-full z-20 pointer-events-none" style={{
          padding: '0 0 16px 0',
          background: 'linear-gradient(to top, var(--bg-base) 85%, transparent)',
        }}>
          <div className="pointer-events-auto">
            <InputDock />
          </div>
        </div>
      </main>

      {/* Right panel — Live2D + stats */}
      <DashboardStats
        bridgeStatus={bridgeStatus}
        isThinking={isThinking}
        isTalking={isTalking}
        currentEmotion={currentEmotion}
        avatarScale={avatarScale}
        setAvatarScale={setAvatarScale}
        chemicals={chemicals}
        isCompact={!!activeArtifactCode}
      />
    </motion.div>
  );
}

export default ClassicStage;
