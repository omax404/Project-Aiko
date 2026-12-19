/**
 * aiko-app/src/animation/paramBinder.ts
 * Multi-layer Cubism 4 parameter binder for the Vivian Live2D model.
 *
 * Feeds all primary kinematic & facial expression drivers into Live2D BEFORE
 * `physics.evaluate()` (`vivian.physics3.json`, 63 pendulum chains) so that
 * BodyAngleX/Y/Z, shoulders/hips, 6 hair groups, elf ears, eyelashes, sleeves,
 * skirt ruffles, collar ribbons, bust, and umbrella tassels react naturally.
 */

import { ExpressionPreset } from './expressionBlender';
import { IdleOutputs } from './idleLayer';
import { MultiSpringController } from './springSmoother';

const BOUND_PARAMETER_IDS = [
  'ParamAngleX', 'PARAM_ANGLE_X', 'ParamAngleY', 'PARAM_ANGLE_Y', 'ParamAngleZ', 'PARAM_ANGLE_Z',
  'ParamEyeLOpen', 'PARAM_EYE_L_OPEN', 'ParamEyeROpen', 'PARAM_EYE_R_OPEN',
  'ParamEyeLSmile', 'ParamEyeRSmile', 'ParamEyeBallX', 'PARAM_EYE_BALL_X',
  'ParamEyeBallY', 'PARAM_EYE_BALL_Y', 'ParamBrowLY', 'PARAM_BROW_L_Y', 'ParamBrowRY', 'PARAM_BROW_R_Y',
  'ParamBrowLAngle', 'ParamBrowRAngle',
  'ParamMouthForm', 'PARAM_MOUTH_FORM', 'ParamMouthOpenY', 'PARAM_MOUTH_OPEN_Y',
  'ParamBreath', 'PARAM_BREATH',
  'ParamCheek', 'PARAM_CHEEK',
  'Paramqq', 'Paramsqh',
  'Param13', 'Param14', 'Param15', 'Param16', 'Parammz',
  'Param132', 'Param135', 'Param144', 'Param145', 'Param146', 'Param149', 'Param150',
  'ParamA', 'ParamI', 'ParamU', 'ParamE', 'ParamO',
  'Paramhbx', 'Paramhby',
];

export interface ParameterMetadata {
  id: string;
  min: number;
  max: number;
  defaultValue: number;
}

export class ParamBinder {
  private idMap: Map<string, string> = new Map();
  private metadata: Map<string, ParameterMetadata> = new Map();
  private springs: MultiSpringController = new MultiSpringController();

  constructor(model: any) {
    // Eye-first lead/follow: eyes snap faster (22) than head (9.5/8.0), which feeds physics
    this.springs.register('angleX', 0, 9.5);
    this.springs.register('angleY', 0, 9.5);
    this.springs.register('angleZ', 0, 8.0);
    this.springs.register('eyeLOpen', 1.0, 26);
    this.springs.register('eyeROpen', 1.0, 26);
    this.springs.register('eyeBallX', 0, 22);
    this.springs.register('eyeBallY', 0, 22);
    this.springs.register('browLY', 0, 14);
    this.springs.register('browRY', 0, 14);
    this.springs.register('mouthForm', 0.1, 16);
    this.springs.register('mouthOpen', 0, 24);
    this.springs.register('blush', 0, 8);
    this.springs.register('eyeLSmile', 0, 14);
    this.springs.register('eyeRSmile', 0, 14);
    this.springs.register('lean', 0.1, 6);
    this.springs.register('handSway', 0, 7);
    this.springs.register('vowelA', 0, 24);
    this.springs.register('vowelI', 0, 24);
    this.springs.register('vowelU', 0, 24);
    this.springs.register('vowelE', 0, 24);
    this.springs.register('vowelO', 0, 24);
    this.refreshParameters(model);
  }

