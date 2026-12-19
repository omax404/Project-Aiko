/**
 * aiko-app/src/animation/gestureController.ts
 * One-shot gesture and reaction controller for the Vivian Live2D model.
 * Supports smooth overlapping gestures (greet, handToFace, nod, surprisedJolt,
 * goodnight, wink, headpat, curiousTilt) that layer cleanly over idle/physics.
 */

export interface GestureDefinition {
  name: string;
  duration: number; // Duration in seconds
  cooldown: number; // Cooldown in seconds for automatic reactions
  paramOffsets: (progress: number) => Record<string, number>;
}

function easeInOutQuad(t: number): number {
  return t < 0.5 ? 2 * t * t : 1 - Math.pow(-2 * t + 2, 2) / 2;
}

function easeOutBack(t: number): number {
  const c1 = 1.70158;
  const c3 = c1 + 1;
  return 1 + c3 * Math.pow(t - 1, 3) + c1 * Math.pow(t - 1, 2);
}

export const GESTURE_PRESETS: Record<string, GestureDefinition> = {
  greet: {
    name: 'greet',
    duration: 1.45,
    cooldown: 18,
    paramOffsets: (p: number) => {
      const envelope = Math.sin(p * Math.PI);
      return {
        ParamAngleZ: 10.5 * envelope,
        ParamAngleY: 6.0 * Math.sin(p * Math.PI * 2) * envelope,
        Paramsqh: 0.7 * envelope,
        ParamMouthForm: 0.65 * envelope,
        ParamEyeLSmile: 0.85 * envelope,
        ParamEyeRSmile: 0.85 * envelope,
      };
    },
  },

  handToFace: {
    name: 'handToFace',
    duration: 1.8,
    cooldown: 22,
    paramOffsets: (p: number) => {
      const envelope = easeInOutQuad(Math.sin(p * Math.PI));
      return {
        ParamAngleX: 12.0 * envelope,
        ParamAngleY: -12.0 * envelope,
        ParamAngleZ: -7.5 * envelope,
        ParamCheek: 0.85 * envelope,
        Param149: 0.88 * envelope,
        ParamEyeLOpen: -0.35 * envelope,
        ParamEyeROpen: -0.35 * envelope,
        ParamBrowLY: -0.25 * envelope,
        ParamBrowRY: -0.25 * envelope,
      };
    },
  },

  headpat: {
    name: 'headpat',
    duration: 1.75,
    cooldown: 6,
    paramOffsets: (p: number) => {
      const envelope = easeInOutQuad(Math.sin(p * Math.PI));
      const nuzzle = Math.sin(p * Math.PI * 3) * 0.35;
      return {
        ParamAngleY: 6.5 * envelope + nuzzle * 3.0,
        ParamAngleZ: -10.5 * envelope + nuzzle * 4.0,
        ParamAngleX: 5.0 * envelope,
        ParamEyeLOpen: -0.92 * envelope,
        ParamEyeROpen: -0.92 * envelope,
        ParamEyeLSmile: 1.0 * envelope,
        ParamEyeRSmile: 1.0 * envelope,
        ParamMouthForm: 0.75 * envelope,
        ParamCheek: 0.95 * envelope,
        Param149: 0.85 * envelope,
        Paramqq: 0.35 * envelope,
      };
    },
  },

  wink: {
    name: 'wink',
    duration: 1.05,
    cooldown: 5,
    paramOffsets: (p: number) => {
      const envelope = easeInOutQuad(Math.sin(p * Math.PI));
      return {
        ParamAngleZ: 11.0 * envelope,
        ParamAngleX: 6.5 * envelope,
        ParamAngleY: 3.0 * envelope,
        ParamEyeROpen: -1.0 * envelope,
        ParamEyeRSmile: 0.95 * envelope,
        ParamEyeLSmile: 0.45 * envelope,
        ParamMouthForm: 0.65 * envelope,
        Param13: 0.55 * envelope,
        ParamCheek: 0.45 * envelope,
      };
    },
  },

  curiousTilt: {
    name: 'curiousTilt',
    duration: 1.5,
    cooldown: 8,
    paramOffsets: (p: number) => {
      const envelope = easeInOutQuad(Math.sin(p * Math.PI));
      return {
        ParamAngleZ: 14.5 * envelope,
        ParamAngleX: -8.0 * envelope,
        ParamAngleY: 4.5 * envelope,
        ParamEyeLOpen: 0.25 * envelope,
        ParamEyeROpen: 0.25 * envelope,
        ParamBrowLY: 0.55 * envelope,
        ParamBrowRY: 0.35 * envelope,
        Param16: 0.35 * envelope,
        Paramqq: 0.25 * envelope,
      };
    },
  },

  nod: {
    name: 'nod',
    duration: 0.95,
    cooldown: 10,
    paramOffsets: (p: number) => {
      const doubleNod = Math.sin(p * Math.PI * 3);
      const envelope = Math.sin(p * Math.PI);
      return {
        ParamAngleY: -10.5 * doubleNod * envelope,
        ParamAngleZ: 2.5 * envelope,
      };
    },
  },

  surprisedJolt: {
    name: 'surprisedJolt',
    duration: 1.15,
    cooldown: 15,
    paramOffsets: (p: number) => {
      const envelope = easeOutBack(Math.min(1.0, p * 2.0)) * Math.max(0, 1.0 - p);
      return {
        ParamAngleY: 16.0 * envelope,
        ParamAngleX: -5.0 * envelope,
        ParamEyeLOpen: 0.45 * envelope,
        ParamEyeROpen: 0.45 * envelope,
        ParamBrowLY: 0.7 * envelope,
        ParamBrowRY: 0.7 * envelope,
        Param132: 0.65 * envelope,
      };
    },
  },

  goodnight: {
    name: 'goodnight',
    duration: 2.2,
    cooldown: 30,
    paramOffsets: (p: number) => {
      const envelope = Math.sin(p * Math.PI);
      return {
        ParamAngleY: -11.0 * envelope,
        ParamAngleZ: 6.5 * envelope,
        ParamEyeLOpen: -0.65 * envelope,
        ParamEyeROpen: -0.65 * envelope,
        ParamMouthForm: 0.4 * envelope,
      };
    },
  },

  giggle: {
    name: 'giggle',
    duration: 1.5,
    cooldown: 4,
    paramOffsets: (p: number) => {
      const envelope = easeInOutQuad(Math.sin(p * Math.PI));
      const bounce = Math.abs(Math.sin(p * Math.PI * 4));
      return {
        ParamAngleY: (4.0 + 7.0 * bounce) * envelope,
        ParamAngleZ: 8.5 * Math.sin(p * Math.PI * 2) * envelope,
        ParamEyeLOpen: -0.82 * envelope,
        ParamEyeROpen: -0.82 * envelope,
        ParamEyeLSmile: 1.0 * envelope,
        ParamEyeRSmile: 1.0 * envelope,
        ParamMouthForm: 0.9 * envelope,
        ParamMouthOpenY: (0.28 + 0.42 * bounce) * envelope,
        ParamCheek: 0.72 * envelope,
      };
    },
  },

  smug: {
    name: 'smug',
    duration: 1.65,
    cooldown: 4,
    paramOffsets: (p: number) => {
      const envelope = easeInOutQuad(Math.sin(p * Math.PI));
      return {
        ParamAngleX: 11.0 * envelope,
        ParamAngleY: 5.5 * envelope,
        ParamAngleZ: -12.0 * envelope,
        ParamEyeLOpen: -0.42 * envelope,
        ParamEyeROpen: -0.28 * envelope,
        ParamBrowLY: -0.25 * envelope,
        ParamBrowRY: 0.55 * envelope,
        ParamMouthForm: 0.8 * envelope,
        ParamEyeLSmile: 0.45 * envelope,
        ParamEyeRSmile: 0.45 * envelope,
      };
    },
  },

  pout: {
    name: 'pout',
    duration: 1.7,
    cooldown: 4,
    paramOffsets: (p: number) => {
      const envelope = easeInOutQuad(Math.sin(p * Math.PI));
      return {
        ParamAngleX: -14.0 * envelope,
        ParamAngleY: -6.0 * envelope,
        ParamAngleZ: 9.0 * envelope,
        ParamEyeLOpen: -0.22 * envelope,
        ParamEyeROpen: -0.22 * envelope,
        ParamBrowLY: -0.65 * envelope,
        ParamBrowRY: -0.65 * envelope,
        ParamMouthForm: -0.85 * envelope,
        ParamCheek: 0.65 * envelope,
      };
    },
  },

  starstruck: {
    name: 'starstruck',
    duration: 1.6,
    cooldown: 4,
    paramOffsets: (p: number) => {
      const envelope = easeOutBack(Math.min(1.0, p * 2.2)) * Math.max(0, 1.0 - p * 0.85);
      const bob = Math.sin(p * Math.PI * 3) * 0.5;
      return {
        ParamAngleY: (9.0 + bob * 4.0) * envelope,
        ParamAngleZ: 7.0 * Math.sin(p * Math.PI * 2) * envelope,
        ParamEyeLOpen: 0.45 * envelope,
        ParamEyeROpen: 0.45 * envelope,
        ParamBrowLY: 0.75 * envelope,
        ParamBrowRY: 0.75 * envelope,
        ParamMouthForm: 0.95 * envelope,
        ParamMouthOpenY: 0.52 * envelope,
        ParamCheek: 0.85 * envelope,
      };
    },
  },

  yawn: {
    name: 'yawn',
    duration: 2.1,
    cooldown: 5,
    paramOffsets: (p: number) => {
      const envelope = easeInOutQuad(Math.sin(p * Math.PI));
      return {
        ParamAngleY: 7.0 * Math.sin(p * Math.PI) - 8.0 * Math.max(0, p - 0.5),
        ParamAngleZ: -9.0 * envelope,
        ParamEyeLOpen: -0.88 * envelope,
        ParamEyeROpen: -0.88 * envelope,
        ParamBrowLY: 0.35 * envelope,
        ParamBrowRY: 0.35 * envelope,
        ParamMouthOpenY: 0.85 * Math.pow(envelope, 1.4),
        ParamMouthForm: -0.35 * envelope,
      };
    },
  },

  flustered: {
    name: 'flustered',
    duration: 1.55,
    cooldown: 4,
    paramOffsets: (p: number) => {
      const envelope = easeInOutQuad(Math.sin(p * Math.PI));
      const shake = Math.sin(p * Math.PI * 6);
      return {
        ParamAngleX: 11.0 * shake * envelope,
        ParamAngleY: -9.5 * envelope,
        ParamAngleZ: -8.0 * shake * envelope,
        ParamEyeBallX: 0.65 * shake * envelope,
        ParamEyeLOpen: 0.25 * envelope,
        ParamEyeROpen: 0.25 * envelope,
        ParamBrowLY: 0.6 * envelope,
        ParamBrowRY: 0.6 * envelope,
        ParamMouthOpenY: 0.25 * envelope,
        ParamCheek: 1.0 * envelope,
        Param149: 0.95 * envelope,
      };
    },
  },

  blushMelt: {
    name: 'blushMelt',
    duration: 2.0,
    cooldown: 4,
    paramOffsets: (p: number) => {
      const envelope = easeInOutQuad(Math.sin(p * Math.PI));
      const sway = Math.sin(p * Math.PI * 2);
      return {
        ParamAngleZ: (12.0 + 4.0 * sway) * envelope,
        ParamAngleY: -5.0 * envelope,
        ParamAngleX: 6.0 * sway * envelope,
        ParamEyeLOpen: -0.55 * envelope,
        ParamEyeROpen: -0.55 * envelope,
        ParamEyeLSmile: 0.95 * envelope,
        ParamEyeRSmile: 0.95 * envelope,
        ParamMouthForm: 0.85 * envelope,
        ParamCheek: 1.0 * envelope,
        Param149: 0.95 * envelope,
      };
    },
  },

  blowKiss: {
    name: 'blowKiss',
    duration: 1.45,
    cooldown: 4,
    paramOffsets: (p: number) => {
      const envelope = easeInOutQuad(Math.sin(p * Math.PI));
      return {
        ParamAngleZ: -11.5 * envelope,
        ParamAngleY: 7.0 * envelope,
        ParamAngleX: -5.0 * envelope,
        ParamEyeROpen: -1.0 * envelope,
        ParamEyeRSmile: 0.95 * envelope,
        ParamEyeLSmile: 0.5 * envelope,
        ParamMouthForm: -0.45 * envelope,
        ParamMouthOpenY: 0.22 * envelope,
        ParamCheek: 0.85 * envelope,
      };
    },
  },

  glare: {
    name: 'glare',
    duration: 1.75,
    cooldown: 4,
    paramOffsets: (p: number) => {
      const envelope = easeInOutQuad(Math.sin(p * Math.PI));
      return {
        ParamAngleY: -10.5 * envelope,
        ParamAngleX: 7.0 * envelope,
        ParamAngleZ: -6.0 * envelope,
        ParamEyeLOpen: -0.5 * envelope,
        ParamEyeROpen: -0.5 * envelope,
        ParamBrowLY: -0.95 * envelope,
        ParamBrowRY: -0.95 * envelope,
        ParamMouthForm: -0.75 * envelope,
        Param148: 0.75 * envelope,
      };
    },
  },

  confused: {
    name: 'confused',
    duration: 1.7,
    cooldown: 4,
    paramOffsets: (p: number) => {
      const envelope = easeInOutQuad(Math.sin(p * Math.PI));
      const tilt = Math.sin(p * Math.PI * 2);
      return {
        ParamAngleZ: 17.5 * tilt * envelope,
        ParamAngleX: -7.0 * tilt * envelope,
        ParamAngleY: 3.5 * envelope,
        ParamEyeLOpen: 0.2 * envelope,
        ParamEyeROpen: -0.25 * envelope,
        ParamBrowLY: 0.7 * envelope,
        ParamBrowRY: -0.45 * envelope,
        ParamMouthForm: -0.35 * envelope,
        ParamMouthOpenY: 0.18 * envelope,
      };
    },
  },

  teary: {
    name: 'teary',
    duration: 2.1,
    cooldown: 5,
    paramOffsets: (p: number) => {
      const envelope = easeInOutQuad(Math.sin(p * Math.PI));
      const quiver = Math.sin(p * Math.PI * 8) * 0.25;
      return {
        ParamAngleY: (-11.0 + quiver * 3.0) * envelope,
        ParamAngleZ: (-7.0 + quiver * 4.0) * envelope,
        ParamEyeLOpen: -0.35 * envelope,
        ParamEyeROpen: -0.35 * envelope,
        ParamBrowLY: 0.65 * envelope,
        ParamBrowRY: 0.65 * envelope,
        ParamMouthForm: -0.8 * envelope,
        ParamMouthOpenY: 0.16 * envelope,
        Param147: 0.85 * envelope,
      };
    },
  },

  thinkingDeep: {
    name: 'thinkingDeep',
    duration: 1.9,
    cooldown: 6,
    paramOffsets: (p: number) => {
      const envelope = easeInOutQuad(Math.sin(p * Math.PI));
      return {
        ParamAngleX: -11.0 * envelope,
        ParamAngleY: 8.0 * envelope,
        ParamAngleZ: 9.0 * envelope,
        ParamEyeBallX: -0.75 * envelope,
        ParamEyeBallY: 0.6 * envelope,
        ParamEyeLOpen: -0.22 * envelope,
        ParamEyeROpen: -0.22 * envelope,
        ParamBrowLY: -0.25 * envelope,
        ParamBrowRY: 0.35 * envelope,
      };
    },
  },
};

