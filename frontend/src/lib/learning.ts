// Pure helpers for the learning-loop screens (kept free of React so they can be unit-tested).
import type { Tone } from '../components/ui/badge';
import type { CalCheck, LearningRef, LearningStatus } from './types';

export const STATUS_TONE: Record<LearningStatus, Tone> = {
  hypothesis: 'warn',
  validated: 'ok',
  refuted: 'danger',
  retired: 'neutral',
};

/** Applied/rejected entries arrive as structured objects (P5) or plain strings (older campaigns). */
export function learningRef(x: unknown): LearningRef {
  if (typeof x === 'string') return { statement: x, why: '' };
  if (x && typeof x === 'object') {
    const o = x as Record<string, unknown>;
    return {
      ref: o.ref ? String(o.ref) : undefined,
      id: o.id ? String(o.id) : undefined,
      statement: String(o.statement ?? o.learning ?? o.text ?? o.id ?? ''),
      why: String(o.why ?? o.reason ?? ''),
      status: o.status as LearningStatus | undefined,
    };
  }
  return { statement: String(x ?? ''), why: '' };
}

/** Position (0..100) of the sim range and the real value on one shared scale. */
export function calScale(c: Pick<CalCheck, 'real' | 'sim'>): {
  lo: number;
  mid: number;
  hi: number;
  real: number;
} {
  const min = Math.min(c.sim.p10, c.real) * 0.9;
  const max = Math.max(c.sim.p90, c.real) * 1.1 || 1;
  const span = max - min || 1;
  const pos = (v: number) => Math.min(100, Math.max(0, ((v - min) / span) * 100));
  return { lo: pos(c.sim.p10), mid: pos(c.sim.p50), hi: pos(c.sim.p90), real: pos(c.real) };
}

/** "12% higher" / "8% lower" for the gap between the real number and the likely value. */
export function gapWords(
  errorPct: number | null,
  t: (k: string, o?: Record<string, unknown>) => string,
): string {
  if (errorPct == null || !Number.isFinite(errorPct)) return '';
  const n = Math.round(Math.abs(errorPct));
  if (n === 0) return t('real.gapSame');
  return t(errorPct > 0 ? 'real.gapHigher' : 'real.gapLower', { n });
}

/** Required columns of the results file, in the order the mapping screen shows them. */
export const RESULT_COLUMNS = [
  'date',
  'platform',
  'campaign',
  'ad_set',
  'ad',
  'spend',
  'impressions',
  'clicks',
  'conversions',
  'revenue',
] as const;
export const REQUIRED_COLUMNS = ['platform', 'spend', 'impressions', 'clicks'] as const;

export function missingColumns(mapping: Record<string, string | null>): string[] {
  return REQUIRED_COLUMNS.filter((c) => !mapping[c]);
}
