import type { ReactNode } from 'react';
import { useTranslation } from 'react-i18next';
import { plainT } from '../../i18n';
import { HowSure, KpiTile, SimBadge } from '../../components/Sim';
import { Term } from '../../components/Term';
import type { TermId } from '../../lib/glossary';
import { Card } from '../../components/ui/card';
import { EmptyState } from '../../components/ui/misc';
import { fmtMoney, fmtNum, METRIC_KINDS, percent, platformName } from '../../lib/format';
import type { Artifacts, CampaignDetail } from '../../lib/types';
import { cn } from '../../lib/utils';
import { flightDays, normalizeProduct } from '../../lib/wizard';
import en from '../../locales/en.json';

const KPIS: { metric: 'conversions' | 'reach' | 'cpa' | 'roas'; term: TermId }[] = [
  { metric: 'conversions', term: 'conversion' },
  { metric: 'reach', term: 'reach' },
  { metric: 'cpa', term: 'cpa' },
  { metric: 'roas', term: 'roas' },
];

function Section({
  title,
  children,
  aside,
}: {
  title: ReactNode;
  children: ReactNode;
  aside?: ReactNode;
}) {
  return (
    <Card className="p-5">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <h2 className="text-base font-semibold">{title}</h2>
        {aside}
      </div>
      {children}
    </Card>
  );
}

function Bullets({ items }: { items: string[] | undefined }) {
  const { t } = useTranslation();
  if (!items?.length) return <p className="text-sm text-muted">{t('overview.empty')}</p>;
  return (
    <ul className="flex list-disc flex-col gap-1.5 ps-5 text-sm leading-relaxed">
      {items.map((x) => (
        <li key={x} dir="auto">
          {x}
        </li>
      ))}
    </ul>
  );
}

