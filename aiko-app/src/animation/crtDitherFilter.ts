import type * as PixiNS from 'pixi.js';

export type PhosphorPreset = 'auto' | 'katana-cyan' | 'aiko-lavender' | 'amber-crt';
export type PhosphorRgb = readonly [number, number, number];

export const PHOSPHOR_TINTS: Record<
  Exclude<PhosphorPreset, 'auto'> | 'flustered',
  PhosphorRgb
> = {
  'katana-cyan': [0.74, 0.98, 0.94],
  'aiko-lavender': [0.82, 0.68, 1.0],
  'amber-crt': [1.0, 0.78, 0.42],
  flustered: [1.0, 0.45, 0.52],
};

export interface CrtDitherFilterOptions {
  cellSize?: number;
  contrast?: number;
  edgeBoost?: number;
  ditherStrength?: number;
  color?: PhosphorRgb;
}

export interface CrtDitherUniforms {
  uCellSize: number;
  uContrast: number;
  uEdgeBoost: number;
  uAmplitude: number;
  uTime: number;
  uColor: Float32Array;
  uDitherStrength: number;
}

export type CrtDitherFilter = PixiNS.Filter & {
  uniforms: CrtDitherUniforms;
};

const FRAGMENT_SHADER = `
precision mediump float;

varying vec2 vTextureCoord;

uniform sampler2D uSampler;
uniform vec4 inputSize;
uniform vec4 inputClamp;

uniform float uCellSize;
uniform float uContrast;
uniform float uEdgeBoost;
uniform float uAmplitude;
uniform float uTime;
uniform vec3 uColor;
uniform float uDitherStrength;

float sampleLum(vec2 uv) {
  vec4 c = texture2D(uSampler, clamp(uv, inputClamp.xy, inputClamp.zw));
  return dot(c.rgb, vec3(0.299, 0.587, 0.114)) * c.a;
}

// Branchless 4x4 ordered Bayer matrix in [0.0, 0.9375] (GLSL ES 1.00 safe).
float bayer4x4(vec2 cellIdx) {
  float fx = mod(floor(cellIdx.x), 4.0);
  float fy = mod(floor(cellIdx.y), 4.0);
  float x1 = floor(fx * 0.5);
  float x0 = mod(fx, 2.0);
  float y1 = floor(fy * 0.5);
  float y0 = mod(fy, 2.0);
  float b0 = 2.0 * abs(x0 - y0) + y0;
  float b1 = 2.0 * abs(x1 - y1) + y1;
  return (4.0 * b0 + b1) / 16.0;
}

void main(void) {
  float cellSize = max(2.0, uCellSize);
  vec2 px = vTextureCoord * inputSize.xy;
  vec2 cellIdx = floor(px / cellSize);
  vec2 cellCenter = (cellIdx + 0.5) * cellSize;
  vec2 cellUv = clamp(cellCenter * inputSize.zw, inputClamp.xy, inputClamp.zw);

  vec4 tex = texture2D(uSampler, cellUv);
  if (tex.a < 0.01) {
    gl_FragColor = vec4(0.0);
    return;
  }

  float lumCenter = dot(tex.rgb, vec3(0.299, 0.587, 0.114)) * tex.a;

  // Neighborhood contour gradient so Vivian's lashes, brows, eyes & mouth read sharply
  vec2 tapStep = vec2(cellSize * 0.85) * inputSize.zw;
  float lumL = sampleLum(cellUv - vec2(tapStep.x, 0.0));
  float lumR = sampleLum(cellUv + vec2(tapStep.x, 0.0));
  float lumU = sampleLum(cellUv - vec2(0.0, tapStep.y));
  float lumD = sampleLum(cellUv + vec2(0.0, tapStep.y));
  float edge = length(vec2(lumR - lumL, lumD - lumU));

  // Preserve subtle dark silhouettes (skirt/stockings/umbrella) while lifting highlights & lines
  float baseTone = mix(0.10, 1.0, lumCenter) * tex.a;
  float rawLum = baseTone + edge * uEdgeBoost;
  float shaped = pow(clamp(rawLum * uContrast, 0.0, 1.0), 0.88);

  // Blend continuous halftone dots with 4x4 ordered Bayer dithering
  float threshold = bayer4x4(cellIdx);
  float ditherStep = smoothstep(threshold - 0.14, threshold + 0.14, shaped);
  float cellWeight = mix(shaped, mix(shaped, ditherStep, 0.72), clamp(uDitherStrength, 0.0, 1.0));

  vec2 local = (px - cellCenter) / (cellSize * 0.5);
  float d = length(local);

  float radius = clamp(cellWeight * (0.92 + uAmplitude * 0.22), 0.0, 1.06);
  float dotMask = (1.0 - smoothstep(radius - 0.20, radius + 0.07, d)) * step(0.03, cellWeight);

  // CRT phosphor halo, horizontal scanlines, and subtle refresh flicker
  float halo = exp(-d * d * 2.15) * shaped * (0.28 + uAmplitude * 0.50);
  float scan = 0.88 + 0.12 * sin(px.y * 2.3 + uTime * 2.8);
  float flicker = 0.975 + 0.025 * sin(uTime * 17.5);

  float beam = (dotMask * (0.76 + 0.62 * shaped) + halo) * scan * flicker;
  vec3 color = uColor * beam;
  float alpha = clamp((dotMask + halo * 0.62) * smoothstep(0.03, 0.20, tex.a), 0.0, 1.0);

  gl_FragColor = vec4(color * alpha, alpha);
}
`;

