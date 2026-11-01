// Plain-language number formatting. Mirrors adteam/sim/summary.py so the GUI and the
// reports phrase simulated numbers the same way: "likely X (could be Y–Z)".
import type { Estimate, Range } from './types';

export type NumKind = 'count' | 'money' | 'ratio' | 'pct';

/** Minimal translate signature so helpers stay testable without React. */
export type Translate = (key: string, opts?: Record<string, unknown>) => string;

export const METRIC_KINDS: Record<string, NumKind> = {
  cpa: 'money',
  spend: 'money',
  revenue: 'money',
  roas: 'ratio',
  ctr: 'pct',
  cvr: 'pct',
  cpm: 'money',
  frequency: 'ratio',
};

function group(x: number, digits: number): string {
  return x.toLocaleString('en-US', {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  });
}

export function fmtMoney(x: number, currency = 'USD'): string {
  const digits = Math.abs(x) < 100 ? 2 : 0;
  return `${group(x, digits)} ${currency}`;
}

export function fmtNum(x: number, kind: NumKind = 'count', currency = 'USD'): string {
  if (!Number.isFinite(x)) return '–';
  if (kind === 'money') return fmtMoney(x, currency);
  if (kind === 'ratio') return `${x.toFixed(2)}x`;
  if (kind === 'pct') return `${(x * 100).toFixed(2)}%`;
  const a = Math.abs(x);
  if (a >= 1_000_000) return `${(x / 1_000_000).toFixed(1)}M`;
  if (a >= 10_000) return `${Math.round(x / 1000)}K`;
  if (a >= 10) return group(x, 0);
  return x.toFixed(1);
}

export interface LikelyParts {
  likely: string;
  low: string;
  high: string;
}

export function likelyParts(r: Range, kind: NumKind = 'count', currency = 'USD'): LikelyParts {
  return {
    likely: fmtNum(r.p50, kind, currency),
    low: fmtNum(r.p10, kind, currency),
    high: fmtNum(r.p90, kind, currency),
  };
}

/** "likely 1,200 (could be 700–1,900)" using the sim.likely template. */
export function likelyText(
  t: Translate,
  r: Range,
  kind: NumKind = 'count',
  currency = 'USD',
): string {
  const p = likelyParts(r, kind, currency);
  return t('sim.likely', { x: p.likely, low: p.low, high: p.high });
}

/** Position of p10/p50/p90 on a 0..100 scale for the range bar. */
export function rangeBar(r: Range): { start: number; mid: number; end: number } {
  const max = Math.max(r.p90, r.p50, r.p10, 0) * 1.15 || 1;
  const pct = (v: number) => Math.min(100, Math.max(0, (v / max) * 100));
  return { start: pct(r.p10), mid: pct(r.p50), end: pct(r.p90) };
}

/** "About 12 minutes (could be 8–20)" or hours for long runs. */
export function estimateText(t: Translate, e: Pick<Estimate, 'minutes' | 'low' | 'high'>): string {
  if (e.high < 1) return t('time.underMinute');
  if (e.high >= 90) {
    const h = (m: number) => (Math.round((m / 60) * 10) / 10).toString();
    return t('time.estimateHours', { n: h(e.minutes), low: h(e.low), high: h(e.high) });
  }
  const m = (v: number) => Math.max(1, Math.round(v)).toString();
  return t('time.estimateMinutes', { n: m(e.minutes), low: m(e.low), high: m(e.high) });
}

/** "About 3 minutes left" style; minutes may be fractional. */
export function minutesLeftText(t: Translate, minutes: number): string {
  if (minutes < 1) return t('time.leftUnderMinute');
  if (minutes >= 90)
    return t('time.leftHours', { n: (Math.round((minutes / 60) * 10) / 10).toString() });
  return t('time.leftMinutes', { count: Math.round(minutes) });
}

/**
 * Remaining minutes. Early on, trust the estimate; once there is real progress, project
 * from the observed pace (blended so the number doesn't jump around).
 */
export function timeLeftMinutes(
  estimateMinutes: number,
  elapsedMinutes: number,
  progress: number,
): number {
  const p = Math.min(1, Math.max(0, progress));
  if (p >= 1) return 0;
  const fromEstimate = Math.max(0, estimateMinutes - elapsedMinutes);
  if (p < 0.05 || elapsedMinutes <= 0)
    return Math.max(fromEstimate, estimateMinutes * (1 - p) * 0.5);
  const fromPace = (elapsedMinutes / p) * (1 - p);
  const w = Math.min(1, p * 2); // trust the pace more as we go
  return Math.max(0, w * fromPace + (1 - w) * Math.max(fromEstimate, estimateMinutes * (1 - p)));
}

export function fmtGB(bytes: number): string {
  return `${(bytes / 1e9).toFixed(bytes >= 1e10 ? 0 : 1)} GB`;
}

/** Seconds left for a download, or null if not enough data yet. */
export function downloadEtaSeconds(
  completed: number,
  total: number,
  startedAtMs: number,
  nowMs: number,
  startCompleted = 0,
): number | null {
  const elapsed = (nowMs - startedAtMs) / 1000;
  const done = completed - startCompleted;
  if (!total || elapsed < 2 || done <= 0) return null;
  const rate = done / elapsed;
  return Math.max(0, (total - completed) / rate);
}

export function fmtDate(ts: number | string): string {
  const d = typeof ts === 'number' ? new Date(ts * 1000) : new Date(ts);
  if (Number.isNaN(d.getTime())) return '';
  return d.toLocaleDateString(undefined, { day: 'numeric', month: 'short', year: 'numeric' });
}

export function percent(share: number): string {
  const v = share <= 1 ? share * 100 : share;
  return `${Math.round(v)}%`;
}

/** Display name for a platform id ("google_search" → "Google Search"). */
export function platformName(t: Translate, id: string, known: Record<string, string>): string {
  return id in known ? t(`platforms.${id}`) : humanize(id);
}

/** Turn an id such as "media_planner" into "Media planner". */
export function humanize(id: string): string {
  const s = id.replace(/[_-]+/g, ' ').trim();
  return s ? s[0].toUpperCase() + s.slice(1) : s;
}
