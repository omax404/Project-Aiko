/**
 * aiko-app/src/animation/idleLayer.ts
 * AAA Procedural Idle, Gaze Choreography, & Living Character Engine.
 * Drives multi-harmonic asymmetrical breathing, autonomous curiosity glances,
 * asymmetric single/double biological blinks, idle micro-smiles, subtle lip/cheek
 * micro-movements, and umbrella-hand physics excitation (Paramsqh).
 */

export interface IdleOutputs {
  eyeLOpenOffset: number; // 0.0 during blink, 1.0 open
  eyeROpenOffset: number;
  eyeBallX: number;       // Autonomous + saccade eye offset
  eyeBallY: number;
  angleXOffset: number;   // Smooth head sway X
  angleYOffset: number;   // Smooth head sway Y
  angleZOffset: number;   // Smooth head sway Z
  breathOffset: number;   // 0.0 to 1.0 (asymmetric breathing wave)

  // Secondary & micro-expression channels
  jitterVal: number;
  tearLVal: number;
  tearRVal: number;
  bobaWobble: number;
  handSway: number;       // Drives Paramsqh -> umbrella & sleeve physics
  umbrellaAccentX: number;
  umbrellaAccentY: number;
  idleSmileMicro: number;
  microPuff: number;
  microPurse: number;
}

export class IdleLayer {
  private time: number = 0;

  // Breathing State
  private breathPhase: number = Math.random() * Math.PI * 2;
  private breathCycleDuration: number = 4.1;

  // Autonomous Head Posture & Visual Interest State
  private swayTimer: number = 0;
  private nextSwayTime: number = 2.6;
  private targetSwayX: number = 0;
  private targetSwayY: number = 0;
  private targetSwayZ: number = 0;
  private currentSwayX: number = 0;
  private currentSwayY: number = 0;
  private currentSwayZ: number = 0;
  private velocitySwayX: number = 0;
  private velocitySwayY: number = 0;
  private velocitySwayZ: number = 0;

  // Blinking State Machine
  private blinkTimer: number = 0;
  private nextBlinkTime: number = 2.8;
  private isBlinking: boolean = false;
  private isDoubleBlink: boolean = false;
  private blinkDuration: number = 0.14;
  private blinkProgress: number = 0;

  // Autonomous Eye Gaze Saccades + Curiosity Glances
  private saccadeTimer: number = 0;
  private nextSaccadeTime: number = 1.8;
  private targetGazeX: number = 0;
  private targetGazeY: number = 0;
  private currentGazeX: number = 0;
  private currentGazeY: number = 0;

  // Idle Cute Micro-Behavior Timer (cheek puff / soft hum / shy glance)
  private microTimer: number = 0;
  private nextMicroTime: number = 6.5;
  private microRemaining: number = 0;
  private microType: 'none' | 'puff' | 'purse' = 'none';

  // Golden-ratio incommensurable harmonic phase
  private noisePhase: number = Math.random() * 100;

  private stepSpring(
    current: number,
    velocity: number,
    target: number,
    omega: number,
    dt: number
  ): [number, number] {
    const x0 = current - target;
    const expTerm = Math.exp(-omega * dt);
    const c = velocity + omega * x0;
    const nextPos = (x0 + c * dt) * expTerm + target;
    const nextVel = (velocity - omega * c * dt) * expTerm;
    return [nextPos, nextVel];
  }

  /**
   * Asymmetric biological blink curve:
   * Eyelid snaps shut rapidly (30%) and opens smoothly (70%).
   */
  private computeSingleBlinkCurve(t: number): number {
    const clamped = Math.max(0, Math.min(1, t));
    const closeSplit = 0.3;
    if (clamped < closeSplit) {
      const p = clamped / closeSplit;
      return 1.0 - p * p * (3 - 2 * p);
    }
    const p = (clamped - closeSplit) / (1.0 - closeSplit);
    return p * p * (3 - 2 * p);
  }

