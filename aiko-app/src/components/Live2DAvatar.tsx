import React, { useEffect, useRef, useState } from 'react';
import { useNeuralStore } from '../store/useNeuralStore';
import { useShallow } from 'zustand/react/shallow';
import { useLive2DExpression } from '../animation/useLive2DExpression';
import { resolveEmotionProfile } from '../animation/emotionProfile';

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
}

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
  interactive = false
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

  // Smooth global cursor gaze tracking (zero React re-renders; updates spring target ref directly)
  useEffect(() => {
    if (!loaded) return;
    const handlePointerMove = (ev: PointerEvent) => {
      const canvas = canvasRef.current;
      if (!canvas) return;
      const rect = canvas.getBoundingClientRect();
      if (rect.width <= 0 || rect.height <= 0) return;
      const faceCenterX = rect.left + rect.width * 0.5;
      const faceCenterY = rect.top + rect.height * 0.34;
      const nx = (ev.clientX - faceCenterX) / Math.max(rect.width * 0.65, 220);
      const ny = -(ev.clientY - faceCenterY) / Math.max(rect.height * 0.65, 220);
      setGaze(nx, ny);
    };
    window.addEventListener('pointermove', handlePointerMove, { passive: true });
    return () => window.removeEventListener('pointermove', handlePointerMove);
  }, [loaded, setGaze]);

  const handleAvatarInteract = (ev?: React.MouseEvent<HTMLDivElement>) => {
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
    triggerExpression('flirty', 0.9, 360);
    playGesture('wink', { force: true });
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

        const calculateScale = () => {
          const modelW = model.internalModel.originalWidth;
          const modelH = model.internalModel.originalHeight;
          const scaleX = (width * 0.95) / modelW;
          const scaleY = (height * 0.95) / modelH;
          return Math.min(scaleX, scaleY) * externalScale;
        };

        const scale = calculateScale();
        model.scale.set(scale);
        model.anchor.set(0.5, 0.5);
        model.position.set(width / 2 + offsetX, height / 2 + offsetY);

        app.stage.addChild(model);
        app.renderer.render(app.stage);

        requestMotion(model, 'idle');

        setLoaded(true);
        console.log('[Live2D] ✅ Model loaded successfully:', modelUrl);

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
        console.error('[Live2D] ❌ Failed to initialize:', err);
        setError(err.message || 'Unknown error');
      }
    };

    init();

    return () => {
      destroyed = true;
      try {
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
    } catch (_) {}

    const modelW = model.internalModel.originalWidth;
    const modelH = model.internalModel.originalHeight;

    const scaleBaseX = (width * 0.95) / modelW;
    const scaleBaseY = (height * 0.95) / modelH;
    const finalScale = Math.min(scaleBaseX, scaleBaseY) * externalScale;

    model.scale.set(finalScale);
    model.position.set(width / 2 + offsetX, height / 2 + offsetY);
  }, [externalScale, loaded, width, height, offsetX, offsetY]);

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
        <div className="text-2xl">⚠️</div>
        <p className="text-[10px] text-red-400 font-mono leading-relaxed break-all">
          {error}
        </p>
      </div>
    );
  }

  return (
    <div
      style={{
        width,
        height,
        background: 'radial-gradient(circle at center, rgba(184,161,217,0.25) 0%, rgba(26,15,36,0) 70%)'
      }}
      className={`relative flex items-center justify-center overflow-hidden ${interactive ? 'pointer-events-auto cursor-pointer' : 'pointer-events-none'}`}
      role={interactive ? 'button' : undefined}
      tabIndex={interactive ? 0 : undefined}
      aria-label={interactive ? 'Say hello to Aiko' : undefined}
      onClick={interactive ? (ev) => handleAvatarInteract(ev) : undefined}
      onDoubleClick={interactive ? handleAvatarDoubleClick : undefined}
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