export function resolveMoodPhosphorTint(params: {
  preset: PhosphorPreset;
  isThinking: boolean;
  isStreaming: boolean;
  emotion: string;
  chemicals?: { dopamine?: number; cortisol?: number; adrenaline?: number; oxytocin?: number };
}): PhosphorRgb {
  if (params.preset !== 'auto') {
    return PHOSPHOR_TINTS[params.preset];
  }
  if (params.isThinking || params.isStreaming) {
    return PHOSPHOR_TINTS['amber-crt'];
  }
  const mood = (params.emotion || 'neutral').toLowerCase();
  const cortisol = params.chemicals?.cortisol ?? 0.2;
  const dopamine = params.chemicals?.dopamine ?? 0.5;
  const oxytocin = params.chemicals?.oxytocin ?? 0.3;

  if (
    cortisol > 0.58 ||
    /\b(angry|anger|frustrat|annoy|anxious|worried|scared|sad|embarrass|panic)\b/.test(mood)
  ) {
    return PHOSPHOR_TINTS.flustered;
  }
  if (
    dopamine > 0.72 ||
    oxytocin > 0.65 ||
    /\b(happy|joy|excited|affection|playful|flirt|shy|grateful|romantic)\b/.test(mood)
  ) {
    return PHOSPHOR_TINTS['aiko-lavender'];
  }
  return PHOSPHOR_TINTS['katana-cyan'];
}

export function createCrtDitherFilter(
  pixi: typeof PixiNS,
  options: CrtDitherFilterOptions = {},
): CrtDitherFilter {
  const initialColor = options.color ?? PHOSPHOR_TINTS['katana-cyan'];
  const cellSize = options.cellSize ?? 4.5;
  const filter = new pixi.Filter(undefined, FRAGMENT_SHADER, {
    uCellSize: cellSize,
    uContrast: options.contrast ?? 1.45,
    uEdgeBoost: options.edgeBoost ?? 0.65,
    uAmplitude: 0.0,
    uTime: 0.0,
    uColor: new Float32Array([initialColor[0], initialColor[1], initialColor[2]]),
    uDitherStrength: options.ditherStrength ?? 0.7,
  }) as CrtDitherFilter;
  filter.padding = Math.ceil(cellSize) + 2;
  return filter;
}

export function disposeCrtDitherFilter(filter: CrtDitherFilter | null | undefined): void {
  if (!filter) return;
  try {
    filter.destroy();
  } catch {
    /* WebGL context may already be lost during unmount */
  }
}
