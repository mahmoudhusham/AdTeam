// Results (simulated): KPI tiles, a fan chart of cumulative sales, channel comparison and
// what moves the result most. What-if sliders arrive in a later version.
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import {
  Area,
  CartesianGrid,
  ComposedChart,
  Line,
  ResponsiveContainer,
  Tooltip as ChartTooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { Section } from '../../components/Section';
import { HowSure, KpiTile, SimBadge } from '../../components/Sim';
import { Term } from '../../components/Term';
import { EmptyState } from '../../components/ui/misc';
import { plainT } from '../../i18n';
import type { TermId } from '../../lib/glossary';
import { fmtMoney, fmtNum, METRIC_KINDS, platformName } from '../../lib/format';
import type { Artifacts, CampaignDetail, Range, SimSummary } from '../../lib/types';
import { normalizeProduct } from '../../lib/wizard';
import { fanRows } from '../../lib/workspace';
import en from '../../locales/en.json';
import { CreativeSection, EarnedSection, OptimizationSection } from './ResultsExtras';
import { WhatIf } from './WhatIf';

const KPIS: {
  metric: 'conversions' | 'reach' | 'impressions' | 'clicks' | 'cpa' | 'roas';
  term?: TermId;
}[] = [
  { metric: 'conversions', term: 'conversion' },
  { metric: 'reach', term: 'reach' },
  { metric: 'impressions', term: 'impressions' },
  { metric: 'clicks', term: 'ctr' },
  { metric: 'cpa', term: 'cpa' },
  { metric: 'roas', term: 'roas' },
];

export function ResultsTab({ campaign, arts }: { campaign: CampaignDetail; arts: Artifacts }) {
  const { t } = useTranslation();
  const saved = arts.simulation;
  const [override, setOverride] = useState<SimSummary | null>(null);
  const sim = override ?? saved;
  const product = normalizeProduct(campaign.product);
  if (!saved || !sim) return <EmptyState title={t('overview.noResults')} />;
  const cur = sim.meta?.currency || product.budget.currency;
  const tiles = KPIS.filter((k) => sim.total?.[k.metric]);
  const rows = fanRows(sim.daily);
  const channels = Object.entries(sim.channels ?? {}).filter(([, m]) => m.conversions);
  const chanMax = Math.max(1, ...channels.map(([, m]) => m.conversions.p90));
  const sens = [...(sim.sensitivity ?? [])].sort((a, b) => b.swing - a.swing).slice(0, 6);
  const sensItems = sens.length
    ? sens
    : (sim.top_assumptions ?? []).map((a) => ({ ...a, base: 0, swing: Math.abs(a.high - a.low) }));
  const swingMax = Math.max(1, ...sensItems.map((s) => Math.max(s.low, s.high)));

  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-wrap items-center gap-3">
        <SimBadge />
        <p className="text-sm text-muted">{t('results.intro')}</p>
        <HowSure />
      </div>

      <WhatIf campaignId={campaign.id} base={saved} onResult={setOverride} />

      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        {tiles.map((k) => (
          <KpiTile
            key={k.metric}
            testId={`results-kpi-${k.metric}`}
            label={
              k.term ? (
                <Term id={k.term}>{t(`overview.kpis.${k.metric}`)}</Term>
              ) : (
                t(`overview.kpis.${k.metric}`)
              )
            }
            range={sim.total[k.metric]}
            kind={METRIC_KINDS[k.metric] ?? 'count'}
            currency={cur}
          />
        ))}
      </div>

      <Section title={t('results.fanTitle')} aside={<SimBadge />} testId="fan-chart">
        <p className="mb-3 text-sm text-muted">{t('results.fanIntro')}</p>
        {rows.length ? (
          <>
            <div className="h-64" role="img" aria-label={fanSummary(rows)}>
              <ResponsiveContainer width="100%" height="100%">
                <ComposedChart data={rows} margin={{ top: 8, right: 8, bottom: 8, left: 0 }}>
                  <CartesianGrid stroke="var(--border)" strokeDasharray="3 3" />
                  <XAxis
                    dataKey="day"
                    tick={{ fill: 'var(--text-muted)', fontSize: 12 }}
                    stroke="var(--border-strong)"
                    label={{
                      value: t('results.day'),
                      position: 'insideBottomRight',
                      offset: -4,
                      fill: 'var(--text-muted)',
                      fontSize: 12,
                    }}
                  />
                  <YAxis
                    tick={{ fill: 'var(--text-muted)', fontSize: 12 }}
                    stroke="var(--border-strong)"
                    width={48}
                  />
                  <ChartTooltip
                    contentStyle={{
                      background: 'var(--surface)',
                      border: '1px solid var(--border)',
                      color: 'var(--text)',
                    }}
                    formatter={(v, name) =>
                      Array.isArray(v)
                        ? [`${fmtNum(Number(v[0]))}–${fmtNum(Number(v[1]))}`, t('results.band')]
                        : [fmtNum(Number(v)), name === 'p50' ? t('results.likely') : String(name)]
                    }
                    labelFormatter={(d) => t('results.dayN', { n: d })}
                  />
                  <Area
                    dataKey="band"
                    stroke="none"
                    fill="var(--accent)"
                    fillOpacity={0.2}
                    isAnimationActive={false}
                  />
                  <Line
                    dataKey="p50"
                    stroke="var(--accent)"
                    strokeWidth={2.5}
                    dot={false}
                    isAnimationActive={false}
                  />
                </ComposedChart>
              </ResponsiveContainer>
            </div>
            <p className="mt-2 flex flex-wrap gap-4 text-xs text-muted">
              <span className="flex items-center gap-1.5">
                <span className="inline-block h-0.5 w-5 bg-accent" aria-hidden="true" />{' '}
                {t('results.likely')}
              </span>
              <span className="flex items-center gap-1.5">
                <span className="inline-block h-3 w-5 rounded-sm bg-accent/20" aria-hidden="true" />{' '}
                {t('results.band')}
              </span>
            </p>
          </>
        ) : (
          <p className="text-sm text-muted">{t('overview.empty')}</p>
        )}
      </Section>

      <div className="grid gap-6 lg:grid-cols-2">
        <Section title={t('results.channels')} aside={<SimBadge />} testId="channel-chart">
          <p className="mb-3 text-sm text-muted">{t('results.channelsIntro')}</p>
          <ul className="flex flex-col gap-4">
            {channels.map(([id, m]) => (
              <ChannelRow
                key={id}
                name={platformName(plainT, id, en.platforms)}
                conv={m.conversions}
                spend={m.spend}
                cpa={m.cpa}
                max={chanMax}
                cur={cur}
              />
            ))}
          </ul>
        </Section>

        <Section title={t('results.movers')} aside={<SimBadge />} testId="sensitivity">
          <p className="mb-3 text-sm text-muted">{t('results.moversIntro')}</p>
          <ol className="flex flex-col gap-4">
            {sensItems.map((s) => {
              const lo = Math.min(s.low, s.high);
              const hi = Math.max(s.low, s.high);
              return (
                <li key={s.driver} className="text-sm">
                  <p className="font-medium" dir="auto">
                    {s.label}
                  </p>
                  <p className="text-muted">
                    {t('overview.assumptionLine', { low: fmtNum(s.low), high: fmtNum(s.high) })}
                  </p>
                  <div className="relative mt-1.5 h-2 rounded-full bg-surface-2" aria-hidden="true">
                    <div
                      className="absolute inset-y-0 rounded-full bg-accent/60"
                      style={{
                        insetInlineStart: `${(lo / swingMax) * 100}%`,
                        width: `${Math.max(1, ((hi - lo) / swingMax) * 100)}%`,
                      }}
                    />
                  </div>
                </li>
              );
            })}
          </ol>
        </Section>
      </div>
      {sim.optimization && <OptimizationSection opt={sim.optimization} cur={cur} />}
      {sim.earned && <EarnedSection sim={sim} cur={cur} />}
      {sim.creative && <CreativeSection creative={sim.creative} />}
    </div>
  );
}

