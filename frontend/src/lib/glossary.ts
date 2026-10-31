/** Glossary entries (text in locales/en.json under glossary.terms). */
export const GLOSSARY_TERMS = [
  'cpm',
  'ctr',
  'cpa',
  'roas',
  'frequency',
  'reach',
  'flight',
  'impressions',
  'conversion',
  'hook',
  'cta',
  'benchmark',
  'fatigue',
  'utm',
] as const;

export type TermId = (typeof GLOSSARY_TERMS)[number] | 'simulation';