  public refreshParameters(model: any): void {
    this.idMap.clear();
    this.metadata.clear();

    if (!model) return;

    const coreModel = model.internalModel?.coreModel ?? model;
    if (typeof coreModel.getParameterIndex === 'function') {
      for (const id of BOUND_PARAMETER_IDS) {
        try {
          const index = coreModel.getParameterIndex(id);
          if (typeof index !== 'number' || index < 0) continue;

          this.idMap.set(id.toLowerCase(), id);
          this.metadata.set(id, {
            id,
            min: coreModel.getParameterMinimumValue?.(index) ?? -30,
            max: coreModel.getParameterMaximumValue?.(index) ?? 30,
            defaultValue: coreModel.getParameterDefaultValue?.(index) ?? 0,
          });
        } catch (_) {}
      }
    } else {
      const params = model.internalModel?.parameters || [];
      if (Array.isArray(params)) {
        params.forEach((parameter: any) => {
          if (!parameter || typeof parameter.id !== 'string') return;
          const id = parameter.id;
          this.idMap.set(id.toLowerCase(), id);
          this.metadata.set(id, {
            id,
            min: typeof parameter.min === 'number' ? parameter.min : -30,
            max: typeof parameter.max === 'number' ? parameter.max : 30,
            defaultValue: typeof parameter.defaultValue === 'number' ? parameter.defaultValue : 0,
          });
        });
      }
    }
  }

  public getActualId(standardId: string): string | undefined {
    return this.idMap.get(standardId.toLowerCase());
  }

  public applyValue(coreModel: any, standardId: string, value: number): void {
    if (!coreModel) return;

    const actualId = this.getActualId(standardId);
    if (!actualId) return;

    const meta = this.metadata.get(actualId);
    if (meta) {
      value = Math.max(meta.min, Math.min(meta.max, value));
    }

    try {
      if (typeof coreModel.setParameterValueById === 'function') {
        coreModel.setParameterValueById(actualId, value);
      } else if (typeof coreModel.getParameterIndex === 'function' && typeof coreModel.setParameterValueByIndex === 'function') {
        const index = coreModel.getParameterIndex(actualId);
        if (index >= 0) coreModel.setParameterValueByIndex(index, value);
      }
    } catch (_) {}
  }

  private smooth(key: string, target: number, dt?: number): number {
    if (typeof dt === 'number' && dt > 0) {
      return this.springs.update(key, target, dt);
    }
    this.springs.setVal(key, target);
    return target;
  }

