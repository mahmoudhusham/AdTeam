// Honest-number building blocks: the SIMULATED badge, "How sure is this?" and KPI tiles.
import type { ReactNode } from 'react';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router-dom';
import { likelyParts, rangeBar, type NumKind } from '../lib/format';
import type { Range } from '../lib/types';
import { cn } from '../lib/utils';
import { Tooltip } from './ui/tooltip';

export function SimBadge({ className }: { className?: string }) {
  const { t } = useTranslation();
  return (
    <Tooltip content={t('sim.badgeHint')}>
      <span
        tabIndex={0}
        data-testid="sim-badge"
        className={cn(
          'inline-flex items-center gap-1 rounded-md border border-warn/40 bg-warn-soft px-2 py-0.5 text-[11px] font-bold tracking-wider text-warn uppercase',
          className,
        )}
      >
        {t('sim.badge')}
      </span>
    </Tooltip>
  );
}

export function HowSure({ className }: { className?: string }) {
  const { t } = useTranslation();
  return (
    <Link
      to="/glossary#simulation"
      className={cn(
        'text-xs font-medium text-accent-ink underline-offset-4 hover:underline',
        className,
      )}
    >
      {t('sim.howSure')}
    </Link>
  );
}

export function RangeBar({ range, label }: { range: Range; label: string }) {
  const b = rangeBar(range);
  return (
    <div role="img" aria-label={label} className="relative mt-3 h-2 rounded-full bg-surface-2">
      <div
        className="absolute inset-y-0 rounded-full bg-accent/35"
        style={{ insetInlineStart: `${b.start}%`, width: `${Math.max(1, b.end - b.start)}%` }}
      />
      <div
        className="absolute -top-1 h-4 w-1 -translate-x-1/2 rounded-full bg-accent rtl:translate-x-1/2"
        style={{ insetInlineStart: `${b.mid}%` }}
      />
    </div>
  );
}

export function KpiTile({
  testId,
  label,
  range,
  kind,
  currency,
}: {
  testId: string;
  label: ReactNode;
  range: Range;
  kind: NumKind;
  currency: string;
}) {
  const { t } = useTranslation();
  const p = likelyParts(range, kind, currency);
  return (
    <div
      data-testid={testId}
      className="flex flex-col rounded-xl border border-border bg-surface p-4"
    >
      <div className="flex items-start justify-between gap-2">
        <span className="text-sm text-muted">{label}</span>
        <SimBadge />
      </div>
      <p className="sr-only">{t('sim.likely', { x: p.likely, low: p.low, high: p.high })}</p>
      <div aria-hidden="true" className="mt-2 flex flex-wrap items-baseline gap-x-2">
        <span className="text-sm text-muted">{t('sim.likelyWord')}</span>
        <span className="text-2xl font-semibold text-text tabular-nums">{p.likely}</span>
      </div>
      <p aria-hidden="true" className="text-xs text-muted tabular-nums">
        {t('sim.couldBe', { low: p.low, high: p.high })}
      </p>
      <RangeBar
        range={range}
        label={t('sim.rangeLabel', { low: p.low, high: p.high, x: p.likely })}
      />
    </div>
  );
}
