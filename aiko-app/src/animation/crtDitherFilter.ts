import type * as PixiNS from 'pixi.js';

export type PhosphorPreset = 'auto' | 'katana-cyan' | 'aiko-lavender' | 'amber-crt';
export type PhosphorRgb = readonly [number, number, number];

export const PHOSPHOR_TINTS: Record<
  Exclude<PhosphorPreset, 'auto'> | 'flustered' | 'affectionate',
  PhosphorRgb
> = {
  'aiko-lavender': [0.88, 0.78, 1.0],
  affectionate: [0.98, 0.74, 0.96],
  'amber-crt': [1.0, 0.82, 0.56],
  flustered: [1.0, 0.48, 0.62],
  'katana-cyan': [0.78, 1.0, 0.94],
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
precision highp float;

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
  if (c.a < 0.01) return 0.0;
  vec3 rgb = c.rgb / max(c.a, 0.001);
  return dot(rgb, vec3(0.299, 0.587, 0.114)) * c.a;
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
  if (tex.a < 0.02) {
    gl_FragColor = vec4(0.0);
    return;
  }

  // Un-premultiply PixiJS v6 framebuffer RGB before luminance extraction
  vec3 unpremul = tex.rgb / max(tex.a, 0.001);
  float lumCenter = dot(unpremul, vec3(0.299, 0.587, 0.114));

  // Signed unsharp-mask detail boost: darkens eyes, lashes, brows & mouth while brightening highlights
  vec2 tapStep = vec2(cellSize * 0.75) * inputSize.zw;
  float lumL = sampleLum(cellUv - vec2(tapStep.x, 0.0));
  float lumR = sampleLum(cellUv + vec2(tapStep.x, 0.0));
  float lumU = sampleLum(cellUv - vec2(0.0, tapStep.y));
  float lumD = sampleLum(cellUv + vec2(0.0, tapStep.y));
  float lumAvg = 0.25 * (lumL + lumR + lumU + lumD);
  float detail = lumCenter - lumAvg;

  // S-curve tone shaping for Katana-style luminous whites & crisp dark facial contours
  float rawLum = clamp(lumCenter * uContrast + detail * (uEdgeBoost * 1.65) - 0.12, 0.0, 1.0);
  float shaped = pow(max(rawLum, 0.0001), 0.96) * step(0.001, rawLum);

  // Blend circular halftone dot size with 4x4 ordered Bayer dithering
  float threshold = bayer4x4(cellIdx);
  float ditherStep = smoothstep(threshold - 0.12, threshold + 0.12, shaped);
  float cellWeight = mix(shaped, mix(shaped, ditherStep, 0.68), clamp(uDitherStrength, 0.0, 1.0));

  vec2 local = (px - cellCenter) / (cellSize * 0.5);
  float d = length(local);

  // Crisp bright dot per cell, scaled by luminance + voice amplitude
  float radius = clamp(cellWeight * (0.94 + uAmplitude * 0.20), 0.0, 1.08);
  float dotMask = (1.0 - smoothstep(radius - 0.22, radius + 0.08, d)) * step(0.04, cellWeight);

  // Phosphor bloom halo + subtle CRT scanlines & breathing flicker
  float halo = exp(-d * d * 2.0) * shaped * (0.34 + uAmplitude * 0.45);
  float scan = 0.90 + 0.10 * sin(px.y * 2.2 + uTime * 2.6);
  float flicker = 0.98 + 0.02 * sin(uTime * 17.5);

  // White-hot phosphor core on highest luminance cells, tinted halo around it
  vec3 hotCore = mix(uColor, vec3(0.96, 1.0, 0.99), smoothstep(0.65, 1.0, shaped) * 0.55);
  vec3 color = hotCore * (dotMask * (0.85 + 0.55 * shaped) + halo) * scan * flicker;
  float alpha = clamp((dotMask + halo * 0.72) * smoothstep(0.02, 0.15, tex.a), 0.0, 1.0);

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
    return PHOSPHOR_TINTS.affectionate;
  }
  return PHOSPHOR_TINTS['aiko-lavender'];
}

export function createCrtDitherFilter(
  pixi: typeof PixiNS,
  options: CrtDitherFilterOptions = {},
): CrtDitherFilter {
  const initialColor = options.color ?? PHOSPHOR_TINTS['aiko-lavender'];
  const cellSize = options.cellSize ?? 3.5;
  const filter = new pixi.Filter(undefined, FRAGMENT_SHADER, {
    uCellSize: cellSize,
    uContrast: options.contrast ?? 1.45,
    uEdgeBoost: options.edgeBoost ?? 0.65,
    uAmplitude: 0.0,
    uTime: 0.0,
    uColor: new Float32Array([initialColor[0], initialColor[1], initialColor[2]]),
    uDitherStrength: options.ditherStrength ?? 0.7,
  }) as CrtDitherFilter;
  filter.padding = 0;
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