  public bind(
    coreModel: any,
    expression: ExpressionPreset,
    idle: IdleOutputs,
    gaze: { x: number; y: number },
    gestureOffsets: Record<string, number>,
    isTalking: boolean,
    mouthAmplitude: number,
    dt?: number,
    vowelFormOffset: number = 0,
    vowelWeights?: { a: number; i: number; u: number; e: number; o: number }
  ): void {
    if (!coreModel) return;

    const g = (id: string) => gestureOffsets[id] || 0;

    // 1. Head Angles (Yaw, Pitch, Roll) — feeds ALL 63 physics pendulums (body, hair, ears, skirt, umbrella)
    const targetAngleX = Math.max(
      -28.0,
      Math.min(28.0, (expression.headTiltX * 15.0) + (gaze.x * 16.0) + idle.angleXOffset + g('ParamAngleX'))
    );
    const angleXVal = this.smooth('angleX', targetAngleX, dt);
    this.applyValue(coreModel, 'ParamAngleX', angleXVal);
    this.applyValue(coreModel, 'PARAM_ANGLE_X', angleXVal);

    const targetAngleY = Math.max(
      -28.0,
      Math.min(28.0, (expression.headTiltY * 12.0) + (gaze.y * 13.5) + idle.angleYOffset + g('ParamAngleY'))
    );
    const angleYVal = this.smooth('angleY', targetAngleY, dt);
    this.applyValue(coreModel, 'ParamAngleY', angleYVal);
    this.applyValue(coreModel, 'PARAM_ANGLE_Y', angleYVal);

    const targetAngleZ = Math.max(
      -28.0,
      Math.min(28.0, (expression.headTiltZ * 18.0) + (gaze.x * -3.5) + idle.angleZOffset + g('ParamAngleZ'))
    );
    const angleZVal = this.smooth('angleZ', targetAngleZ, dt);
    this.applyValue(coreModel, 'ParamAngleZ', angleZVal);
    this.applyValue(coreModel, 'PARAM_ANGLE_Z', angleZVal);

    // 2. Asymmetric Blink + Eye Openness (drives ear wiggle PhysicsSetting46/47 & eyelash PhysicsSetting44/45!)
    const targetEyeL = Math.max(0, Math.min(1.4, (expression.eyeOpenness * idle.eyeLOpenOffset) + g('ParamEyeLOpen')));
    const targetEyeR = Math.max(0, Math.min(1.4, (expression.eyeOpenness * idle.eyeROpenOffset) + g('ParamEyeROpen')));
    const eyeLVal = this.smooth('eyeLOpen', targetEyeL, dt);
    const eyeRVal = this.smooth('eyeROpen', targetEyeR, dt);
    this.applyValue(coreModel, 'ParamEyeLOpen', eyeLVal);
    this.applyValue(coreModel, 'PARAM_EYE_L_OPEN', eyeLVal);
    this.applyValue(coreModel, 'ParamEyeROpen', eyeRVal);
    this.applyValue(coreModel, 'PARAM_EYE_R_OPEN', eyeRVal);

    // Independent Left/Right Eye Smile (supports wink + warm idle smile + blink crease)
    const blinkSquint = (1.0 - idle.eyeLOpenOffset) * 0.22;
    const baseSmile = (expression.eyeSmile || 0) + (idle.idleSmileMicro || 0) + blinkSquint;
    const eyeLSmileVal = this.smooth('eyeLSmile', Math.max(0, Math.min(1.0, baseSmile + g('ParamEyeLSmile'))), dt);
    const eyeRSmileVal = this.smooth('eyeRSmile', Math.max(0, Math.min(1.0, baseSmile + g('ParamEyeRSmile'))), dt);
    this.applyValue(coreModel, 'ParamEyeLSmile', eyeLSmileVal);
    this.applyValue(coreModel, 'ParamEyeRSmile', eyeRSmileVal);

    // Fast Eye-First Gaze Tracking + Saccades
    const targetEyeBallX = Math.max(-0.9, Math.min(0.9, (gaze.x * 0.82) + idle.eyeBallX));
    const targetEyeBallY = Math.max(-0.75, Math.min(0.75, (gaze.y * 0.72) + idle.eyeBallY));
    const eyeBallX = this.smooth('eyeBallX', targetEyeBallX, dt);
    const eyeBallY = this.smooth('eyeBallY', targetEyeBallY, dt);
    this.applyValue(coreModel, 'ParamEyeBallX', eyeBallX);
    this.applyValue(coreModel, 'PARAM_EYE_BALL_X', eyeBallX);
    this.applyValue(coreModel, 'ParamEyeBallY', eyeBallY);
    this.applyValue(coreModel, 'PARAM_EYE_BALL_Y', eyeBallY);

    // 3. Asymmetric Brows (supports curious single-brow lift!)
    const speechBrowLift = isTalking ? Math.min(0.28, mouthAmplitude * 0.34) : 0;
    const blinkBrowSoften = (1.0 - idle.eyeLOpenOffset) * -0.08;
    const browLTarget = Math.max(-1.0, Math.min(1.0, expression.browTension + speechBrowLift + blinkBrowSoften + g('ParamBrowLY')));
    const browRTarget = Math.max(-1.0, Math.min(1.0, expression.browTension + speechBrowLift + blinkBrowSoften + g('ParamBrowRY')));
    const browLVal = this.smooth('browLY', browLTarget, dt);
    const browRVal = this.smooth('browRY', browRTarget, dt);
    this.applyValue(coreModel, 'ParamBrowLY', browLVal);
    this.applyValue(coreModel, 'PARAM_BROW_L_Y', browLVal);
    this.applyValue(coreModel, 'ParamBrowRY', browRVal);
    this.applyValue(coreModel, 'PARAM_BROW_R_Y', browRVal);
    this.applyValue(coreModel, 'ParamBrowLAngle', browLVal * 0.65);
    this.applyValue(coreModel, 'ParamBrowRAngle', browRVal * 0.65);

    // 4. Mouth Curves, Openness & 5-Vowel Blendshapes
    const targetMouthForm = Math.max(
      -1.0,
      Math.min(1.0, expression.mouthCurve + (idle.idleSmileMicro || 0) * 0.4 + (isTalking ? vowelFormOffset : 0) + g('ParamMouthForm'))
    );
    const mouthForm = this.smooth('mouthForm', targetMouthForm, dt);
    this.applyValue(coreModel, 'ParamMouthForm', mouthForm);
    this.applyValue(coreModel, 'PARAM_MOUTH_FORM', mouthForm);

    const targetMouthOpen = isTalking
      ? Math.max(expression.mouthOpen * 0.5, Math.min(1.0, mouthAmplitude * 1.6))
      : expression.mouthOpen;
    const lipSyncMouthOpen = this.smooth('mouthOpen', targetMouthOpen, dt);
    this.applyValue(coreModel, 'ParamMouthOpenY', lipSyncMouthOpen);
    this.applyValue(coreModel, 'PARAM_MOUTH_OPEN_Y', lipSyncMouthOpen);

    const vw = isTalking && vowelWeights ? vowelWeights : { a: 0, i: 0, u: 0, e: 0, o: 0 };
    this.applyValue(coreModel, 'ParamA', this.smooth('vowelA', vw.a * lipSyncMouthOpen, dt));
    this.applyValue(coreModel, 'ParamI', this.smooth('vowelI', vw.i * lipSyncMouthOpen, dt));
    this.applyValue(coreModel, 'ParamU', this.smooth('vowelU', vw.u * lipSyncMouthOpen, dt));
    this.applyValue(coreModel, 'ParamE', this.smooth('vowelE', vw.e * lipSyncMouthOpen, dt));
    this.applyValue(coreModel, 'ParamO', this.smooth('vowelO', vw.o * lipSyncMouthOpen, dt));

    // Articulation & cute facial micro-channels
    this.applyValue(coreModel, 'Param14', isTalking ? Math.min(1.0, lipSyncMouthOpen * 0.85) : 0);
    this.applyValue(coreModel, 'Param15', expression.name === 'pouty' ? 0.65 : 0);
    this.applyValue(
      coreModel,
      'Param16',
      Math.max(expression.name === 'pouty' || expression.name === 'shy' ? 0.3 : 0, (idle.microPuff || 0) + g('Param16'))
    );
    this.applyValue(coreModel, 'Param13', Math.max(-1.0, Math.min(1.0, (expression.name === 'flirty' ? 0.55 : 0) + g('Param13'))));
    this.applyValue(coreModel, 'Parammz', Math.max(0, Math.min(1.0, (expression.name === 'shy' ? 0.25 : 0) + (idle.microPurse || 0))));

    // 5. Breathing, Forward Lean, Umbrella Hand & Hairpin Physics Drivers
    this.applyValue(coreModel, 'ParamBreath', idle.breathOffset);
    this.applyValue(coreModel, 'PARAM_BREATH', idle.breathOffset);

    const leanTarget = (expression.name === 'happy' || expression.name === 'flirty' ? 0.32 : 0.1) + g('Paramqq') + (isTalking ? 0.12 : 0);
    this.applyValue(coreModel, 'Paramqq', this.smooth('lean', Math.max(-0.5, Math.min(1.0, leanTarget)), dt));
    this.applyValue(coreModel, 'Paramsqh', this.smooth('handSway', (idle.handSway || 0) + g('Paramsqh'), dt));
    this.applyValue(coreModel, 'Paramhbx', idle.umbrellaAccentX || 0);
    this.applyValue(coreModel, 'Paramhby', idle.umbrellaAccentY || 0);

    // 6. Cheek Blush & Native Overlay Masks (Param132 Panic, Param135 EyeRoll, Param144-146 Tears, Param149 Blush, Param150 Gloom)
    const targetBlush = Math.min(1.0, Math.max(0.08, expression.blush) + g('ParamCheek'));
    const totalBlush = this.smooth('blush', targetBlush, dt);
    this.applyValue(coreModel, 'ParamCheek', totalBlush);
    this.applyValue(coreModel, 'PARAM_CHEEK', totalBlush);
    this.applyValue(coreModel, 'Param149', Math.min(1.0, (expression.name === 'shy' ? 0.9 : 0) + g('Param149')));

    this.applyValue(coreModel, 'Param150', expression.darkFace || 0);
    this.applyValue(coreModel, 'Param132', Math.min(1.0, Math.max(idle.jitterVal || 0, g('Param132'))));
    this.applyValue(coreModel, 'Param135', expression.name === 'pouty' && (expression.darkFace || 0) > 0.3 ? 0.6 : 0);

    const tearAmount = expression.cryTears || idle.tearLVal || 0;
    this.applyValue(coreModel, 'Param144', tearAmount);
    this.applyValue(coreModel, 'Param145', tearAmount);
    this.applyValue(coreModel, 'Param146', tearAmount);
  }
}
