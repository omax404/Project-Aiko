import React, { useEffect, useRef, useState } from 'react';
import { useNeuralStore } from '../store/useNeuralStore';
import { useShallow } from 'zustand/react/shallow';
import { useLive2DExpression } from '../animation/useLive2DExpression';
import { resolveEmotionProfile } from '../animation/emotionProfile';
import {
  createCrtDitherFilter,
  disposeCrtDitherFilter,
  resolveMoodPhosphorTint,
  type CrtDitherFilter,
} from '../animation/crtDitherFilter';
import { amplitudeBus } from '../store/audioAmplitudeBus';
import { useStageAvatar } from '../stageAvatar';

interface Live2DAvatarProps {
  modelUrl: string;
  isThinking?: boolean;
  isTalking?: boolean;
  emotion?: string;
  width?: number;
  height?: number;
  scale?: number;
  amplitude?: number;
  chemicals?: {
    dopamine: number;
    serotonin: number;
    cortisol: number;
    adrenaline: number;
    oxytocin?: number;
    melatonin?: number;
  };
  offsetX?: number;
  offsetY?: number;
  interactive?: boolean;
  /** Crop & zoom tightly onto Vivian's face (ideal for compact CRT dot-matrix mode). */
  faceOnly?: boolean;
  /** Imperative reaction trigger (increment `id` to fire an expression + gesture). */
  reactionTrigger?: { id: number; expression?: string; gesture: string } | null;
}

const FACE_CLICK_REACTIONS: ReadonlyArray<{ expression: string; gesture: string }> = [
  { expression: 'flirty', gesture: 'wink' },
  { expression: 'happy', gesture: 'giggle' },
  { expression: 'shy', gesture: 'headpat' },
  { expression: 'shy', gesture: 'blushMelt' },
  { expression: 'flirty', gesture: 'blowKiss' },
  { expression: 'surprised', gesture: 'surprisedJolt' },
  { expression: 'flirty', gesture: 'smug' },
  { expression: 'pouty', gesture: 'pout' },
  { expression: 'happy', gesture: 'starstruck' },
  { expression: 'shy', gesture: 'flustered' },
  { expression: 'neutral', gesture: 'confused' },
  { expression: 'pouty', gesture: 'glare' },
];

const IDLE_SPONTANEOUS_REACTIONS: ReadonlyArray<{ expression: string; gesture: string }> = [
  { expression: 'neutral', gesture: 'curiousTilt' },
  { expression: 'flirty', gesture: 'wink' },
  { expression: 'neutral', gesture: 'thinkingDeep' },
  { expression: 'happy', gesture: 'nod' },
  { expression: 'sleepy', gesture: 'yawn' },
];

function requestMotion(model: any, name: string) {
  try {
    const motion = model?.motion?.(name);
    if (motion && typeof motion.catch === 'function') motion.catch(() => {});
  } catch (_) {}
}

