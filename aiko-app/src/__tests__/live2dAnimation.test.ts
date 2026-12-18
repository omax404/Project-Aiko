import { describe, expect, it } from 'vitest';
import { DEFAULT_EXPRESSION_PRESET, ExpressionBlender } from '../animation/expressionBlender';
import { GestureController } from '../animation/gestureController';
import { IdleLayer } from '../animation/idleLayer';
import { ParamBinder } from '../animation/paramBinder';

describe('Vivian Live2D 6-layer animation engine', () => {
  it('supports interactive gestures with force override while honoring cooldowns otherwise', () => {
    const gc = new GestureController();
    expect(gc.playGesture('greet')).toBe(true);
    expect(gc.playGesture('greet')).toBe(false);
    expect(gc.playGesture('headpat', { force: true })).toBe(true);
    const frame = gc.update(0.4);
    expect(frame.ParamEyeLOpen).toBeLessThan(0);
    expect(frame.Param149).toBeGreaterThan(0);

    expect(gc.playGesture('wink', { force: true })).toBe(true);
    const winkFrame = gc.update(0.5);
    expect(winkFrame.ParamEyeROpen).toBeLessThan(-0.5);
    expect(winkFrame.ParamEyeRSmile).toBeGreaterThan(0.5);

    expect(gc.playGesture('curiousTilt', { force: true })).toBe(true);
    const tiltFrame = gc.update(0.75);
    expect(tiltFrame.ParamAngleZ).toBeGreaterThan(8);
  });

  it('produces smooth bounded idle motion, umbrella hand sway, and expression blending', () => {
    const idle = new IdleLayer();
    const out = idle.update(0.016, 3.0, 1.0, 0.2, 0.1, 0.8, 0.4);
    expect(out.breathOffset).toBeGreaterThanOrEqual(0);
    expect(out.breathOffset).toBeLessThanOrEqual(1);
    expect(Math.abs(out.handSway)).toBeGreaterThanOrEqual(0);
    expect(typeof out.idleSmileMicro).toBe('number');

    const blender = new ExpressionBlender();
    blender.setExpression('shy', 0.9, 200);
    const mid = blender.update(0.25);
    expect(mid.name).toBe('shy');
    expect(mid.blush).toBeGreaterThan(DEFAULT_EXPRESSION_PRESET.blush);
  });

  it('binds physics drivers and 5-vowel blendshapes without driving Param148 or leg toggles', () => {
    const paramIds = [
      'ParamAngleX',
      'ParamAngleY',
      'ParamAngleZ',
      'ParamEyeLOpen',
      'ParamEyeROpen',
      'ParamEyeLSmile',
      'ParamEyeRSmile',
      'ParamEyeBallX',
      'ParamEyeBallY',
      'ParamBrowLY',
      'ParamBrowRY',
      'ParamMouthForm',
      'ParamMouthOpenY',
      'ParamBreath',
      'Paramsqh',
      'Paramqq',
      'ParamA',
      'ParamO',
      'Param148',
      'Paramtj1',
    ];
    const written: Record<string, number> = {};
    const mockCore = {
      getParameterIndex: (id: string) => paramIds.indexOf(id),
      getParameterMinimumValue: (i: number) => (paramIds[i]?.includes('Angle') ? -30 : 0),
      getParameterMaximumValue: (i: number) => (paramIds[i]?.includes('Angle') ? 30 : 1.5),
      getParameterDefaultValue: () => 0,
      setParameterValueById: (id: string, val: number) => {
        written[id] = val;
      },
    };

    const binder = new ParamBinder(mockCore);
    const idleLayer = new IdleLayer();
    for (let i = 0; i < 12; i++) {
      const idle = idleLayer.update(0.016, 3.0, 1.0, 0.2, 0.1, 0.7, 0.6);
      binder.bind(
        mockCore,
        DEFAULT_EXPRESSION_PRESET,
        idle,
        { x: 0.4, y: 0.2 },
        { Paramsqh: 0.5 },
        true,
        0.7,
        0.016,
        0.2,
        { a: 1.0, i: 0, u: 0, e: 0, o: 0.2 },
      );
    }

    expect(written.ParamA).toBeGreaterThan(0.1);
    expect(written.Paramsqh).toBeDefined();
    expect(written.Paramqq).toBeDefined();
    expect(written.Param148).toBeUndefined();
    expect(written.Paramtj1).toBeUndefined();
  });
});
