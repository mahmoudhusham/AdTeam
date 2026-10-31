// Plan: media plan timeline, budget split chart, line details and the social calendar.
import { useMutation } from '@tanstack/react-query';
import { useTranslation } from 'react-i18next';
import { Cell, Pie, PieChart, ResponsiveContainer, Tooltip as ChartTooltip } from 'recharts';
import { IconDownload } from '../../components/icons';
import { Section } from '../../components/Section';
import { Term } from '../../components/Term';
import { Badge } from '../../components/ui/badge';
import { Button } from '../../components/ui/button';
import { EmptyState } from '../../components/ui/misc';
import { useToast } from '../../components/ui/toast';
import { plainT } from '../../i18n';
import { download, fileUrl } from '../../lib/api';
import { errorText } from '../../lib/queries';
import { fmtMoney, percent, platformName } from '../../lib/format';
import type { Artifacts, CampaignDetail } from '../../lib/types';
import { flightDays, normalizeProduct } from '../../lib/wizard';
import { dayDate, withPlatformNames } from '../../lib/workspace';
import en from '../../locales/en.json';

/** Teal family only (one accent colour), ordered for contrast between neighbours. */
const CHART_COLORS = ['#0f766e', '#5eead4', '#115e59', '#2dd4bf', '#134e4a', '#99f6e4', '#14b8a6'];

const pName = (id: string) => platformName(plainT, id, en.platforms);
const fmtDay = (d: Date | null) =>
  d ? d.toLocaleDateString(undefined, { weekday: 'short', day: 'numeric', month: 'short' }) : '';
const fmtShort = (iso: string) => {
  const d = iso ? new Date(`${iso}T00:00:00`) : null;
  return d && !Number.isNaN(d.getTime())
    ? d.toLocaleDateString(undefined, { day: 'numeric', month: 'short', year: 'numeric' })
    : '';
};

