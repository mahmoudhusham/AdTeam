import { describe, expect, it } from 'vitest';
import { plainT } from '../i18n';
import {
  downloadEtaSeconds,
  estimateText,
  fmtMoney,
  fmtNum,
  likelyText,
  minutesLeftText,
  percent,
  rangeBar,
  timeLeftMinutes,
} from './format';

describe('fmtNum', () => {
  it('formats counts like the backend', () => {
    expect(fmtNum(1234)).toBe('1,234');
    expect(fmtNum(45210)).toBe('45K');
    expect(fmtNum(2_340_000)).toBe('2.3M');
    expect(fmtNum(4.26)).toBe('4.3');
  });
  it('formats money, ratios and percentages', () => {
    expect(fmtMoney(12.5, 'USD')).toBe('12.50 USD');
    expect(fmtMoney(8000, 'EUR')).toBe('8,000 EUR');
    expect(fmtNum(2.345, 'ratio')).toBe('2.35x');
    expect(fmtNum(0.0123, 'pct')).toBe('1.23%');
  });
});

describe('likelyText', () => {
  it('says "likely X (could be Y–Z)"', () => {
    expect(likelyText(plainT, { p10: 700, p50: 1200, p90: 1900 })).toBe(
      'likely 1,200 (could be 700–1,900)',
    );
  });
  it('handles money', () => {
    expect(likelyText(plainT, { p10: 18, p50: 24.5, p90: 41 }, 'money', 'USD')).toBe(
      'likely 24.50 USD (could be 18.00 USD–41.00 USD)',
    );
  });
});

describe('rangeBar', () => {
  it('keeps positions ordered within 0..100', () => {
    const b = rangeBar({ p10: 10, p50: 20, p90: 40 });
    expect(b.start).toBeLessThan(b.mid);
    expect(b.mid).toBeLessThan(b.end);
    expect(b.end).toBeLessThanOrEqual(100);
  });
});

describe('time estimates', () => {
  it('phrases run time with a range', () => {
    expect(estimateText(plainT, { minutes: 12.2, low: 8, high: 20.4 })).toBe(
      'About 12 minutes (could be 8–20)',
    );
    expect(estimateText(plainT, { minutes: 150, low: 90, high: 240 })).toBe(
      'About 2.5 hours (could be 1.5–4)',
    );
    expect(estimateText(plainT, { minutes: 0.2, low: 0.1, high: 0.5 })).toBe('Less than a minute');
  });
  it('projects time left from pace once progress is real', () => {
    expect(timeLeftMinutes(30, 0, 0)).toBe(30);
    expect(timeLeftMinutes(30, 10, 1)).toBe(0);
    const left = timeLeftMinutes(30, 20, 0.5);
    expect(left).toBeGreaterThan(10);
    expect(left).toBeLessThan(25);
  });
  it('pluralises minutes left', () => {
    expect(minutesLeftText(plainT, 1)).toBe('About 1 minute left');
    expect(minutesLeftText(plainT, 7.4)).toBe('About 7 minutes left');
    expect(minutesLeftText(plainT, 0.3)).toBe('Almost done');
  });
  it('estimates download time', () => {
    expect(downloadEtaSeconds(0, 100, 0, 1000)).toBeNull();
    expect(downloadEtaSeconds(50, 100, 0, 10_000)).toBeCloseTo(10);
  });
});

describe('percent', () => {
  it('accepts fractions or percentages', () => {
    expect(percent(0.456)).toBe('46%');
    expect(percent(30)).toBe('30%');
  });
});
