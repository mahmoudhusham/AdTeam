import { describe, expect, it } from 'vitest';
import { calScale, gapWords, learningRef, missingColumns } from './learning';

const t = (k: string, o?: Record<string, unknown>) => `${k}:${o?.n ?? ''}`;

describe('learningRef', () => {
  it('accepts plain strings and structured items', () => {
    expect(learningRef('Use hooks')).toEqual({ statement: 'Use hooks', why: '' });
    const r = learningRef({ ref: 'L1', statement: 'A', why: 'fits', status: 'validated' });
    expect(r.ref).toBe('L1');
    expect(r.why).toBe('fits');
  });
});

describe('calScale', () => {
  it('keeps the real value and the range on one 0-100 scale', () => {
    const s = calScale({ real: 0.02, sim: { p10: 0.01, p50: 0.012, p90: 0.015 } });
    expect(s.real).toBeGreaterThan(s.hi);
    expect(s.lo).toBeLessThan(s.mid);
    expect(s.mid).toBeLessThan(s.hi);
    for (const v of Object.values(s)) {
      expect(v).toBeGreaterThanOrEqual(0);
      expect(v).toBeLessThanOrEqual(100);
    }
  });
});

describe('gapWords', () => {
  it('words the gap in a direction', () => {
    expect(gapWords(24.4, t)).toBe('real.gapHigher:24');
    expect(gapWords(-8, t)).toBe('real.gapLower:8');
    expect(gapWords(0.2, t)).toContain('gapSame');
    expect(gapWords(null, t)).toBe('');
  });
});

describe('missingColumns', () => {
  it('lists required columns that have no match', () => {
    expect(missingColumns({ platform: 'Network', spend: null, impressions: 'Impr', clicks: null })).toEqual([
      'spend',
      'clicks',
    ]);
  });
});