export function OverviewTab({ campaign, arts }: { campaign: CampaignDetail; arts: Artifacts }) {
  const { t } = useTranslation();
  const product = normalizeProduct(campaign.product);
  const sim = arts.simulation;
  const cur = sim?.meta?.currency || product.budget.currency;
  const concepts = arts.concepts;
  const chosen = concepts?.concepts?.[concepts.chosen_index ?? 0];
  const days = flightDays(product);
  const lines = arts.media_plan?.lines ?? [];
  const tiles = sim ? KPIS.filter((k) => sim.total?.[k.metric]) : [];
  const spendLikely = sim?.total?.spend?.p50 ?? 0;
  const underSpent =
    !!sim && product.budget.amount > 0 && spendLikely < 0.95 * product.budget.amount;

  if (!arts.analysis && !sim && !arts.strategy)
    return <EmptyState title={t('overview.noResults')} />;

  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-col gap-3 rounded-2xl border border-border bg-surface p-6 shadow-card">
        <div className="flex flex-wrap items-center gap-3">
          <SimBadge />
          <HowSure />
        </div>
        <p className="text-xs font-medium tracking-wide text-muted uppercase">
          {t('overview.headline')}
        </p>
        <p
          data-testid="overview-headline"
          className="text-xl leading-snug font-semibold text-text sm:text-2xl"
          dir="auto"
        >
          {arts.analysis?.headline || campaign.headline}
        </p>
      </div>

      {sim && (
        <section aria-labelledby="kpi-h">
          <div className="mb-3 flex flex-wrap items-baseline justify-between gap-2">
            <h2 id="kpi-h" className="text-lg font-semibold">
              {t('overview.likelyResults')}
            </h2>
            <HowSure />
          </div>
          <p className="mb-3 text-sm text-muted">{t('overview.likelyIntro')}</p>
          <div
            className={cn(
              'grid gap-4 sm:grid-cols-2',
              tiles.length === 4 ? 'lg:grid-cols-4' : 'lg:grid-cols-3',
            )}
          >
            {tiles.map((k) => (
              <KpiTile
                key={k.metric}
                testId={`kpi-${k.metric}`}
                label={<Term id={k.term}>{t(`overview.kpis.${k.metric}`)}</Term>}
                range={sim.total[k.metric]}
                kind={METRIC_KINDS[k.metric] ?? 'count'}
                currency={cur}
              />
            ))}
          </div>
          {underSpent && (
            <div
              data-testid="unspent-warning"
              className="mt-4 flex flex-col gap-2 rounded-xl border border-warn/50 bg-warn-soft p-4 text-sm"
            >
              <SimBadge className="self-start" />
              <p className="text-text">
                {t('overview.unspent', {
                  spend: fmtMoney(spendLikely, cur),
                  budget: fmtMoney(product.budget.amount, cur),
                })}
              </p>
            </div>
          )}
        </section>
      )}

      <div className="grid gap-6 lg:grid-cols-2">
        <Section title={t('overview.idea')}>
          <dl className="flex flex-col gap-3 text-sm leading-relaxed">
            {arts.strategy?.insight && (
              <div>
                <dt className="font-medium text-muted">{t('overview.insight')}</dt>
                <dd dir="auto">{arts.strategy.insight}</dd>
              </div>
            )}
            {arts.strategy?.creative_platform && (
              <div>
                <dt className="font-medium text-muted">{t('overview.platform')}</dt>
                <dd dir="auto">{arts.strategy.creative_platform}</dd>
              </div>
            )}
            {chosen && (
              <div>
                <dt className="font-medium text-muted">{t('overview.chosenConcept')}</dt>
                <dd dir="auto">
                  <span className="font-semibold">{chosen.title}</span> — {chosen.idea}
                </dd>
              </div>
            )}
          </dl>
        </Section>

        <Section
          title={t('overview.whereItRuns')}
          aside={
            <span className="text-sm text-muted">
              {t('overview.budget')}:{' '}
              <span className="font-medium text-text">
                {days
                  ? t('overview.budgetTotal', {
                      amount: fmtMoney(product.budget.amount, product.budget.currency),
                      days: t('wizard.goal.days', { count: days }),
                    })
                  : fmtMoney(product.budget.amount, product.budget.currency)}
              </span>
            </span>
          }
        >
          {lines.length === 0 ? (
            <p className="text-sm text-muted">{t('overview.empty')}</p>
          ) : (
            <ul className="flex flex-col gap-3" data-testid="media-lines">
              {lines.map((l) => {
                const share = l.budget_share <= 1 ? l.budget_share : l.budget_share / 100;
                return (
                  <li key={`${l.platform}-${l.placement}`} className="flex flex-col gap-1">
                    <div className="flex flex-wrap items-baseline justify-between gap-2 text-sm">
                      <span className="font-semibold">
                        {platformName(plainT, l.platform, en.platforms)}
                        {l.placement && (
                          <span className="font-normal text-muted"> · {l.placement}</span>
                        )}
                      </span>
                      <span className="tabular-nums">
                        {t('overview.share', {
                          pct: percent(share),
                          amount: fmtMoney(share * product.budget.amount, product.budget.currency),
                        })}
                      </span>
                    </div>
                    <div className="h-1.5 rounded-full bg-surface-2" aria-hidden="true">
                      <div
                        className="h-full rounded-full bg-accent"
                        style={{ width: `${Math.round(share * 100)}%` }}
                      />
                    </div>
                    {l.reason && (
                      <p className="text-xs leading-relaxed text-muted" dir="auto">
                        {l.reason}
                      </p>
                    )}
                  </li>
                );
              })}
            </ul>
          )}
        </Section>
      </div>

      {sim?.top_assumptions?.length ? (
        <Section title={t('overview.assumptions')} aside={<SimBadge />}>
          <ol className="flex flex-col gap-3" data-testid="top-assumptions">
            {sim.top_assumptions.slice(0, 3).map((a, i) => (
              <li key={a.driver} className="flex gap-3 text-sm">
                <span className="grid size-6 shrink-0 place-items-center rounded-full bg-accent-soft text-xs font-semibold text-accent-ink">
                  {i + 1}
                </span>
                <span>
                  <span className="block font-medium" dir="auto">
                    {a.label}
                  </span>
                  <span className="text-muted">
                    {t('overview.assumptionLine', { low: fmtNum(a.low), high: fmtNum(a.high) })}
                  </span>
                </span>
              </li>
            ))}
          </ol>
        </Section>
      ) : null}

      <div className="grid gap-6 lg:grid-cols-3">
        <Section title={t('overview.whatWorks')}>
          <Bullets items={arts.analysis?.what_works} />
        </Section>
        <Section title={t('overview.risks')}>
          <Bullets items={arts.analysis?.risks} />
        </Section>
        <Section title={t('overview.nextSteps')}>
          <Bullets items={arts.analysis?.next_steps} />
        </Section>
      </div>
    </div>
  );
}