export class GestureController {
  private activeGesture: {
    preset: GestureDefinition;
    elapsed: number;
  } | null = null;

  private cooldownTimers: Map<string, number> = new Map();

  public update(dt: number): Record<string, number> {
    for (const [key, time] of this.cooldownTimers.entries()) {
      const remaining = time - dt;
      if (remaining <= 0) {
        this.cooldownTimers.delete(key);
      } else {
        this.cooldownTimers.set(key, remaining);
      }
    }

    if (!this.activeGesture) return {};

    this.activeGesture.elapsed += dt;
    const { preset, elapsed } = this.activeGesture;
    const progress = Math.min(1.0, elapsed / preset.duration);

    if (progress >= 1.0) {
      this.activeGesture = null;
      return {};
    }

    return preset.paramOffsets(progress);
  }

  public playGesture(name: string, options?: { force?: boolean }): boolean {
    const preset = GESTURE_PRESETS[name];
    if (!preset) {
      console.warn(`[GestureController] Unknown gesture: ${name}`);
      return false;
    }

    if (!options?.force && this.cooldownTimers.has(name)) {
      return false;
    }

    this.activeGesture = { preset, elapsed: 0 };
    this.cooldownTimers.set(name, preset.cooldown);
    return true;
  }

  public isPlaying(): boolean {
    return this.activeGesture !== null;
  }
}
