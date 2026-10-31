import { describe, expect, it } from 'vitest';
import {
  addChip,
  defaultProduct,
  flightDays,
  normalizeProduct,
  notSureDefaults,
  validateProduct,
} from './wizard';

describe('defaults', () => {
  it('starts with English and a launch goal', () => {
    const p = defaultProduct();
    expect(p.languages).toEqual(['en']);
    expect(p.objective).toBe('launch');
    expect(p.price).toBeNull();
  });
  it('"I\'m not sure" picks launch, 5000 USD, +7 → +36 days (30 days, inclusive)', () => {
    const d = notSureDefaults(new Date(2026, 9, 31));
    expect(d.objective).toBe('launch');
    expect(d.budget).toEqual({ amount: 5000, currency: 'USD' });
    expect(d.flight).toEqual({ start: '2026-11-07', end: '2026-12-06' });
  });
  it('fills missing draft fields', () => {
    const p = normalizeProduct({ name: 'GlowBrew', objective: 'bogus' as never });
    expect(p.name).toBe('GlowBrew');
    expect(p.objective).toBe('launch');
    expect(p.must_say).toEqual([]);
    expect(p.budget.currency).toBe('USD');
  });
});

describe('validateProduct', () => {
  it('lists every missing required field with its step', () => {
    const issues = validateProduct(defaultProduct());
    expect(issues.map((i) => i.field)).toEqual(['name', 'one_liner', 'budget', 'start', 'end']);
    expect(issues.find((i) => i.field === 'budget')?.step).toBe('goal');
  });
  it('passes a complete product', () => {
    const p = {
      ...defaultProduct(),
      name: 'GlowBrew',
      one_liner: 'Café-quality cold brew at home',
      ...notSureDefaults(new Date(2026, 9, 31)),
    };
    expect(validateProduct(p)).toEqual([]);
    expect(flightDays(p)).toBe(30);
  });
  it('rejects an end date before the start and bad links', () => {
    const p = {
      ...defaultProduct(),
      name: 'x',
      one_liner: 'y',
      budget: { amount: 100, currency: 'USD' },
      flight: { start: '2026-12-10', end: '2026-12-01' },
      landing_url: 'glowbrew',
    };
    expect(validateProduct(p).map((i) => i.field)).toEqual(['landing_url', 'endBeforeStart']);
  });
});

describe('addChip', () => {
  it('trims and ignores duplicates', () => {
    expect(addChip(['Austin'], '  New York ')).toEqual(['Austin', 'New York']);
    expect(addChip(['Austin'], 'austin')).toEqual(['Austin']);
    expect(addChip(['Austin'], '   ')).toEqual(['Austin']);
  });
});