function fanSummary(rows: { day: number; p50: number; band: [number, number] }[]): string {
  const last = rows[rows.length - 1];
  return plainT('results.fanAria', {
    days: last.day,
    x: fmtNum(last.p50),
    low: fmtNum(last.band[0]),
    high: fmtNum(last.band[1]),
  });
}

function ChannelRow({
  name,
  conv,
  spend,
  cpa,
  max,
  cur,
}: {
  name: string;
  conv: Range;
  spend?: Range;
  cpa?: Range;
  max: number;
  cur: string;
}) {
  const { t } = useTranslation();
  const pct = (v: number) => `${Math.min(100, (v / max) * 100)}%`;
  return (
    <li className="flex flex-col gap-1">
      <div className="flex flex-wrap items-baseline justify-between gap-2 text-sm">
        <span className="font-semibold">{name}</span>
        <span className="tabular-nums">
          {t('sim.likely', { x: fmtNum(conv.p50), low: fmtNum(conv.p10), high: fmtNum(conv.p90) })}
        </span>
      </div>
      <div className="relative h-3 rounded-full bg-surface-2" aria-hidden="true">
        <div
          className="absolute inset-y-0 rounded-full bg-accent/30"
          style={{
            insetInlineStart: pct(conv.p10),
            width: `calc(${pct(conv.p90)} - ${pct(conv.p10)})`,
          }}
        />
        <div
          className="absolute -top-0.5 h-4 w-1 rounded-full bg-accent"
          style={{ insetInlineStart: pct(conv.p50) }}
        />
      </div>
      <p className="text-xs text-muted">
        {spend && t('results.spend', { amount: fmtMoney(spend.p50, cur) })}
        {cpa && (
          <>
            {' · '}
            <Term id="cpa">{t('overview.kpis.cpa')}</Term>{' '}
            {t('sim.likely', {
              x: fmtNum(cpa.p50, 'money', cur),
              low: fmtNum(cpa.p10, 'money', cur),
              high: fmtNum(cpa.p90, 'money', cur),
            })}
          </>
        )}
      </p>
    </li>
  );
}
