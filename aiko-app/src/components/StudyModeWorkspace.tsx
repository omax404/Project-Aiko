import React, { useState, useEffect, useRef } from 'react';
import { motion } from 'framer-motion';
import {
  GraduationCap,
  RotateCcw,
  Play,
  Pause,
  Upload,
  MessageSquareText,
  FileText,
  Send,
  Compass
} from 'lucide-react';
import katex from 'katex';
import { useNeuralStore, resolveHubUrl, getAuthHeaders } from '../store/useNeuralStore';
import { Live2DAvatar } from './Live2DAvatar';

export type PersonaStyle = 'sage' | 'lavender' | 'rose';
type SurfacePreset = 'paraboloid' | 'saddle' | 'wave' | 'cone';

const STUDY_PLOT_TAG_REGEX = /<study_plot\b[^>]*\bpreset=["'](paraboloid|saddle|wave|cone)["'][^>]*\/?>/gi;

interface LessonBeat {
  id: number;
  beatTitle: string;
  latexFormula: string;
  latexNote?: string;
  showPlane: boolean;
  highlightPoint: boolean;
  dialogue: {
    sage: string;
    lavender: string;
    rose: string;
  };
}

const SAMPLE_LESSON_BEATS: LessonBeat[] = [
  {
    id: 0,
    beatTitle: 'Surface Geometry',
    latexFormula: 'f(x, y) = \\tfrac{1}{2}(x^2 + y^2)',
    latexNote: 'The 3D paraboloid bowl opening upward',
    showPlane: false,
    highlightPoint: false,
    dialogue: {
      sage: "Here's our smooth bowl, f(x, y) = ½(x² + y²), sweetheart. Take a look at how it curves up from the bottom.",
      lavender: "Starting with the bowl surface: f(x, y) = ½(x² + y²). Notice the upward parabolic curvature in every direction.",
      rose: "Look at this cute bowl! f(x, y) = ½(x² + y²). Think of it like a little ramen bowl waiting for us~"
    }
  },
  {
    id: 1,
    beatTitle: 'Point of Tangency & Slopes',
    latexFormula: 'f_x = x = 1, \\quad f_y = y = 1 \\quad \\text{at } P(1, 1, 1)',
    latexNote: 'Directional rates of change along the x and y axes',
    showPlane: false,
    highlightPoint: true,
    dialogue: {
      sage: "At point P(1, 1, 1), the bowl's slope is 1 in x and 1 in y. We found our exact target point, love.",
      lavender: "Partial derivatives: fx = 1, fy = 1 at point P. That gives us the exact instantaneous tilt in both principal directions.",
      rose: "Found point P yet, honey? fx is 1 and fy is 1! See? Partial derivatives aren't scary at all when we look right at them."
    }
  },
  {
    id: 2,
    beatTitle: 'The Tangent Plane Equation',
    latexFormula: 'z = 1 + (x - 1) + (y - 1)',
    latexNote: 'Linear plane equation tangent to the bowl at point P',
    showPlane: true,
    highlightPoint: true,
    dialogue: {
      sage: "Look at P, sweetheart. The tangent plane touches the bowl there and nowhere else. It balances with total precision.",
      lavender: "Assembling the tangent plane: z = 1 + (x - 1) + (y - 1). It matches the surface value and both directional slopes.",
      rose: "Tada! The tangent plane touches our bowl right at P and nowhere else! Perfectly resting like a book on a pillow~"
    }
  },
  {
    id: 3,
    beatTitle: 'Local Linear Approximation',
    latexFormula: 'f(x, y) \\approx z(x, y) \\quad \\text{near } P(1, 1, 1)',
    latexNote: 'Near point P, the curved surface and the flat plane are nearly identical',
    showPlane: true,
    highlightPoint: true,
    dialogue: {
      sage: "Close to P, the curved bowl and the flat plane are almost the same thing. That is the magic of linear approximation, sweetheart.",
      lavender: "Key takeaway: when you zoom into P, curvature vanishes into flatness. That's why tangent planes simplify complex math.",
      rose: "And look! If you zoom super close to P, the curve looks totally flat. You mastered tangent planes today, sweetie!"
    }
  }
];

export const StudyModeWorkspace: React.FC = () => {
  const {
    sendMessage,
    messages,
    streamingContent,
    isThinking,
    isTalking,
    currentEmotion,
    avatarScale,
    setLayoutMode,
    uploadFile
  } = useNeuralStore();

  const [showLiveReply, setShowLiveReply] = useState<boolean>(false);
  const [surfacePreset, setSurfacePreset] = useState<SurfacePreset>('paraboloid');

  const [persona, setPersona] = useState<PersonaStyle>('sage');
  const [currentBeatIndex, setCurrentBeatIndex] = useState<number>(2);
  const [isPaused, setIsPaused] = useState<boolean>(false);
  const [showPlane, setShowPlane] = useState<boolean>(true);
  const [autoRotate, setAutoRotate] = useState<boolean>(true);
  const [activeTab, setActiveTab] = useState<'3d' | 'slides' | 'feynman'>('3d');
  const [uploadedSlides, setUploadedSlides] = useState<Array<{ name: string; pageCount: number }>>([
    { name: 'Lecture_04_Multivariable_Calculus.pdf', pageCount: 24 }
  ]);
  const [feynmanAnswer, setFeynmanAnswer] = useState<string>('');
  const [feynmanFeedback, setFeynmanFeedback] = useState<string | null>(null);
  const [studyQuestion, setStudyQuestion] = useState<string>('');
  const [slideUrl, setSlideUrl] = useState<string>('');
  const [urlImportLoading, setUrlImportLoading] = useState<boolean>(false);
  const [urlImportError, setUrlImportError] = useState<string | null>(null);

  // 3D Canvas Projection Angles
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const [rotX, setRotX] = useState<number>(0.65);
  const [rotZ, setRotZ] = useState<number>(0.85);
  const [zoom, setZoom] = useState<number>(75);
  const isDraggingRef = useRef<boolean>(false);
  const lastMousePos = useRef<{ x: number; y: number }>({ x: 0, y: 0 });

  const activeBeat: LessonBeat = SAMPLE_LESSON_BEATS[currentBeatIndex] ?? (SAMPLE_LESSON_BEATS[0] as LessonBeat);

  // Auto-rotation effect
  useEffect(() => {
    if (!autoRotate) return;
    const interval = setInterval(() => {
      setRotZ((prev) => prev + 0.005);
    }, 30);
    return () => clearInterval(interval);
  }, [autoRotate]);

  // Render 3D Math Surface on Canvas
  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;

    const width = canvas.width;
    const height = canvas.height;
    const cx = width / 2;
    const cy = height / 2 + 15;

    // 3D Point Projection to 2D Screen
    const project = (x: number, y: number, z: number) => {
      // Rotate around Z axis (azimuth)
      const cosZ = Math.cos(rotZ);
      const sinZ = Math.sin(rotZ);
      const x1 = x * cosZ - y * sinZ;
      const y1 = x * sinZ + y * cosZ;
      const z1 = z;

      // Rotate around X axis (elevation)
      const cosX = Math.cos(rotX);
      const sinX = Math.sin(rotX);
      const y2 = y1 * cosX - z1 * sinX;
      const z2 = y1 * sinX + z1 * cosX;

      const scale = zoom;
      return {
        px: cx + x1 * scale,
        py: cy - z2 * scale,
        depth: y2
      };
    };

    const render = () => {
      ctx.clearRect(0, 0, width, height);

      // Background Grid / Platform
      ctx.strokeStyle = 'rgba(255, 255, 255, 0.05)';
      ctx.lineWidth = 1;
      for (let g = -2; g <= 2; g += 0.5) {
        const p1 = project(g, -2, 0);
        const p2 = project(g, 2, 0);
        ctx.beginPath();
        ctx.moveTo(p1.px, p1.py);
        ctx.lineTo(p2.px, p2.py);
        ctx.stroke();

        const p3 = project(-2, g, 0);
        const p4 = project(2, g, 0);
        ctx.beginPath();
        ctx.moveTo(p3.px, p3.py);
        ctx.lineTo(p4.px, p4.py);
        ctx.stroke();
      }

      // Coordinate Axes
      const origin = project(0, 0, 0);
      const xAxis = project(2.2, 0, 0);
      const yAxis = project(0, 2.2, 0);
      const zAxis = project(0, 0, 2.5);

      // X Axis (Reddish soft)
      ctx.strokeStyle = 'rgba(239, 68, 68, 0.6)';
      ctx.beginPath();
      ctx.moveTo(origin.px, origin.py);
      ctx.lineTo(xAxis.px, xAxis.py);
      ctx.stroke();

      // Y Axis (Greenish soft)
      ctx.strokeStyle = 'rgba(34, 197, 94, 0.6)';
      ctx.beginPath();
      ctx.moveTo(origin.px, origin.py);
      ctx.lineTo(yAxis.px, yAxis.py);
      ctx.stroke();

      // Z Axis (Blueish soft)
      ctx.strokeStyle = 'rgba(59, 130, 246, 0.6)';
      ctx.beginPath();
      ctx.moveTo(origin.px, origin.py);
      ctx.lineTo(zAxis.px, zAxis.py);
      ctx.stroke();

      // Dynamic 3D Surface Evaluator
      const evalSurface = (x: number, y: number): number => {
        switch (surfacePreset) {
          case 'saddle':
            return 0.45 * (x * x - y * y);
          case 'wave':
            return 0.55 * Math.sin(x * 1.4) * Math.cos(y * 1.4);
          case 'cone':
            return 0.85 * Math.sqrt(x * x + y * y);
          case 'paraboloid':
          default:
            return 0.5 * (x * x + y * y);
        }
      };

      const range = 1.8;

      for (let r = 0.3; r <= range; r += 0.3) {
        ctx.beginPath();
        ctx.strokeStyle = 'rgba(192, 132, 252, 0.35)'; // Sakura / Lavender wireframe
        ctx.lineWidth = 1.2;
        let first = true;
        for (let theta = 0; theta <= Math.PI * 2 + 0.1; theta += 0.2) {
          const x = r * Math.cos(theta);
          const y = r * Math.sin(theta);
          const z = evalSurface(x, y);
          const p = project(x, y, z);
          if (first) {
            ctx.moveTo(p.px, p.py);
            first = false;
          } else {
            ctx.lineTo(p.px, p.py);
          }
        }
        ctx.stroke();
      }

      // Longitudinal Ribs
      for (let angle = 0; angle < Math.PI * 2; angle += Math.PI / 4) {
        ctx.beginPath();
        ctx.strokeStyle = 'rgba(192, 132, 252, 0.25)';
        ctx.lineWidth = 1;
        let first = true;
        for (let r = 0; r <= range; r += 0.2) {
          const x = r * Math.cos(angle);
          const y = r * Math.sin(angle);
          const z = evalSurface(x, y);
          const p = project(x, y, z);
          if (first) {
            ctx.moveTo(p.px, p.py);
            first = false;
          } else {
            ctx.lineTo(p.px, p.py);
          }
        }
        ctx.stroke();
      }

      // Draw Tangent Plane if active
      if (showPlane && activeBeat.showPlane) {
        // Plane corners around P(1, 1, 1)
        // z = 1 + (x - 1) + (y - 1) = x + y - 1
        const delta = 1.1;
        const c1 = project(1 - delta, 1 - delta, 1 - delta + 1 - delta - 1);
        const c2 = project(1 + delta, 1 - delta, 1 + delta + 1 - delta - 1);
        const c3 = project(1 + delta, 1 + delta, 1 + delta + 1 + delta - 1);
        const c4 = project(1 - delta, 1 + delta, 1 - delta + 1 + delta - 1);

        // Fill semi-transparent plane
        ctx.fillStyle = 'rgba(45, 212, 191, 0.22)'; // Teal/Glass plane
        ctx.strokeStyle = 'rgba(45, 212, 191, 0.85)';
        ctx.lineWidth = 1.8;
        ctx.beginPath();
        ctx.moveTo(c1.px, c1.py);
        ctx.lineTo(c2.px, c2.py);
        ctx.lineTo(c3.px, c3.py);
        ctx.lineTo(c4.px, c4.py);
        ctx.closePath();
        ctx.fill();
        ctx.stroke();
      }

      // Draw Point of Tangency P(1, 1, 1)
      if (activeBeat.highlightPoint) {
        const pPt = project(1, 1, 1);

        // Outer pulse glow
        ctx.beginPath();
        ctx.arc(pPt.px, pPt.py, 9, 0, Math.PI * 2);
        ctx.fillStyle = 'rgba(244, 63, 94, 0.3)';
        ctx.fill();

        // Inner solid bead
        ctx.beginPath();
        ctx.arc(pPt.px, pPt.py, 4.5, 0, Math.PI * 2);
        ctx.fillStyle = '#f43f5e';
        ctx.fill();
        ctx.strokeStyle = '#ffffff';
        ctx.lineWidth = 1.5;
        ctx.stroke();

        // Label P
        ctx.font = 'bold 12px Inter, sans-serif';
        ctx.fillStyle = '#ffffff';
        ctx.fillText('P (1, 1, 1)', pPt.px + 10, pPt.py - 6);
      }
    };

    render();
  }, [rotX, rotZ, zoom, showPlane, activeBeat, surfacePreset]);

  // Canvas Mouse Controls (Orbit / Drag)
  const handleMouseDown = (e: React.MouseEvent<HTMLCanvasElement>) => {
    isDraggingRef.current = true;
    setAutoRotate(false);
    lastMousePos.current = { x: e.clientX, y: e.clientY };
  };

  const handleMouseMove = (e: React.MouseEvent<HTMLCanvasElement>) => {
    if (!isDraggingRef.current) return;
    const dx = e.clientX - lastMousePos.current.x;
    const dy = e.clientY - lastMousePos.current.y;
    lastMousePos.current = { x: e.clientX, y: e.clientY };

    setRotZ((prev) => prev + dx * 0.008);
    setRotX((prev) => Math.max(0.1, Math.min(1.5, prev + dy * 0.008)));
  };

  const handleMouseUp = () => {
    isDraggingRef.current = false;
  };

  const handleWheel = (e: React.WheelEvent<HTMLCanvasElement>) => {
    e.preventDefault();
    setZoom((prev) => Math.max(40, Math.min(130, prev - e.deltaY * 0.05)));
  };

  // Render KaTeX Helper
  const renderLatex = (tex: string, displayMode: boolean = false) => {
    try {
      return {
        __html: katex.renderToString(tex, {
          displayMode,
          throwOnError: false
        })
      };
    } catch {
      return { __html: tex };
    }
  };

  const handleFeynmanSubmit = () => {
    if (!feynmanAnswer.trim()) return;
    if (
      feynmanAnswer.toLowerCase().includes('slope') ||
      feynmanAnswer.toLowerCase().includes('derivative') ||
      feynmanAnswer.toLowerCase().includes('touch')
    ) {
      setFeynmanFeedback(
        persona === 'sage'
          ? "Spot on, sweetheart! You explained it beautifully: because both slopes match, the plane touches only at P without cutting through. I'm so proud of you~"
          : persona === 'lavender'
          ? "Excellent insight. Point P matches both derivatives, making the linear approximation exact at that point. Direct and correct."
          : "Yay, honey! You nailed it! Look at you mastering 3D tangent planes like a pro~"
      );
    } else {
      setFeynmanFeedback(
        "You're very close, love! Remember that the bowl curves away in every direction, so the flat plane touches only at that one tangent point P before peeling away."
      );
    }
  };

  const handleAskQuestion = () => {
    if (!studyQuestion.trim()) return;
    setShowLiveReply(true);
    sendMessage(`[Study Room - ${persona.toUpperCase()} Mode | Beat: ${activeBeat.beatTitle}] ${studyQuestion}`);
    setStudyQuestion('');
  };

  const latestAssistantMsg = [...messages].reverse().find((m) => m.role === 'assistant');
  const rawLiveReply = streamingContent || latestAssistantMsg?.content || '';

  useEffect(() => {
    if (!rawLiveReply) return;
    const matches = Array.from(rawLiveReply.matchAll(STUDY_PLOT_TAG_REGEX));
    const lastMatch = matches[matches.length - 1];
    const matchedPreset = lastMatch?.[1]?.toLowerCase();
    if (
      matchedPreset === 'paraboloid' ||
      matchedPreset === 'saddle' ||
      matchedPreset === 'wave' ||
      matchedPreset === 'cone'
    ) {
      setSurfacePreset(matchedPreset);
    }
  }, [rawLiveReply]);

  const liveCaptionText =
    showLiveReply && rawLiveReply
      ? rawLiveReply
          .replace(/<emotion>.*?<\/emotion>/gi, '')
          .replace(/<study_plot\b[^>]*\/?>/gi, '')
          .trim()
      : activeBeat.dialogue[persona];

  const handleSlideUpload = async (file: File) => {
    setUploadedSlides((prev) => [...prev, { name: file.name, pageCount: 12 }]);

    const lowerName = file.name.toLowerCase();
    const isTextSlide = lowerName.endsWith('.txt') || lowerName.endsWith('.md');
    let extractedText = '';
    if (isTextSlide) {
      try {
        const rawText = await file.text();
        extractedText = rawText.slice(0, 4000).trim();
      } catch {
        extractedText = '';
      }
    }

    try {
      await uploadFile(file);
      const slideNotice = extractedText
        ? `[Study Room Slide Attached: ${file.name}]\n\n${extractedText}\n\nPlease teach me directly from this material.`
        : `[Study Room Slide Attached: ${file.name}] I uploaded this study file. Please teach me directly from this material.`;
      setShowLiveReply(true);
      sendMessage(slideNotice);
    } catch (err) {
      console.error('Failed to upload slide:', err);
    }
  };

  const handleImportSlideUrl = async () => {
    const target = slideUrl.trim();
    if (!target || urlImportLoading) return;
    setUrlImportLoading(true);
    setUrlImportError(null);
    try {
      const hubUrl = await resolveHubUrl();
      const headers = await getAuthHeaders({ 'Content-Type': 'application/json' });
      const res = await fetch(`${hubUrl}/api/web/read`, {
        method: 'POST',
        headers,
        body: JSON.stringify({ url: target }),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok || data.status !== 'success') {
        setUrlImportError(data.error || `Failed to read URL (HTTP ${res.status})`);
        return;
      }
      const label = data.title || data.url || target;
      const snippet = String(data.markdown || '').slice(0, 4000).trim();
      setUploadedSlides((prev) => [...prev, { name: label, pageCount: 1 }]);
      setSlideUrl('');
      setShowLiveReply(true);
      sendMessage(
        `[Study Room Web Material via Deepcrawl: ${data.url || target}]\n\n${snippet}\n\nPlease teach me step-by-step from this material.`
      );
    } catch (err: any) {
      setUrlImportError(err?.message || 'Could not reach Hub for Deepcrawl import.');
    } finally {
      setUrlImportLoading(false);
    }
  };

  return (
    <div className="flex-1 flex flex-col w-full h-full bg-[#0d0d12] text-[#e2dfd9] select-none overflow-hidden">
      {/* ── Top Study Header ── */}
      <div className="h-12 border-b border-white/[0.08] px-4 flex items-center justify-between bg-[#13121b]/80 backdrop-blur-md z-10 shrink-0">
        <div className="flex items-center gap-2.5">
          <div className="w-7 h-7 rounded-lg bg-[var(--accent)]/15 border border-[var(--accent)]/30 flex items-center justify-center text-[var(--accent)]">
            <GraduationCap size={16} />
          </div>
          <div>
            <div className="flex items-center gap-2">
              <span className="text-[13px] font-semibold text-white tracking-wide">
                Multivariable Calculus: Tangent Planes
              </span>
              <span className="text-[10px] px-2 py-0.5 rounded-full border border-white/[0.1] bg-white/[0.04] text-[var(--accent)]">
                Slide 7 • Gentle Study Mode
              </span>
            </div>
          </div>
        </div>

        {/* Persona Selector (Sage / Lavender / Rose) */}
        <div className="flex items-center gap-1 bg-black/40 border border-white/[0.08] rounded-xl p-1">
          <button
            onClick={() => setPersona('sage')}
            className={`px-3 py-1 rounded-lg text-[11.5px] font-medium transition-all flex items-center gap-1.5 cursor-pointer ${
              persona === 'sage'
                ? 'bg-emerald-500/20 text-emerald-300 border border-emerald-500/30 font-semibold'
                : 'text-white/60 hover:text-white'
            }`}
          >
            <span>Sage</span>
            <span className="text-[9.5px] opacity-70 hidden md:inline">Soft & Nurturing</span>
          </button>
          <button
            onClick={() => setPersona('lavender')}
            className={`px-3 py-1 rounded-lg text-[11.5px] font-medium transition-all flex items-center gap-1.5 cursor-pointer ${
              persona === 'lavender'
                ? 'bg-indigo-500/20 text-indigo-300 border border-indigo-500/30 font-semibold'
                : 'text-white/60 hover:text-white'
            }`}
          >
            <span>Lavender</span>
            <span className="text-[9.5px] opacity-70 hidden md:inline">Direct & Gentle</span>
          </button>
          <button
            onClick={() => setPersona('rose')}
            className={`px-3 py-1 rounded-lg text-[11.5px] font-medium transition-all flex items-center gap-1.5 cursor-pointer ${
              persona === 'rose'
                ? 'bg-rose-500/20 text-rose-300 border border-rose-500/30 font-semibold'
                : 'text-white/60 hover:text-white'
            }`}
          >
            <span>Rose</span>
            <span className="text-[9.5px] opacity-70 hidden md:inline">Playful</span>
          </button>
        </div>

        {/* Mode Actions */}
        <div className="flex items-center gap-2">
          <button
            onClick={() => setLayoutMode('cinematic')}
            className="text-[11px] px-2.5 py-1 rounded-lg border border-white/[0.08] text-white/60 hover:text-white hover:bg-white/[0.05] transition-all flex items-center gap-1.5 cursor-pointer"
            title="Switch back to cinematic companion stage"
          >
            <span>Exit Study Room</span>
          </button>
        </div>
      </div>

      {/* ── Main Dual Stage: Left Blackboard + Right Aiko Call ── */}
      <div className="flex-1 flex overflow-hidden">
        {/* ── Left Stage: Interactive Study Blackboard (65% width) ── */}
        <div className="flex-[1.8] flex flex-col border-r border-white/[0.08] bg-[#0f0e16] overflow-y-auto custom-scrollbar p-5 relative">
          {/* Blackboard Sub-tabs */}
          <div className="flex items-center justify-between mb-3 shrink-0">
            <div className="flex items-center gap-1 border border-white/[0.08] bg-black/40 rounded-xl p-1">
              <button
                onClick={() => setActiveTab('3d')}
                className={`px-3 py-1 rounded-lg text-[11.5px] font-medium transition-all flex items-center gap-1.5 cursor-pointer ${
                  activeTab === '3d'
                    ? 'bg-[var(--accent)]/20 text-[var(--accent)] border border-[var(--accent)]/30 font-semibold'
                    : 'text-white/60 hover:text-white'
                }`}
              >
                <Compass size={13} />
                <span>3D Visualizer</span>
              </button>
              <button
                onClick={() => setActiveTab('slides')}
                className={`px-3 py-1 rounded-lg text-[11.5px] font-medium transition-all flex items-center gap-1.5 cursor-pointer ${
                  activeTab === 'slides'
                    ? 'bg-[var(--accent)]/20 text-[var(--accent)] border border-[var(--accent)]/30 font-semibold'
                    : 'text-white/60 hover:text-white'
                }`}
              >
                <FileText size={13} />
                <span>My Slides ({uploadedSlides.length})</span>
              </button>
              <button
                onClick={() => setActiveTab('feynman')}
                className={`px-3 py-1 rounded-lg text-[11.5px] font-medium transition-all flex items-center gap-1.5 cursor-pointer ${
                  activeTab === 'feynman'
                    ? 'bg-[var(--accent)]/20 text-[var(--accent)] border border-[var(--accent)]/30 font-semibold'
                    : 'text-white/60 hover:text-white'
                }`}
              >
                <MessageSquareText size={13} />
                <span>Tell It to Aiko</span>
              </button>
            </div>

            {/* Quick 3D Controls */}
            {activeTab === '3d' && (
              <div className="flex items-center gap-1.5 text-[11px] text-white/50">
                <select
                  value={surfacePreset}
                  onChange={(e) => setSurfacePreset(e.target.value as SurfacePreset)}
                  className="px-2 py-0.5 rounded border border-white/[0.1] bg-[#141320] text-white/80 text-[11px] focus:outline-none cursor-pointer"
                  aria-label="3D Surface Preset"
                >
                  <option value="paraboloid">Paraboloid</option>
                  <option value="saddle">Saddle</option>
                  <option value="wave">Wave</option>
                  <option value="cone">Cone</option>
                </select>
                <button
                  onClick={() => setShowPlane(!showPlane)}
                  className={`px-2 py-0.5 rounded border transition-all cursor-pointer ${
                    showPlane ? 'border-teal-500/40 bg-teal-500/10 text-teal-300' : 'border-white/[0.08] text-white/40'
                  }`}
                >
                  Plane: {showPlane ? 'ON' : 'OFF'}
                </button>
                <button
                  onClick={() => setAutoRotate(!autoRotate)}
                  className={`px-2 py-0.5 rounded border transition-all cursor-pointer ${
                    autoRotate ? 'border-[var(--accent)]/40 bg-[var(--accent)]/10 text-[var(--accent)]' : 'border-white/[0.08] text-white/40'
                  }`}
                >
                  Spin: {autoRotate ? 'ON' : 'OFF'}
                </button>
                <button
                  onClick={() => {
                    setRotX(0.65);
                    setRotZ(0.85);
                    setZoom(75);
                  }}
                  className="px-2 py-0.5 rounded border border-white/[0.08] text-white/60 hover:text-white hover:bg-white/[0.05] transition-all cursor-pointer flex items-center gap-1"
                >
                  <RotateCcw size={11} />
                  <span>Reset (Home)</span>
                </button>
              </div>
            )}
          </div>

          {/* TAB 1: 3D Blackboard Canvas */}
          {activeTab === '3d' && (
            <div className="flex-1 flex flex-col gap-4">
              {/* Canvas viewport container */}
              <div className="relative w-full h-[320px] rounded-2xl border border-white/[0.08] bg-[#08070d] overflow-hidden shadow-inner flex items-center justify-center">
                <canvas
                  ref={canvasRef}
                  width={560}
                  height={320}
                  onMouseDown={handleMouseDown}
                  onMouseMove={handleMouseMove}
                  onMouseUp={handleMouseUp}
                  onMouseLeave={handleMouseUp}
                  onWheel={handleWheel}
                  className="w-full h-full cursor-grab active:cursor-grabbing"
                />

                {/* Canvas Floating Overlay Legend */}
                <div className="absolute top-3 left-3 px-3 py-1.5 rounded-xl bg-black/60 border border-white/[0.08] backdrop-blur-md pointer-events-none text-[11px] space-y-0.5">
                  <div className="text-white/80 font-medium flex items-center gap-1.5">
                    <span className="w-2.5 h-2.5 rounded-full bg-purple-400 inline-block" />
                    <span>Bowl: z = ½(x² + y²)</span>
                  </div>
                  <div className="text-teal-300 font-medium flex items-center gap-1.5">
                    <span className="w-2.5 h-2.5 rounded-full bg-teal-400 inline-block" />
                    <span>Tangent Plane: z = x + y − 1</span>
                  </div>
                  <div className="text-rose-400 font-medium flex items-center gap-1.5">
                    <span className="w-2.5 h-2.5 rounded-full bg-rose-500 inline-block" />
                    <span>Point P(1, 1, 1)</span>
                  </div>
                </div>

                <div className="absolute bottom-3 right-3 text-[10px] text-white/40 pointer-events-none">
                  Drag to rotate • Scroll to zoom
                </div>
              </div>

              {/* KaTeX Mathematical Derivation Card */}
              <div className="rounded-2xl border border-white/[0.08] bg-white/[0.02] p-4 flex flex-col gap-2.5">
                <div className="flex items-center justify-between">
                  <span className="text-[12px] font-semibold text-white/80 flex items-center gap-1.5">
                    <MessageSquareText size={13} className="text-[var(--accent)]" />
                    <span>Step-by-Step Whiteboard Proof</span>
                  </span>
                  <span className="text-[11px] text-white/40">
                    Step {currentBeatIndex + 1} of {SAMPLE_LESSON_BEATS.length}: {activeBeat.beatTitle}
                  </span>
                </div>

                {/* Step List */}
                <div className="space-y-2">
                  {SAMPLE_LESSON_BEATS.map((beat, idx) => {
                    const isActive = idx === currentBeatIndex;
                    return (
                      <div
                        key={beat.id}
                        onClick={() => setCurrentBeatIndex(idx)}
                        className={`p-2.5 rounded-xl border transition-all cursor-pointer flex items-center justify-between ${
                          isActive
                            ? 'border-[var(--accent)] bg-[var(--accent)]/10 shadow-sm'
                            : 'border-white/[0.05] bg-white/[0.01] hover:border-white/[0.12] hover:bg-white/[0.03]'
                        }`}
                      >
                        <div className="flex items-center gap-3">
                          <span
                            className={`w-5 h-5 rounded-full flex items-center justify-center text-[10px] font-bold ${
                              isActive ? 'bg-[var(--accent)] text-black' : 'bg-white/10 text-white/60'
                            }`}
                          >
                            {idx + 1}
                          </span>
                          <div
                            className="text-[13px] text-white/90"
                            dangerouslySetInnerHTML={renderLatex(beat.latexFormula)}
                          />
                        </div>
                        <span className="text-[11px] text-white/40 hidden sm:inline">{beat.latexNote}</span>
                      </div>
                    );
                  })}
                </div>
              </div>

              {/* ── The Thread (Lesson Timeline Scrubber) ── */}
              <div className="rounded-2xl border border-white/[0.08] bg-[#14131d] p-3.5 flex flex-col gap-2">
                <div className="flex items-center justify-between text-[11px]">
                  <span className="text-white/60 font-medium">Lesson Progress Scrubber</span>
                  <span className="text-[var(--accent)] font-mono font-semibold">
                    Beat {currentBeatIndex + 1} / {SAMPLE_LESSON_BEATS.length}
                  </span>
                </div>

                {/* Scrubber slider track */}
                <div className="relative flex items-center h-7 px-1">
                  <input
                    type="range"
                    min="0"
                    max={SAMPLE_LESSON_BEATS.length - 1}
                    step="1"
                    value={currentBeatIndex}
                    onChange={(e) => setCurrentBeatIndex(Number(e.target.value))}
                    className="w-full accent-[var(--accent)] cursor-pointer h-1.5 bg-white/10 rounded-lg appearance-none"
                    aria-label="Lesson Progress"
                  />
                </div>

                <div className="flex items-center justify-between text-[10px] text-white/40 px-1">
                  <span>1. Surface</span>
                  <span>2. Slopes at P</span>
                  <span>3. Tangent Plane</span>
                  <span>4. Linear Approx</span>
                </div>
              </div>
            </div>
          )}

          {/* TAB 2: Uploaded Lecture Slides */}
          {activeTab === 'slides' && (
            <div className="flex-1 flex flex-col gap-4">
              <div className="p-6 rounded-2xl border border-dashed border-white/[0.15] bg-white/[0.01] hover:bg-white/[0.03] transition-all flex flex-col items-center justify-center text-center gap-2 cursor-pointer">
                <Upload size={28} className="text-[var(--accent)]" />
                <div className="text-[13px] font-semibold text-white">Bring Me Your Slides</div>
                <p className="text-[11.5px] text-white/50 max-w-[320px]">
                  Drop a lecture PDF, textbook chapter, homework sheet, or photo of your notes. Aiko will turn them into
                  gentle lessons.
                </p>
                <label className="mt-2 px-4 py-1.5 rounded-xl border border-[var(--accent)]/40 bg-[var(--accent)]/15 text-[var(--accent)] text-[12px] font-medium hover:bg-[var(--accent)]/25 cursor-pointer">
                  Browse Files
                  <input
                    type="file"
                    className="hidden"
                    accept=".pdf,.png,.jpg,.jpeg,.txt,.md"
                    onChange={(e) => {
                      const file = e.target.files?.[0];
                      if (file) {
                        void handleSlideUpload(file);
                      }
                      e.target.value = '';
                    }}
                  />
                </label>
              </div>

              {/* Deepcrawl Web URL Import */}
              <div className="p-4 rounded-2xl border border-white/[0.08] bg-white/[0.02] flex flex-col gap-2">
                <div className="text-[12px] font-semibold text-white">Import Lecture or Docs URL (Deepcrawl)</div>
                <div className="flex items-center gap-2">
                  <input
                    type="url"
                    value={slideUrl}
                    onChange={(e) => setSlideUrl(e.target.value)}
                    onKeyDown={(e) => e.key === 'Enter' && void handleImportSlideUrl()}
                    placeholder="https://docs.example.com/calculus-notes"
                    aria-label="Study URL"
                    className="flex-1 px-3 py-1.5 rounded-xl border border-white/[0.08] bg-black/40 text-[12px] text-white placeholder-white/30 focus:border-[var(--accent)]/50 focus:outline-none"
                  />
                  <button
                    type="button"
                    onClick={() => void handleImportSlideUrl()}
                    disabled={urlImportLoading || !slideUrl.trim()}
                    className="px-3.5 py-1.5 rounded-xl border border-[var(--accent)]/40 bg-[var(--accent)]/15 text-[var(--accent)] text-[11.5px] font-medium hover:bg-[var(--accent)]/25 disabled:opacity-40 cursor-pointer"
                  >
                    {urlImportLoading ? 'Reading...' : 'Import URL'}
                  </button>
                </div>
                {urlImportError && (
                  <div className="text-[11px] text-rose-300">{urlImportError}</div>
                )}
              </div>

              {/* Uploaded Files List */}
              <div className="space-y-2">
                <span className="text-[12px] font-semibold text-white/70">Attached Course Documents</span>
                {uploadedSlides.map((slide, idx) => (
                  <div
                    key={idx}
                    className="p-3 rounded-xl border border-white/[0.08] bg-white/[0.02] flex items-center justify-between"
                  >
                    <div className="flex items-center gap-2.5">
                      <FileText size={16} className="text-[var(--accent)]" />
                      <div>
                        <div className="text-[12.5px] font-medium text-white">{slide.name}</div>
                        <div className="text-[10.5px] text-white/40">{slide.pageCount} pages • Indexed in Memory</div>
                      </div>
                    </div>
                    <button
                      onClick={() => sendMessage(`Aiko, please tutor me on slide 7 of ${slide.name} step by step.`)}
                      className="px-3 py-1 rounded-lg border border-white/[0.1] bg-white/[0.05] hover:bg-white/[0.1] text-[11px] text-white transition-all cursor-pointer"
                    >
                      Tutor This Slide
                    </button>
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* TAB 3: Active Recall / Feynman Check */}
          {activeTab === 'feynman' && (
            <div className="flex-1 flex flex-col gap-4">
              <div className="p-4 rounded-2xl border border-[var(--accent)]/30 bg-[var(--accent)]/5 flex flex-col gap-2">
                <div className="flex items-center gap-2 text-[var(--accent)] text-[13px] font-semibold">
                  <MessageSquareText size={16} />
                  <span>Explain It Back to Aiko (Active Recall)</span>
                </div>
                <p className="text-[12px] text-white/70 leading-relaxed">
                  "Sweetheart, in your own words: why does the tangent plane touch the bowl at P(1, 1, 1) and nowhere else?"
                </p>
              </div>

              <div className="flex flex-col gap-2">
                <textarea
                  value={feynmanAnswer}
                  onChange={(e) => setFeynmanAnswer(e.target.value)}
                  placeholder="Explain why the plane only touches at P (e.g. because the slopes in x and y match the bowl's instantaneous derivatives)..."
                  rows={4}
                  className="w-full p-3 rounded-xl border border-white/[0.1] bg-black/40 text-[12.5px] text-white placeholder-white/30 focus:border-[var(--accent)]/50 focus:outline-none custom-scrollbar"
                />
                <button
                  onClick={handleFeynmanSubmit}
                  className="self-end px-4 py-2 rounded-xl bg-[var(--accent)] text-black font-semibold text-[12px] hover:opacity-90 transition-all cursor-pointer"
                >
                  Submit Explanation
                </button>
              </div>

              {feynmanFeedback && (
                <div className="p-3.5 rounded-xl border border-emerald-500/30 bg-emerald-500/10 text-emerald-200 text-[12px] leading-relaxed">
                  {feynmanFeedback}
                </div>
              )}
            </div>
          )}
        </div>

        {/* ── Right Stage: Aiko Live Study Call (35% width) ── */}
        <div className="flex-1 flex flex-col bg-[#0b0a11] overflow-hidden relative">
          {/* Live Call Header Bar */}
          <div className="h-10 border-b border-white/[0.08] px-4 flex items-center justify-between bg-black/30">
            <div className="flex items-center gap-2 text-[11px] font-medium text-emerald-400">
              <span className="w-2 h-2 rounded-full bg-emerald-400 animate-pulse" />
              <span>Live Study Call Connected</span>
            </div>
            <button
              onClick={() => setIsPaused(!isPaused)}
              className="px-2 py-0.5 rounded border border-white/[0.08] text-[10.5px] text-white/60 hover:text-white flex items-center gap-1 cursor-pointer"
            >
              {isPaused ? <Play size={10} /> : <Pause size={10} />}
              <span>{isPaused ? 'Resume' : 'Stop Aiko'}</span>
            </button>
          </div>

          {/* Live2D Avatar Frame */}
          <div className="flex-1 relative overflow-hidden flex flex-col items-center justify-center p-4">
            {/* Stage Backdrop Effect */}
            <div
              className="absolute inset-0 pointer-events-none opacity-40"
              style={{
                backgroundImage: 'radial-gradient(circle at 50% 50%, rgba(192, 132, 252, 0.25) 0%, transparent 70%)'
              }}
            />

            {/* Live2D Interactive Avatar Canvas */}
            <div className="w-full h-full relative z-10 flex items-center justify-center pointer-events-none">
              <Live2DAvatar
                modelUrl="/live2d/vivian/vivian.model3.json"
                isThinking={isThinking}
                isTalking={isTalking}
                emotion={currentEmotion}
                width={380}
                height={480}
                scale={avatarScale}
              />
            </div>

            {/* Aiko Live Speech Bubble (Caption Sync) */}
            <div className="absolute bottom-4 left-4 right-4 z-20">
              <motion.div
                key={`${currentBeatIndex}-${persona}`}
                initial={{ opacity: 0, y: 6 }}
                animate={{ opacity: 1, y: 0 }}
                className="p-3.5 rounded-2xl border border-[var(--accent)]/30 bg-[#161522]/95 backdrop-blur-md shadow-xl text-left"
              >
                <div className="flex items-center justify-between text-[10px] text-[var(--accent)] font-semibold mb-1">
                  <span>Aiko ({persona === 'sage' ? 'Sage' : persona === 'lavender' ? 'Lavender' : 'Rose'})</span>
                  <div className="flex items-center gap-2">
                    {showLiveReply && (
                      <button
                        type="button"
                        onClick={() => setShowLiveReply(false)}
                        className="text-[9.5px] text-white/50 hover:text-white underline cursor-pointer"
                      >
                        Back to Lesson
                      </button>
                    )}
                    <span>{isThinking ? 'Thinking...' : isPaused ? 'Paused' : 'Narrating'}</span>
                  </div>
                </div>
                <p className="text-[12px] text-white/90 leading-relaxed font-sans max-h-28 overflow-y-auto">
                  {liveCaptionText}
                </p>
              </motion.div>
            </div>
          </div>

          {/* Bottom Call Action / Chat Dock */}
          <div className="p-3 border-t border-white/[0.08] bg-[#111019] flex flex-col gap-2">
            <div className="flex items-center gap-2">
              <input
                type="text"
                value={studyQuestion}
                onChange={(e) => setStudyQuestion(e.target.value)}
                onKeyDown={(e) => e.key === 'Enter' && handleAskQuestion()}
                placeholder="Ask Aiko about this step..."
                className="flex-1 px-3 py-1.5 rounded-xl border border-white/[0.08] bg-black/40 text-[12px] text-white placeholder-white/30 focus:border-[var(--accent)]/50 focus:outline-none"
              />
              <button
                onClick={handleAskQuestion}
                className="w-8 h-8 rounded-xl bg-[var(--accent)] text-black flex items-center justify-center hover:opacity-90 transition-all cursor-pointer"
                title="Send to Aiko"
              >
                <Send size={13} />
              </button>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};
