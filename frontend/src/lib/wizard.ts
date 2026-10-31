// New-campaign wizard: defaults, normalisation of drafts and validation.
import type { Product } from './types';

export type Objective = Product['objective'];
export const OBJECTIVES: Objective[] = ['awareness', 'consideration', 'conversion', 'launch'];
export const CURRENCIES = ['USD', 'EUR', 'GBP', 'SAR', 'AED', 'EGP', 'INR', 'CAD', 'AUD', 'JPY'];
export const BUDGET_MIN = 100;
export const BUDGET_MAX = 100000;
export const WIZARD_STEPS = ['product', 'audience', 'goal', 'brand', 'review'] as const;
export type WizardStep = (typeof WIZARD_STEPS)[number];

export function defaultProduct(): Product {
  return {
    name: '',
    one_liner: '',
    description: '',
    category: '',
    price: null,
    target_markets: [],
    languages: ['en'],
    objective: 'launch',
    budget: { amount: 0, currency: 'USD' },
    flight: { start: '', end: '' },
    brand_voice: '',
    must_say: [],
    must_not_say: [],
    competitors: [],
    landing_url: '',
    constraints: [],
    who_buys: '',
    regulated: false,
    assets: { logo: '', product_images: [], product_videos: [] },
  };
}

const strList = (v: unknown): string[] =>
  Array.isArray(v) ? v.filter((x): x is string => typeof x === 'string') : [];

/** Fill any missing fields of a draft coming back from the API. */
export function normalizeProduct(raw: Partial<Product> | null | undefined): Product {
  const d = defaultProduct();
  const p = (raw ?? {}) as Partial<Product>;
  return {
    ...d,
    ...p,
    name: p.name ?? '',
    one_liner: p.one_liner ?? '',
    description: p.description ?? '',
    category: p.category ?? '',
    price: p.price ?? null,
    target_markets: Array.isArray(p.target_markets)
      ? p.target_markets.map((m) => ({ country: m.country ?? '', cities: strList(m.cities) }))
      : [],
    languages: p.languages && p.languages.length ? strList(p.languages) : ['en'],
    objective: OBJECTIVES.includes(p.objective as Objective)
      ? (p.objective as Objective)
      : 'launch',
    budget: { amount: p.budget?.amount ?? 0, currency: p.budget?.currency || 'USD' },
    flight: { start: p.flight?.start ?? '', end: p.flight?.end ?? '' },
    must_say: strList(p.must_say),
    must_not_say: strList(p.must_not_say),
    competitors: strList(p.competitors),
    constraints: strList(p.constraints),
    who_buys: p.who_buys ?? '',
    regulated: Boolean(p.regulated),
    landing_url: p.landing_url ?? '',
    brand_voice: p.brand_voice ?? '',
  };
}

/** yyyy-mm-dd in local time. */
export function isoDate(d: Date): string {
  const p = (n: number) => String(n).padStart(2, '0');
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}`;
}

export function addDays(d: Date, n: number): Date {
  const x = new Date(d);
  x.setDate(x.getDate() + n);
  return x;
}

/** "I'm not sure": sensible defaults the user can change later. */
export function notSureDefaults(
  today: Date = new Date(),
): Pick<Product, 'objective' | 'budget' | 'flight'> {
  return {
    objective: 'launch',
    budget: { amount: 5000, currency: 'USD' },
    flight: { start: isoDate(addDays(today, 7)), end: isoDate(addDays(today, 36)) },
  };
}

export type IssueKey =
  'name' | 'one_liner' | 'budget' | 'start' | 'end' | 'endBeforeStart' | 'landing_url';

export interface Issue {
  field: IssueKey;
  step: WizardStep;
}

export function validateProduct(p: Product): Issue[] {
  const out: Issue[] = [];
  if (!p.name.trim()) out.push({ field: 'name', step: 'product' });
  if (!p.one_liner.trim()) out.push({ field: 'one_liner', step: 'product' });
  if (p.landing_url.trim() && !/^https?:\/\/\S+\.\S+/i.test(p.landing_url.trim()))
    out.push({ field: 'landing_url', step: 'product' });
  if (!(p.budget.amount > 0)) out.push({ field: 'budget', step: 'goal' });
  if (!p.flight.start) out.push({ field: 'start', step: 'goal' });
  if (!p.flight.end) out.push({ field: 'end', step: 'goal' });
  if (p.flight.start && p.flight.end && p.flight.end <= p.flight.start)
    out.push({ field: 'endBeforeStart', step: 'goal' });
  return out;
}

export function issuesForStep(issues: Issue[], step: WizardStep): Issue[] {
  return issues.filter((i) => i.step === step);
}

/** Add a chip value: trimmed, non-empty, no case-insensitive duplicates. */
export function addChip(list: string[], value: string): string[] {
  const v = value.trim();
  if (!v || list.some((x) => x.toLowerCase() === v.toLowerCase())) return list;
  return [...list, v];
}

export function flightDays(p: Product): number | null {
  if (!p.flight.start || !p.flight.end) return null;
  const ms = new Date(p.flight.end).getTime() - new Date(p.flight.start).getTime();
  return Number.isFinite(ms) ? Math.round(ms / 86400000) + 1 : null;
}