export function PlanTab({ campaign, arts }: { campaign: CampaignDetail; arts: Artifacts }) {
  const { t } = useTranslation();
  const product = normalizeProduct(campaign.product);
  const cur = product.budget.currency;
  const lines = arts.media_plan?.lines ?? [];
  const days = flightDays(product);
  const posts = [...(arts.social_calendar?.posts ?? [])].sort((a, b) => a.day - b.day);
  if (!lines.length && !posts.length) return <EmptyState title={t('plan.empty')} />;

  const share = (s: number) => (s <= 1 ? s : s / 100);
  const data = lines.map((l) => ({
    name: `${pName(l.platform)}${l.placement ? ` · ${l.placement}` : ''}`,
    value: Math.round(share(l.budget_share) * 1000) / 10,
    money: share(l.budget_share) * product.budget.amount,
  }));

  return (
    <div className="flex flex-col gap-6">
      <Section
        title={
          <>
            {t('plan.timeline')} (<Term id="flight" />)
          </>
        }
        testId="media-timeline"
        aside={
          <span className="text-sm text-muted">
            {fmtShort(product.flight.start)} → {fmtShort(product.flight.end)}
            {days ? ` · ${t('wizard.goal.days', { count: days })}` : ''}
          </span>
        }
      >
        <ul className="flex flex-col gap-3">
          {lines.map((l, i) => {
            const s = share(l.budget_share);
            return (
              <li
                key={`${l.platform}-${i}`}
                className="grid gap-2 sm:grid-cols-[12rem_1fr] sm:items-center"
              >
                <span className="text-sm font-medium">
                  {pName(l.platform)}
                  {l.placement && (
                    <span className="block text-xs font-normal text-muted">{l.placement}</span>
                  )}
                </span>
                <div
                  className="relative h-8 overflow-hidden rounded-lg bg-surface-2"
                  role="img"
                  aria-label={t('plan.timelineBar', {
                    platform: pName(l.platform),
                    pct: percent(s),
                    amount: fmtMoney(s * product.budget.amount, cur),
                  })}
                >
                  <div className="absolute inset-0 rounded-lg border border-accent/30 bg-accent-soft" />
                  <div
                    className="absolute inset-y-0 start-0 w-1.5 rounded-s-lg"
                    style={{ background: CHART_COLORS[i % CHART_COLORS.length] }}
                  />
                  <span className="relative flex h-full items-center px-4 text-xs font-semibold text-accent-ink">
                    {percent(s)} · {fmtMoney(s * product.budget.amount, cur)}
                  </span>
                </div>
              </li>
            );
          })}
        </ul>
        {arts.media_plan?.flighting && (
          <p className="mt-4 text-sm leading-relaxed text-muted" dir="auto">
            {withPlatformNames(arts.media_plan.flighting, en.platforms)}
          </p>
        )}
      </Section>

      <div className="grid gap-6 lg:grid-cols-[22rem_1fr]">
        <Section title={t('plan.split')} testId="budget-chart">
          <div className="h-56" aria-hidden="true">
            <ResponsiveContainer width="100%" height="100%">
              <PieChart>
                <Pie
                  data={data}
                  dataKey="value"
                  nameKey="name"
                  innerRadius="55%"
                  outerRadius="90%"
                  stroke="var(--surface)"
                  isAnimationActive={false}
                >
                  {data.map((_, i) => (
                    <Cell key={i} fill={CHART_COLORS[i % CHART_COLORS.length]} />
                  ))}
                </Pie>
                <ChartTooltip formatter={(v) => `${v}%`} />
              </PieChart>
            </ResponsiveContainer>
          </div>
          <table className="mt-3 w-full text-sm">
            <caption className="sr-only">{t('plan.split')}</caption>
            <tbody>
              {data.map((d, i) => (
                <tr key={d.name} className="border-t border-border">
                  <td className="py-1.5">
                    <span
                      className="me-2 inline-block size-2.5 rounded-sm"
                      style={{ background: CHART_COLORS[i % CHART_COLORS.length] }}
                      aria-hidden="true"
                    />
                    {d.name}
                  </td>
                  <td className="py-1.5 ps-2 text-end whitespace-nowrap tabular-nums">
                    {d.value}%
                  </td>
                  <td className="py-1.5 ps-2 text-end whitespace-nowrap tabular-nums text-muted">
                    {fmtMoney(d.money, cur)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          <p className="mt-3 text-xs text-muted">{t('plan.whatIfLater')}</p>
        </Section>

        <Section title={t('plan.details')}>
          <ul className="flex flex-col gap-4">
            {lines.map((l, i) => (
              <li
                key={`${l.platform}-${i}`}
                className="flex flex-col gap-1 border-b border-border pb-4 last:border-0 last:pb-0"
              >
                <div className="flex flex-wrap items-center gap-2">
                  <span className="font-semibold">{pName(l.platform)}</span>
                  {l.bucket && (
                    <Badge tone="neutral">{t('plan.bucket', { bucket: l.bucket })}</Badge>
                  )}
                  {l.objective && (
                    <Badge tone="accent">
                      {l.objective in en.wizard.goal.goals
                        ? t(
                            `wizard.goal.goals.${l.objective as keyof typeof en.wizard.goal.goals}.title`,
                          )
                        : l.objective}
                    </Badge>
                  )}
                </div>
                {l.reason && (
                  <p className="text-sm leading-relaxed" dir="auto">
                    {withPlatformNames(l.reason, en.platforms)}
                  </p>
                )}
                {l.targeting && (
                  <p className="text-sm text-muted" dir="auto">
                    <span className="font-medium">{t('plan.targeting')}: </span>
                    {l.targeting}
                  </p>
                )}
                {l.frequency_cap_per_week ? (
                  <p className="text-sm text-muted">
                    <Term id="frequency">{t('plan.freqCap')}</Term>:{' '}
                    {t('plan.freqCapValue', { count: l.frequency_cap_per_week })}
                  </p>
                ) : null}
              </li>
            ))}
          </ul>
        </Section>
      </div>

      <Section title={t('plan.calendar')} testId="social-calendar">
        {posts.length === 0 ? (
          <p className="text-sm text-muted">{t('plan.calendarEmpty')}</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[40rem] text-sm">
              <thead>
                <tr className="text-start text-xs text-muted">
                  <th scope="col" className="py-2 pe-3 text-start font-medium">
                    {t('plan.date')}
                  </th>
                  <th scope="col" className="py-2 pe-3 text-start font-medium">
                    {t('plan.platform')}
                  </th>
                  <th scope="col" className="py-2 pe-3 text-start font-medium">
                    {t('plan.format')}
                  </th>
                  <th scope="col" className="py-2 pe-3 text-start font-medium">
                    {t('plan.idea')}
                  </th>
                  <th scope="col" className="py-2 text-start font-medium">
                    {t('plan.caption')}
                  </th>
                </tr>
              </thead>
              <tbody>
                {posts.map((p, i) => (
                  <tr key={i} className="border-t border-border align-top">
                    <td className="py-2 pe-3 whitespace-nowrap">
                      <span className="font-medium">{t('plan.day', { n: p.day })}</span>
                      <span className="block text-xs text-muted">
                        {fmtDay(dayDate(product.flight.start, p.day))}
                      </span>
                    </td>
                    <td className="py-2 pe-3">{pName(p.platform)}</td>
                    <td className="py-2 pe-3 text-muted">{p.format}</td>
                    <td className="py-2 pe-3" dir="auto">
                      {p.idea}
                    </td>
                    <td className="py-2" dir="auto">
                      {p.caption}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        {arts.social_calendar?.rationale && (
          <p className="mt-3 text-sm text-muted" dir="auto">
            {withPlatformNames(arts.social_calendar.rationale, en.platforms)}
          </p>
        )}
      </Section>
      <TrackingSection campaign={campaign} arts={arts} />
    </div>
  );
}

function TrackingSection({ campaign, arts }: { campaign: CampaignDetail; arts: Artifacts }) {
  const { t } = useTranslation();
  const toast = useToast();
  const get = useMutation({
    mutationFn: (name: string) => download(fileUrl(campaign.id, name), name),
    onError: (e) => toast(errorText(e, t('export.failed')), 'danger'),
  });
  const tr = arts.tracking;
  return (
    <Section title={t('plan.tracking')} testId="tracking-section">
      {tr ? (
        <dl className="mb-3 grid gap-3 text-sm sm:grid-cols-2">
          <div>
            <dt className="font-medium text-muted">{t('plan.trackingName')}</dt>
            <dd className="font-mono text-sm break-all">{tr.campaign_name}</dd>
          </div>
          <div>
            <dt className="font-medium text-muted">{t('plan.trackingLinks')}</dt>
            <dd>{t('plan.trackingCount', { count: tr.rows })}</dd>
          </div>
        </dl>
      ) : null}
      <p className="text-sm leading-relaxed text-muted">
        {t('plan.trackingIntro')} <Term id="utm" />
      </p>
      <div className="mt-4 flex flex-wrap gap-2">
        <Button
          variant="secondary"
          size="sm"
          data-testid="download-tracking-plan"
          disabled={get.isPending}
          onClick={() => get.mutate('tracking_plan.csv')}
        >
          <IconDownload className="size-4" /> {t('plan.downloadTracking')}
        </Button>
        <Button
          variant="secondary"
          size="sm"
          data-testid="download-results-template"
          disabled={get.isPending}
          onClick={() => get.mutate('results_import_template.csv')}
        >
          <IconDownload className="size-4" /> {t('plan.downloadTemplate')}
        </Button>
      </div>
      <p className="mt-2 text-xs text-muted">{t('plan.templateHint')}</p>
    </Section>
  );
}