  public update(
    dt: number,
    targetBlinkInterval: number = 3.5,
    breathDepth: number = 1.0,
    cortisol: number = 0.2,
    adrenaline: number = 0.1,
    dopamine: number = 0.5,
    mouthAmplitude: number = 0.0
  ): IdleOutputs {
    const safeDt = Math.max(0.0001, Math.min(0.05, dt));
    this.time += safeDt;
    const adrenalinePulse = adrenaline * 0.12;

    // 1. Asymmetric Natural Breathing Wave (smooth inhale + relaxed linger on exhale)
    const cycleMod = this.breathCycleDuration + Math.sin(this.time * 0.23) * 0.4;
    const breathFreq = (2 * Math.PI) / cycleMod;
    this.breathPhase = (this.breathPhase + breathFreq * safeDt) % (Math.PI * 2);
    const rawSine = Math.sin(this.breathPhase);
    const shaped = (rawSine * 0.5 + 0.5);
    // Slightly fuller chest lift using smoothstep cubed + secondary chest rib harmonic
    const chestWave = shaped * shaped * (3 - 2 * shaped);
    const breathOffset = Math.max(0, Math.min(1.0, chestWave * breathDepth));

    // 2. Expressive Autonomous Head Posture Shifts (every 2.5–5.5s)
    this.swayTimer += safeDt;
    if (this.swayTimer >= this.nextSwayTime) {
      this.swayTimer = 0;
      this.nextSwayTime = 2.6 + Math.random() * 2.8;

      const returnToUser = Math.random() < 0.35;
      if (returnToUser) {
        this.targetSwayX = (Math.random() - 0.5) * 3.0;
        this.targetSwayY = 1.0 + (Math.random() - 0.5) * 2.5;
        this.targetSwayZ = (Math.random() - 0.5) * 5.0;
      } else {
        this.targetSwayX = (Math.random() - 0.5) * 16.0;
        this.targetSwayY = (Math.random() - 0.5) * 11.0;
        this.targetSwayZ = (Math.random() - 0.5) * 13.5;
      }
    }

    [this.currentSwayX, this.velocitySwayX] = this.stepSpring(
      this.currentSwayX,
      this.velocitySwayX,
      this.targetSwayX,
      1.75,
      safeDt
    );
    [this.currentSwayY, this.velocitySwayY] = this.stepSpring(
      this.currentSwayY,
      this.velocitySwayY,
      this.targetSwayY,
      1.55,
      safeDt
    );
    [this.currentSwayZ, this.velocitySwayZ] = this.stepSpring(
      this.currentSwayZ,
      this.velocitySwayZ,
      this.targetSwayZ,
      1.45,
      safeDt
    );

    // 3. Biological Single & Double Blinking
    let eyeOpenMultiplier = 1.0;
    this.blinkTimer += safeDt;

    if (!this.isBlinking) {
      if (this.blinkTimer >= this.nextBlinkTime) {
        this.isBlinking = true;
        this.blinkProgress = 0;
        this.isDoubleBlink = Math.random() < 0.2;
        this.blinkDuration = 0.13 + Math.random() * 0.04;
      }
    } else {
      this.blinkProgress += safeDt;
      const effectiveDuration = this.isDoubleBlink ? this.blinkDuration * 2.05 : this.blinkDuration;
      const progressRatio = this.blinkProgress / effectiveDuration;

      if (progressRatio >= 1.0) {
        this.isBlinking = false;
        this.blinkTimer = 0;
        this.nextBlinkTime = Math.max(
          1.4,
          targetBlinkInterval * (0.6 + Math.random() * 0.8) - adrenalinePulse
        );
      } else if (this.isDoubleBlink) {
        const subProgress = (progressRatio * 2.0) % 1.0;
        eyeOpenMultiplier = this.computeSingleBlinkCurve(subProgress);
      } else {
        eyeOpenMultiplier = this.computeSingleBlinkCurve(progressRatio);
      }
    }

    // 4. Autonomous Micro Gaze Saccades & Curiosity Glances
    this.saccadeTimer += safeDt;
    if (this.saccadeTimer >= this.nextSaccadeTime) {
      this.saccadeTimer = 0;
      this.nextSaccadeTime = 1.3 + Math.random() * 2.4;
      const roll = Math.random();
      if (roll < 0.52) {
        // Meet viewer's eyes warmly
        this.targetGazeX = (Math.random() - 0.5) * 0.08;
        this.targetGazeY = (Math.random() - 0.5) * 0.06;
      } else if (roll < 0.82) {
        // Subtle curious glance
        this.targetGazeX = (Math.random() - 0.5) * 0.42;
        this.targetGazeY = (Math.random() - 0.5) * 0.28;
      } else {
        // Thoughtful upward side-glance
        this.targetGazeX = (Math.random() < 0.5 ? -1 : 1) * (0.28 + Math.random() * 0.22);
        this.targetGazeY = 0.18 + Math.random() * 0.16;
      }
    }
    const saccadeBlend = 1.0 - Math.exp(-12.0 * safeDt);
    this.currentGazeX += (this.targetGazeX - this.currentGazeX) * saccadeBlend;
    this.currentGazeY += (this.targetGazeY - this.currentGazeY) * saccadeBlend;

    // 5. Occasional Cute Micro-Behavior (soft cheek puff or pursed-lip thought)
    let microPuff = 0;
    let microPurse = 0;
    if (this.microRemaining > 0) {
      this.microRemaining = Math.max(0, this.microRemaining - safeDt);
      const env = Math.sin((this.microRemaining / 1.4) * Math.PI);
      if (this.microType === 'puff') microPuff = 0.45 * env;
      if (this.microType === 'purse') microPurse = 0.4 * env;
    } else {
      this.microTimer += safeDt;
      if (this.microTimer >= this.nextMicroTime) {
        this.microTimer = 0;
        this.nextMicroTime = 7.0 + Math.random() * 6.0;
        if (mouthAmplitude < 0.05) {
          this.microType = Math.random() < 0.5 ? 'puff' : 'purse';
          this.microRemaining = 1.4;
        }
      }
    }

    // 6. Multi-Harmonic Golden-Ratio Organic Drift + Conversational Cadence
    this.noisePhase += safeDt * 1.18;
    const harmonicX =
      Math.sin(this.noisePhase * 0.85) * 3.1 +
      Math.sin(this.noisePhase * 1.618 + 1.3) * 1.35;
    const harmonicY =
      Math.cos(this.noisePhase * 0.65) * 2.2 +
      Math.sin(this.noisePhase * 1.382 + 0.5) * 0.95;
    const harmonicZ =
      Math.sin(this.noisePhase * 0.52 + 0.8) * 3.2 +
      Math.cos(this.noisePhase * 1.12) * 1.25;

    const speechActive = Math.min(1.0, mouthAmplitude * 1.55);
    const speechNodY = speechActive * Math.sin(this.time * 7.2) * 3.8;
    const speechTiltZ = speechActive * Math.cos(this.time * 3.9) * 2.9;
    const speechYawX = speechActive * Math.sin(this.time * 2.8) * 2.5;

    const bobaWobble = Math.sin(this.time * 3.4) * (0.08 + dopamine * 0.14 + mouthAmplitude * 0.22);
    const jitterVal = cortisol > 0.68 ? Math.sin(this.time * 18.0) * 0.14 : 0;
    const tearVal = cortisol > 0.75 ? Math.sin(this.time * 2.0) * 0.4 + 0.4 : 0;

    // Continuous umbrella hand & ribbon breeze excitation (fed into Paramsqh physics)
    const handSway =
      Math.sin(this.time * 0.92 + 0.7) * 0.36 +
      Math.sin(this.time * 1.85) * 0.14 +
      rawSine * 0.16;
    const umbrellaAccentX = Math.sin(this.time * 0.62) * 0.28 + Math.cos(this.time * 1.31) * 0.1;
    const umbrellaAccentY = rawSine * 0.24;
    const idleSmileMicro =
      (Math.sin(this.time * 0.42) * 0.5 + 0.5) * 0.18 * (0.45 + dopamine * 0.55);

    const totalAngleX = this.currentSwayX + harmonicX + speechYawX;
    const totalAngleY = this.currentSwayY + rawSine * 1.9 + harmonicY + speechNodY;
    const totalAngleZ = this.currentSwayZ + harmonicZ + speechTiltZ;

    return {
      eyeLOpenOffset: eyeOpenMultiplier,
      eyeROpenOffset: eyeOpenMultiplier,
      eyeBallX: this.currentGazeX,
      eyeBallY: this.currentGazeY,
      angleXOffset: totalAngleX,
      angleYOffset: totalAngleY,
      angleZOffset: totalAngleZ,
      breathOffset,
      jitterVal,
      tearLVal: tearVal,
      tearRVal: tearVal,
      bobaWobble,
      handSway,
      umbrellaAccentX,
      umbrellaAccentY,
      idleSmileMicro,
      microPuff,
      microPurse,
    };
  }
}
