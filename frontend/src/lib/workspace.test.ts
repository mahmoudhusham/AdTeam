import { describe, expect, it } from 'vitest';
import type { Compliance, PlatformCopy } from './types';
import {
  rebalance,
  buildAllCopyText,
  complianceItems,
  dayDate,
  fanRows,
  isArchetype,
  pendingItems,
  textKeyId,
  withPlatformNames,
} from './workspace';

const compliance: Compliance = {
  checks: [
    {
      id: 'c1',
      check: 'Must-say phrases present',
      status: 'pass',
      detail: '',
      fix: '',
      where: 'ads',
      platform: null,
      needs_human: false,
    },
    {
      id: 'c2',
      check: 'Health claim',
      status: 'warn',
      detail: 'Mentions caffeine',
      fix: 'Remove it',
      where: 'meta 1',
      platform: 'meta',
      needs_human: true,
    },
  ],
  review: {
    flags: [
      { where: 'PR', issue: 'Unsourced statistic', severity: 'block', fix: 'Add a source' },
      { where: 'Email', issue: 'Superlative', severity: 'warn', fix: 'Soften' },
    ],
    brand_voice_ok: true,
    summary: '',
    rationale: '',
  },
};

describe('compliance ticks', () => {
  it('numbers review flags r01, r02… after the checks', () => {
    expect(complianceItems(compliance).map((i) => i.id)).toEqual(['c1', 'c2', 'r01', 'r02']);
  });
  it('counts items that still need a human tick', () => {
    const items = complianceItems(compliance);
    expect(pendingItems(items, {}).map((i) => i.id)).toEqual(['c2', 'r01', 'r02']);
    expect(
      pendingItems(items, { c2: { ticked: true }, r01: { ticked: true } }).map((i) => i.id),
    ).toEqual(['r02']);
    expect(pendingItems([], undefined)).toEqual([]);
  });
});

describe('copy all ad copy', () => {
  it('builds plain text for every platform and version', () => {
    const copy: Record<string, PlatformCopy> = {
      meta: {
        platform: 'meta',
        format: 'feed image',
        variants: [{ hook: 'Hook A', headline: 'Head A', primary_text: 'Body A', cta: 'Shop now' }],
        video_script: '',
        hashtags: ['GlowBrew'],
        rationale: '',
      },
    };
    const text = buildAllCopyText(copy, (id) => (id === 'meta' ? 'Meta' : id), {
      version: (n) => `Version ${n}`,
      hook: 'Hook',
      headline: 'Headline',
      text: 'Main text',
      cta: 'Button',
      hashtags: 'Hashtags',
    });
    expect(text).toBe(
      '== Meta ==\n\nVersion 1\nHook: Hook A\nHeadline: Head A\nMain text: Body A\nButton: Shop now\n\nHashtags: #GlowBrew',
    );
  });
});

describe('small helpers', () => {
  it('replaces raw platform ids with names, whole words only', () => {
    const names = {
      meta: 'Meta (Facebook & Instagram)',
      tiktok: 'TikTok',
      google_search: 'Google Search',
    };
    expect(withPlatformNames('Written natively for meta and TIKTOK; metadata stays.', names)).toBe(
      'Written natively for Meta (Facebook & Instagram) and TikTok; metadata stays.',
    );
    expect(withPlatformNames('Use google_search too', names)).toBe('Use Google Search too');
  });
  it('makes testid-safe keys and spots archetypes', () => {
    expect(textKeyId('partners.0.outreach_draft')).toBe('partners-0-outreach_draft');
    expect(isArchetype('Mid-tier coffee creator (archetype)')).toBe(true);
    expect(isArchetype('Daily Grind Magazine')).toBe(false);
  });
  it('turns campaign days into dates and fan rows', () => {
    expect(dayDate('2026-11-16', 1)?.getDate()).toBe(16);
    expect(dayDate('2026-11-16', 16)?.getMonth()).toBe(11);
    expect(
      fanRows({ day: [1, 2], cumulative_conversions: { p10: [1, 2], p50: [2, 4], p90: [3, 6] } }),
    ).toEqual([
      { day: 1, p50: 2, band: [1, 3] },
      { day: 2, p50: 4, band: [2, 6] },
    ]);
  });
});

describe('rebalance', () => {
  it('keeps shares adding up to 1 and spreads the rest in proportion', () => {
    const out = rebalance({ a: 0.5, b: 0.3, c: 0.2 }, 'a', 0.8);
    expect(out.a).toBeCloseTo(0.8);
    expect(out.b + out.c).toBeCloseTo(0.2);
    expect(out.b / out.c).toBeCloseTo(1.5);
  });
  it('handles a lone channel and an all-zero rest', () => {
    expect(rebalance({ a: 0.4 }, 'a', 0.2)).toEqual({ a: 1 });
    const out = rebalance({ a: 1, b: 0, c: 0 }, 'a', 0.5);
    expect(out.b).toBeCloseTo(0.25);
  });
});
