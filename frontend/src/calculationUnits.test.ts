import { describe, expect, it } from 'vitest';
import { nanocoulombsToCoulombs, kilohertzToHertz } from './calculationUnits';
describe('calculation units',()=>{
  it('converts gate charge and switching frequency',()=>{
    expect(nanocoulombsToCoulombs(20)).toBeCloseTo(2e-8,12);
    expect(kilohertzToHertz(100)).toBe(100000);
  });
});
