// Pure helpers for the campaign workspace tabs (testable without React).
import type { AdVariant, CheckStatus, Compliance, ComplianceTicks, PlatformCopy } from './types';

export interface ComplianceItem {
  id: string;
  check: string;
  status: CheckStatus;
  detail: string;
  fix: string;
  where: string;
  needsHuman: boolean;
  source: 'check' | 'review';
}

/** Every rule check plus the reviewer's flags (ids r01, r02… in order), like the backend. */
export function complianceItems(c: Compliance | undefined): ComplianceItem[] {
  if (!c) return [];
  const checks: ComplianceItem[] = (c.checks ?? []).map((x) => ({
    id: x.id,
    check: x.check,
    status: x.status,
    detail: x.detail ?? '',
    fix: x.fix ?? '',
    where: x.where ?? '',
    needsHuman: Boolean(x.needs_human),
    source: 'check',
  }));
  const flags: ComplianceItem[] = (c.review?.flags ?? []).map((f, i) => ({
    id: `r${String(i + 1).padStart(2, '0')}`,
    check: f.issue,
    status: f.severity,
    detail: f.issue,
    fix: f.fix ?? '',
    where: f.where ?? '',
    needsHuman: true,
    source: 'review',
  }));
  return [...checks, ...flags];
}

export function pendingItems(
  items: ComplianceItem[],
  ticks: ComplianceTicks | undefined,
): ComplianceItem[] {
  return items.filter((i) => i.needsHuman && !ticks?.[i.id]?.ticked);
}

/** "pr_kit.headline" → "pr_kit-headline" for testids. */
export function textKeyId(key: string): string {
  return key.replace(/\./g, '-');
}

/** Replace raw platform ids ("meta", "google_search") with display names, whole words only. */
export function withPlatformNames(text: string, names: Record<string, string>): string {
  let out = text;
  for (const [id, name] of Object.entries(names)) {
    if (id.length < 3) continue; // "x" is too common a word to replace safely
    const re = new RegExp(
      `(^|[^\\p{L}\\p{N}_])${id.replace(/[_]/g, '[_ ]')}(?=$|[^\\p{L}\\p{N}_])`,
      'giu',
    );
    out = out.replace(re, (_m, pre: string) => `${pre}${name}`);
  }
  return out;
}

/** Guard against a malformed variant (e.g. a string) so one bad item can't break the screen. */
export function normalizeVariant(v: unknown): AdVariant {
  if (v && typeof v === 'object') {
    const o = v as Partial<AdVariant>;
    return {
      hook: String(o.hook ?? ''),
      headline: String(o.headline ?? ''),
      primary_text: String(o.primary_text ?? ''),
      cta: String(o.cta ?? ''),
    };
  }
  return { hook: '', headline: '', primary_text: String(v ?? ''), cta: '' };
}

/** Plain text of every ad, for "Copy all ad copy". */
export function buildAllCopyText(
  copy: Record<string, PlatformCopy> | undefined,
  platformName: (id: string) => string,
  labels: {
    version: (n: number) => string;
    hook: string;
    headline: string;
    text: string;
    cta: string;
    hashtags: string;
  },
): string {
  if (!copy) return '';
  const blocks: string[] = [];
  for (const [id, pc] of Object.entries(copy)) {
    const lines = [`== ${platformName(id)} ==`];
    (pc.variants ?? []).map(normalizeVariant).forEach((v: AdVariant, i: number) => {
      lines.push(
        '',
        labels.version(i + 1),
        `${labels.hook}: ${v.hook}`,
        `${labels.headline}: ${v.headline}`,
        `${labels.text}: ${v.primary_text}`,
        `${labels.cta}: ${v.cta}`,
      );
    });
    if (pc.hashtags?.length)
      lines.push(
        '',
        `${labels.hashtags}: ${pc.hashtags.map((h) => (h.startsWith('#') ? h : `#${h}`)).join(' ')}`,
      );
    blocks.push(lines.join('\n'));
  }
  return blocks.join('\n\n');
}

/** Archetypes are described types of partner, not real named people or outlets. */
export function isArchetype(name: string): boolean {
  return /archetype/i.test(name);
}

export function asList(v: unknown): string[] {
  if (Array.isArray(v)) return v.map(String).filter(Boolean);
  if (typeof v === 'string' && v.trim()) return [v];
  return [];
}

/** Date of campaign day N (1-based) given the flight start (yyyy-mm-dd). */
export function dayDate(start: string, day: number): Date | null {
  if (!start) return null;
  const d = new Date(`${start}T00:00:00`);
  if (Number.isNaN(d.getTime())) return null;
  d.setDate(d.getDate() + Math.max(0, day - 1));
  return d;
}

/** Rows for the fan chart: cumulative conversions with a p10–p90 band. */
export function fanRows(
  daily:
    { day: number[]; cumulative_conversions: Record<'p10' | 'p50' | 'p90', number[]> } | undefined,
) {
  if (!daily?.day?.length) return [];
  const c = daily.cumulative_conversions;
  return daily.day.map((day, i) => ({
    day,
    p50: c.p50[i] ?? 0,
    band: [c.p10[i] ?? 0, c.p90[i] ?? 0] as [number, number],
  }));
}

/** Set one share to ``value`` and spread the rest over the others in proportion. */
export function rebalance(
  shares: Record<string, number>,
  id: string,
  value: number,
): Record<string, number> {
  const others = Object.keys(shares).filter((k) => k !== id);
  const v = Math.min(Math.max(value, 0), 1);
  if (!others.length) return { [id]: 1 };
  const rest = others.reduce((a, k) => a + shares[k], 0);
  const out: Record<string, number> = { [id]: v };
  for (const k of others) out[k] = rest > 0 ? (shares[k] / rest) * (1 - v) : (1 - v) / others.length;
  return out;
}