export const Live2DAvatar: React.FC<Live2DAvatarProps> = React.memo(({
  modelUrl,
  isThinking,
  isTalking,
  emotion = 'neutral',
  width = 400,
  height = 500,
  scale: externalScale = 1.0,
  amplitude = 0,
  chemicals,
  offsetX = 0,
  offsetY = 0,
  interactive = false,
  faceOnly = false,
  reactionTrigger = null,
}) => {
  // Note: `streamingContent` and `amplitude` are intentionally read directly inside
  // `useLive2DExpression`'s 60fps tick via `useNeuralStore.getState()` so token
  // streaming and audio amplitude never cause React re-renders of the canvas container.
  const {
    chemicals: storeChemicals,
    messages,
    isThinking: storeIsThinking,
  } = useNeuralStore(useShallow((state) => ({
    chemicals: state.chemicals,
    messages: state.messages,
    isThinking: state.isThinking,
  })));
  const currentChemicals = chemicals || storeChemicals;

  const canvasRef = useRef<HTMLCanvasElement>(null);
  const appRef = useRef<any>(null);
  const modelRef = useRef<any>(null);
  const pixiRef = useRef<typeof import('pixi.js') | null>(null);
  const crtFilterRef = useRef<CrtDitherFilter | null>(null);
  const stageAvatar = useStageAvatar();
  const stageAvatarRef = useRef(stageAvatar);
  stageAvatarRef.current = stageAvatar;
  const [error, setError] = useState<string | null>(null);
  const [loaded, setLoaded] = useState(false);

  // Hook driving autonomous expression physics, blink, saccade, breathing, boba, and vowel lip sync loops
  const { triggerExpression, playGesture, setGaze } = useLive2DExpression(modelRef, currentChemicals, {
    loaded,
    isThinking,
    isTalking,
    mouthAmplitude: amplitude,
    emotion,
  });

  const faceReactionIdxRef = useRef(0);
  const lastReactionTriggerIdRef = useRef<number | null>(null);

  // Fire external reaction triggers (reaction buttons, chat events, etc.)
  useEffect(() => {
    if (!loaded || !reactionTrigger) return;
    if (lastReactionTriggerIdRef.current === reactionTrigger.id) return;
    lastReactionTriggerIdRef.current = reactionTrigger.id;
    if (reactionTrigger.expression) {
      triggerExpression(reactionTrigger.expression, 0.92, 420);
    }
    playGesture(reactionTrigger.gesture, { force: true });
  }, [loaded, reactionTrigger, triggerExpression, playGesture]);

  // Smooth global cursor gaze tracking (zero React re-renders; updates spring target ref directly)
  useEffect(() => {
    if (!loaded) return;
    const handlePointerMove = (ev: PointerEvent) => {
      const canvas = canvasRef.current;
      if (!canvas) return;
      const rect = canvas.getBoundingClientRect();
      if (rect.width <= 0 || rect.height <= 0) return;
      const faceCenterX = rect.left + rect.width * 0.5;
      const faceCenterY = rect.top + rect.height * (faceOnly ? 0.5 : 0.34);
      const nx = (ev.clientX - faceCenterX) / Math.max(rect.width * 0.65, 220);
      const ny = -(ev.clientY - faceCenterY) / Math.max(rect.height * 0.65, 220);
      setGaze(nx, ny);
    };
    window.addEventListener('pointermove', handlePointerMove, { passive: true });
    return () => window.removeEventListener('pointermove', handlePointerMove);
  }, [loaded, setGaze, faceOnly]);

  // Live typing reactivity: glance attentively toward the chat box & perk up when the user types
  const lastTypingReactRef = useRef(0);
  useEffect(() => {
    if (!loaded || !interactive) return;
    const onKeyDown = (ev: KeyboardEvent) => {
      const target = ev.target as HTMLElement | null;
      const isTextInput =
        target?.tagName === 'TEXTAREA' ||
        target?.tagName === 'INPUT' ||
        Boolean(target?.isContentEditable);
      if (!isTextInput) return;

      // Subtle attentive gaze down toward the typing dock
      setGaze(0.06, -0.58);

      const now = performance.now();
      if (ev.key === 'Enter' && !ev.shiftKey) {
        triggerExpression('happy', 0.72, 340);
        playGesture('nod', { force: true });
        lastTypingReactRef.current = now;
        return;
      }
      if (now - lastTypingReactRef.current > 7000 && ev.key.length === 1) {
        lastTypingReactRef.current = now;
        playGesture('curiousTilt');
      }
    };
    window.addEventListener('keydown', onKeyDown, { passive: true });
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [loaded, interactive, setGaze, triggerExpression, playGesture]);

  // Spontaneous living micro-reactions during quiet idle periods (keeps her feeling alive)
  const idleReactIdxRef = useRef(0);
  useEffect(() => {
    if (!loaded || !interactive) return;
    const timer = window.setInterval(() => {
      if (document.hidden) return;
      const st = useNeuralStore.getState();
      if (st.isThinking || st.isTalking || st.streamingContent) return;
      const next = IDLE_SPONTANEOUS_REACTIONS[idleReactIdxRef.current % IDLE_SPONTANEOUS_REACTIONS.length]!;
      idleReactIdxRef.current += 1;
      triggerExpression(next.expression, 0.72, 460);
      playGesture(next.gesture);
    }, 15000);
    return () => window.clearInterval(timer);
  }, [loaded, interactive, triggerExpression, playGesture]);

  const lastHoverReactRef = useRef(0);
  const handleAvatarHover = () => {
    if (!loaded || !interactive) return;
    const now = performance.now();
    if (now - lastHoverReactRef.current < 4500) return;
    lastHoverReactRef.current = now;
    triggerExpression('happy', 0.78, 360);
    playGesture('greet');
  };

  const handleAvatarInteract = (ev?: React.MouseEvent<HTMLDivElement>) => {
    if (faceOnly) {
      const next = FACE_CLICK_REACTIONS[faceReactionIdxRef.current % FACE_CLICK_REACTIONS.length]!;
      faceReactionIdxRef.current += 1;
      triggerExpression(next.expression, 0.92, 400);
      playGesture(next.gesture, { force: true });
      return;
    }
    if (ev && canvasRef.current) {
      const rect = canvasRef.current.getBoundingClientRect();
      const relY = rect.height > 0 ? (ev.clientY - rect.top) / rect.height : 0.5;
      if (relY < 0.36) {
        // Head-pat zone: cozy eyes closed, blush + happy lean
        triggerExpression('shy', 0.92, 420);
        playGesture('headpat', { force: true });
        return;
      }
      if (relY < 0.48) {
        // Cheek/face zone: playful curious tilt
        triggerExpression('flirty', 0.85, 420);
        playGesture('curiousTilt', { force: true });
        return;
      }
    }
    triggerExpression('happy', 0.88, 450);
    playGesture('greet', { force: true });
    requestMotion(modelRef.current, 'greet');
  };

  const handleAvatarDoubleClick = () => {
    triggerExpression(faceOnly ? 'happy' : 'flirty', 0.94, 360);
    playGesture(faceOnly ? 'starstruck' : 'wink', { force: true });
  };

  const wasThinkingRef = useRef(false);
  const lastReactedReplyRef = useRef<string | null>(null);
  const assistantAtRequestStartRef = useRef<string | null>(null);

  // React once when a reply finishes. The backend's semantic emotion drives
  // both the sustained expression (above) and this short, cooldown-limited gesture.
  useEffect(() => {
    const wasThinking = wasThinkingRef.current;
    wasThinkingRef.current = !!storeIsThinking;
    const latestAssistant = [...messages].reverse().find((message) => message.role === 'assistant');
    const latestAssistantKey = latestAssistant?.id || latestAssistant?.timestamp || null;

    if (storeIsThinking) {
      assistantAtRequestStartRef.current = latestAssistantKey;
      return;
    }
    if (!wasThinking || storeIsThinking) return;

    if (!latestAssistant) return;
    const responseKey = latestAssistantKey;
    if (!responseKey || lastReactedReplyRef.current === responseKey) return;
    if (responseKey === assistantAtRequestStartRef.current) return;
    lastReactedReplyRef.current = responseKey;

    const profile = resolveEmotionProfile(latestAssistant.emotion || emotion);
    if (profile.gesture) playGesture(profile.gesture);
  }, [storeIsThinking, messages, emotion, playGesture]);

  useEffect(() => {
    if (!canvasRef.current) return;
    let destroyed = false;

    const init = async () => {
      try {
        if (!(window as any).Live2DCubismCore) {
          throw new Error('Live2DCubismCore not loaded. Check live2dcubismcore.min.js in public/live2d/');
        }

        const PIXI = await import('pixi.js');
        pixiRef.current = PIXI;
        (window as any).PIXI = PIXI;
        const { Live2DModel } = await import('pixi-live2d-display/cubism4');
        Live2DModel.registerTicker(PIXI.Ticker);

        if (destroyed) return;

        const app = new PIXI.Application({
          view: canvasRef.current!,
          backgroundAlpha: 0,
          width,
          height,
          autoStart: true,
          resolution: Math.min(window.devicePixelRatio || 1, 2),
          autoDensity: true,
          antialias: true,
          powerPreference: 'high-performance',
        });

        appRef.current = app;

        const model = await Live2DModel.from(modelUrl, {
          idleMotionGroup: 'idle',
          autoInteract: false,
        });

        if (destroyed) {
          app.destroy(false);
          return;
        }

        modelRef.current = model;
        model.autoUpdate = true;

        // Disable pixi-live2d-display's internal focusController, eyeBlink & generic breath
        // so they never fight our 6-layer procedural animation + Cubism 4 physics engine.
        try {
          (model as any).autoInteract = false;
          if (model.internalModel) {
            (model.internalModel as any).eyeBlink = undefined;
            (model.internalModel as any).breath = undefined;
          }
        } catch (_) {}

        const applyFraming = () => {
          const modelW = model.internalModel.originalWidth;
          const modelH = model.internalModel.originalHeight;
          model.anchor.set(0.5, 0.5);
          if (faceOnly) {
            const portraitSpan = Math.min(width, height);
            const faceScale = ((portraitSpan * 5.4) / modelH) * externalScale;
            model.scale.set(faceScale);
            model.position.set(width * 0.36 + offsetX, height * 1.42 + offsetY);
          } else {
            const scaleX = (width * 0.95) / modelW;
            const scaleY = (height * 0.95) / modelH;
            model.scale.set(Math.min(scaleX, scaleY) * externalScale);
            model.position.set(width / 2 + offsetX, height / 2 + offsetY);
          }
        };

        applyFraming();

        app.stage.addChild(model);
        app.stage.filterArea = app.screen;

        const initialAvatar = stageAvatarRef.current;
        if (initialAvatar.renderMode === 'crt-dither') {
          const filter = crtFilterRef.current ?? createCrtDitherFilter(PIXI, {
            cellSize: initialAvatar.crtCellSize,
            contrast: initialAvatar.crtContrast,
            ditherStrength: initialAvatar.crtDitherMix,
          });
          filter.resolution = app.renderer.resolution;
          crtFilterRef.current = filter;
          app.stage.filters = [filter];
        } else {
          app.stage.filters = null;
        }

        const onCrtTicker = (delta: number) => {
          const filter = crtFilterRef.current;
          const avatarCfg = stageAvatarRef.current;
          if (!filter || avatarCfg.renderMode !== 'crt-dither') return;

          const dt = Math.max(0.001, Math.min(0.05, (delta || 1) / 60));
          const storeState = useNeuralStore.getState();
          const liveAmp = Math.max(0, Math.min(1, Math.max(amplitudeBus.getCurrent(), storeState.amplitude || 0)));

          filter.uniforms.uCellSize = faceOnly
            ? Math.max(1.5, avatarCfg.crtCellSize * 0.55)
            : avatarCfg.crtCellSize;
          filter.uniforms.uContrast = avatarCfg.crtContrast;
          filter.uniforms.uDitherStrength = avatarCfg.crtDitherMix;
          filter.uniforms.uAmplitude = liveAmp;
          filter.uniforms.uTime += dt;

          const targetTint = resolveMoodPhosphorTint({
            preset: avatarCfg.crtPhosphor,
            isThinking: Boolean(storeState.isThinking),
            isStreaming: Boolean(storeState.streamingContent),
            emotion: storeState.currentEmotion || emotion,
            chemicals: storeState.chemicals,
          });
          const colorBuf = filter.uniforms.uColor;
          const blend = 1 - Math.exp(-4.5 * dt);
          if (colorBuf.length >= 3) {
            colorBuf[0] = (colorBuf[0] ?? targetTint[0]) + (targetTint[0] - (colorBuf[0] ?? targetTint[0])) * blend;
            colorBuf[1] = (colorBuf[1] ?? targetTint[1]) + (targetTint[1] - (colorBuf[1] ?? targetTint[1])) * blend;
            colorBuf[2] = (colorBuf[2] ?? targetTint[2]) + (targetTint[2] - (colorBuf[2] ?? targetTint[2])) * blend;
          }
        };
        app.ticker.add(onCrtTicker);

        app.renderer.render(app.stage);

        requestMotion(model, 'idle');

        setLoaded(true);
        console.log('[Live2D] Model loaded:', modelUrl);

        // Power Optimization: Throttle PIXI renderer FPS when window/tab is hidden
        const handleVisibility = () => {
          if (app && app.ticker) {
            app.ticker.maxFPS = document.hidden ? 15 : 60;
          }
        };
        document.addEventListener('visibilitychange', handleVisibility);
        (app as any)._visibilityCleanup = () => {
          document.removeEventListener('visibilitychange', handleVisibility);
        };

      } catch (err: any) {
        console.error('[Live2D] Failed to initialize:', err);
        setError(err.message || 'Unknown error');
      }
    };

    init();

    return () => {
      destroyed = true;
      try {
        if (appRef.current?.stage) {
          appRef.current.stage.filters = null;
        }
        disposeCrtDitherFilter(crtFilterRef.current);
        crtFilterRef.current = null;
        if (appRef.current?._visibilityCleanup) {
          appRef.current._visibilityCleanup();
        }
        appRef.current?.destroy(false, { children: true, texture: true, baseTexture: true });
      } catch (_) {}
      appRef.current = null;
      modelRef.current = null;
    };
  }, [modelUrl]);

  // Handle Dynamic Scaling and Resizing without re-loading
  useEffect(() => {
    const model = modelRef.current;
    if (!model || !loaded || !appRef.current) return;

    try {
      appRef.current.renderer.resize(width, height);
      if (appRef.current.stage) {
        appRef.current.stage.filterArea = appRef.current.screen;
      }
    } catch (_) {}

    const modelW = model.internalModel.originalWidth;
    const modelH = model.internalModel.originalHeight;

    if (faceOnly) {
      const portraitSpan = Math.min(width, height);
      const faceScale = ((portraitSpan * 5.4) / modelH) * externalScale;
      model.scale.set(faceScale);
      model.position.set(width * 0.36 + offsetX, height * 1.42 + offsetY);
    } else {
      const scaleBaseX = (width * 0.95) / modelW;
      const scaleBaseY = (height * 0.95) / modelH;
      const finalScale = Math.min(scaleBaseX, scaleBaseY) * externalScale;
      model.scale.set(finalScale);
      model.position.set(width / 2 + offsetX, height / 2 + offsetY);
    }
  }, [externalScale, loaded, width, height, offsetX, offsetY, faceOnly]);

  // Toggle CRT Dot-Matrix filter dynamically on app.stage with explicit filterArea
  useEffect(() => {
    const app = appRef.current;
    const pixi = pixiRef.current;
    if (!app?.stage || !loaded || !pixi) return;
    app.stage.filterArea = app.screen;
    if (stageAvatar.renderMode === 'crt-dither') {
      const filter = crtFilterRef.current ?? createCrtDitherFilter(pixi, {
        cellSize: stageAvatar.crtCellSize,
        contrast: stageAvatar.crtContrast,
        ditherStrength: stageAvatar.crtDitherMix,
      });
      filter.resolution = app.renderer.resolution;
      crtFilterRef.current = filter;
      app.stage.filters = [filter];
    } else {
      app.stage.filters = null;
    }
  }, [
    loaded,
    stageAvatar.renderMode,
    stageAvatar.crtCellSize,
    stageAvatar.crtContrast,
    stageAvatar.crtDitherMix,
  ]);

  // Map emotions → Vivian's actual .exp3.json filenames
  const EMOTION_MAP: Record<string, string> = {
    happy:       'idle',
    excited:     'idle',
    playful:     'idle',
    shy:         '害羞',
    embarrassed: '害羞',
    sad:         '哭',
    lonely:      '哭',
    angry:       '黑脸',
    frustrated:  '黑脸',
    annoyed:     '白眼',
    sarcastic:   '白眼',
    anxious:     '慌张',
    worried:     '慌张',
    scared:      '慌张',
    surprised:   '慌张',
    calm:        'idle',
    neutral:     'idle',
    affectionate:'idle',
    romantic:    '害羞',
    pout:        'idle',
    tongue:      'idle',
    boba:        'idle',
  };

  // React to thinking state and emotion → swap expressions
  const lastPlayedState = useRef<{ isThinking: boolean; emotion: string }>({ isThinking: false, emotion: '' });

  useEffect(() => {
    if (!modelRef.current) return;
    const model = modelRef.current;

    if (
      lastPlayedState.current.isThinking === !!isThinking &&
      lastPlayedState.current.emotion === emotion
    ) {
      return;
    }

    lastPlayedState.current = { isThinking: !!isThinking, emotion };

    try {
      if (isThinking) {
        requestMotion(model, 'thinking');
      } else {
        const normalizedEmotion = emotion.toLowerCase().replace(/[_-]+/g, ' ');
        const exprName = EMOTION_MAP[normalizedEmotion] || EMOTION_MAP[resolveEmotionProfile(emotion).expression] || 'idle';
        if (exprName === 'idle') {
          requestMotion(model, 'idle');
        } else {
          const preset = exprName === '害羞' ? 'shy' : exprName === '哭' ? 'sad' : exprName === '黑脸' || exprName === '白眼' ? 'pouty' : 'surprised';
          triggerExpression(preset, 0.78, 520);
        }
      }
    } catch (_) {}
  }, [isThinking, emotion, triggerExpression]);

  if (error) {
    return (
      <div
        style={{ width, height }}
        className="flex flex-col items-center justify-center text-center p-4 gap-2"
      >
        <div className="text-xs font-mono uppercase tracking-wider text-red-400">Live2D Error</div>
        <p className="text-[10px] text-red-400 font-mono leading-relaxed break-all">
          {error}
        </p>
      </div>
    );
  }

  const isCrtMode = stageAvatar.renderMode === 'crt-dither';

  return (
    <div
      style={{
        width,
        height,
        background: isCrtMode
          ? faceOnly
            ? 'radial-gradient(circle at 50% 48%, rgba(168, 130, 255, 0.14) 0%, rgba(18, 14, 26, 0) 70%)'
            : 'radial-gradient(circle at center, rgba(168, 130, 255, 0.16) 0%, rgba(13, 10, 20, 0.94) 72%)'
          : 'radial-gradient(circle at center, rgba(184,161,217,0.25) 0%, rgba(26,15,36,0) 70%)',
        ...(faceOnly
          ? {
              WebkitMaskImage:
                'radial-gradient(ellipse 58% 64% at 50% 50%, rgba(0,0,0,1) 42%, rgba(0,0,0,0) 92%)',
              maskImage:
                'radial-gradient(ellipse 58% 64% at 50% 50%, rgba(0,0,0,1) 42%, rgba(0,0,0,0) 92%)',
            }
          : {}),
      }}
      className={`relative flex items-center justify-center overflow-hidden ${interactive ? 'pointer-events-auto cursor-pointer' : 'pointer-events-none'}`}
      role={interactive ? 'button' : undefined}
      tabIndex={interactive ? 0 : undefined}
      aria-label={interactive ? 'Say hello to Aiko' : undefined}
      onClick={interactive ? (ev) => handleAvatarInteract(ev) : undefined}
      onDoubleClick={interactive ? handleAvatarDoubleClick : undefined}
      onMouseEnter={interactive ? handleAvatarHover : undefined}
      onKeyDown={interactive ? (event) => {
        if (event.key === 'Enter' || event.key === ' ') {
          event.preventDefault();
          handleAvatarInteract();
        }
      } : undefined}
    >
      <canvas
        ref={canvasRef}
        className={interactive ? 'pointer-events-auto' : 'pointer-events-none'}
        style={{ width: '100%', height: '100%', opacity: loaded ? 1 : 0, transition: 'opacity 0.5s ease' }}
      />
    </div>
  );
});
Live2DAvatar.displayName = 'Live2DAvatar';
