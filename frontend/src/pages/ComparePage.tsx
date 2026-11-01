import * as Tabs from '@radix-ui/react-tabs';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Section } from '../components/Section';
import { SimBadge } from '../components/Sim';
import { Badge } from '../components/ui/badge';
import { Button } from '../components/ui/button';
import { Select } from '../components/ui/input';
import { EmptyState, ErrorMessage, Message, Skeleton } from '../components/ui/misc';
import { api } from '../lib/api';
import { fmtDate, fmtMoney, likelyText, METRIC_KINDS, platformName } from '../lib/format';
import { errorText } from '../lib/queries';
import type { CompareCampaign } from '../lib/types';
import { cn } from '../lib/utils';
import { plainT } from '../i18n';
import en from '../locales/en.json';

const KPI_ORDER = ['conversions', 'cpa', 'reach', 'clicks'] as const;

function SummaryCard({
  c,
  title,
  blind = false,
  testId,
}: {
  c: CompareCampaign;
  title?: string;
  blind?: boolean;
  testId?: string;
}) {
  const { t } = useTranslation();
  const cur = c.budget.currency;
  return (
    <article
      data-testid={testId}
      className="flex min-w-0 flex-col gap-3 rounded-xl border border-border bg-surface p-5"
    >
      <header className="flex flex-wrap items-center gap-2">
        <h3 className="text-base font-semibold">{title ?? c.name}</h3>
        <SimBadge />
        {!blind && c.team_preset && <Badge tone="accent">{c.team_preset}</Badge>}
      </header>
      <dl className="flex flex-col gap-3 text-sm">
        <div>
          <dt className="text-xs font-medium text-muted uppercase">{t('compare.idea')}</dt>
          <dd dir="auto">
            <span className="font-medium">{c.concept.title}</span>
            <span className="block text-muted">{c.concept.idea}</span>
            <span className="block italic">“{c.concept.headline}”</span>
          </dd>
        </div>
        <div>
          <dt className="text-xs font-medium text-muted uppercase">{t('compare.insight')}</dt>
          <dd dir="auto">{c.insight}</dd>
        </div>
        <div>
          <dt className="text-xs font-medium text-muted uppercase">{t('compare.leadAd')}</dt>
          <dd dir="auto">
            <span className="block text-muted">
              {platformName(plainT, c.lead_ad.platform, en.platforms)}
            </span>
            <span className="font-medium">{c.lead_ad.hook}</span>
            <span className="block">{c.lead_ad.headline}</span>
            <span className="block text-muted">{c.lead_ad.text}</span>
          </dd>
        </div>
        <div>
          <dt className="text-xs font-medium text-muted uppercase">{t('compare.where')}</dt>
          <dd>
            {c.platforms
              .map(
                (p) =>
                  `${platformName(plainT, p.platform, en.platforms)} ${Math.round(p.share * 100)}%`,
              )
              .join(' · ')}
            <span className="block text-muted">
              {t('compare.budget', { amount: fmtMoney(c.budget.amount, cur), ads: c.ads })}
            </span>
          </dd>
        </div>
        <div>
          <dt className="text-xs font-medium text-muted uppercase">{t('compare.results')}</dt>
          <dd className="flex flex-col gap-1">
            {KPI_ORDER.filter((k) => c.kpis[k]).map((k) => (
              <span key={k}>
                <span className="text-muted">{t(`overview.kpis.${k}`)}: </span>
                {likelyText(plainT, c.kpis[k], METRIC_KINDS[k] ?? 'count', cur)}
              </span>
            ))}
          </dd>
        </div>
        {!blind && c.critic != null && (
          <div>
            <dt className="text-xs font-medium text-muted uppercase">{t('compare.critic')}</dt>
            <dd>{t('compare.criticScore', { score: c.critic.toFixed(1) })}</dd>
          </div>
        )}
      </dl>
    </article>
  );
}

function SideBySide() {
  const { t } = useTranslation();
  const [picked, setPicked] = useState<string[]>([]);
  const all = useQuery({ queryKey: ['campaigns', 'all'], queryFn: api.allCampaigns });
  const done = (all.data ?? []).filter((c) => c.status === 'done');
  const cmp = useQuery({
    queryKey: ['compare', picked],
    queryFn: () => api.compare(picked),
    enabled: picked.length >= 2,
  });
  const toggle = (id: string) =>
    setPicked((p) => (p.includes(id) ? p.filter((x) => x !== id) : p.length < 4 ? [...p, id] : p));

  if (all.isPending) return <Skeleton className="h-32" />;
  if (done.length < 2)
    return <EmptyState title={t('compare.needTwoTitle')} body={t('compare.needTwoBody')} />;
  return (
    <div className="flex flex-col gap-6">
      <Section title={t('compare.pick')} testId="compare-picker">
        <p className="mb-3 text-sm text-muted">{t('compare.pickBody')}</p>
        <ul className="flex flex-col gap-1">
          {done.map((c) => (
            <li key={c.id}>
              <label className="flex cursor-pointer items-center gap-3 rounded-lg px-2 py-1.5 text-sm hover:bg-surface-2">
                <input
                  type="checkbox"
                  className="size-4 accent-[var(--color-accent)]"
                  checked={picked.includes(c.id)}
                  onChange={() => toggle(c.id)}
                  data-testid="compare-check"
                />
                <span className="font-medium">{c.name}</span>
                <span className="text-muted">{fmtDate(c.created)}</span>
                {c.experiment_id && <Badge tone="neutral">{t('compare.experimentRun')}</Badge>}
              </label>
            </li>
          ))}
        </ul>
      </Section>
      {picked.length >= 2 &&
        (cmp.isPending ? (
          <Skeleton className="h-48" />
        ) : cmp.isError ? (
          <ErrorMessage
            message={errorText(cmp.error, t('errors.loadFailed'))}
            onRetry={() => void cmp.refetch()}
            retryLabel={t('common.retry')}
          />
        ) : (
          <div
            data-testid="compare-grid"
            className={cn('grid gap-4', picked.length > 2 ? 'xl:grid-cols-3' : 'lg:grid-cols-2')}
          >
            {cmp.data.campaigns.map((c) => (
              <SummaryCard key={c.id} c={c} />
            ))}
          </div>
        ))}
    </div>
  );
}

function Blind() {
  const { t } = useTranslation();
  const qc = useQueryClient();
  const [revealed, setRevealed] = useState<string | null>(null);
  const pair = useQuery({
    queryKey: ['blind'],
    queryFn: api.blindPair,
    refetchOnWindowFocus: false,
    staleTime: Infinity,
  });
  const rate = useMutation({
    mutationFn: (chosen: string) => {
      const p = pair.data?.pair;
      if (!p) throw new Error('no pair');
      return api.blindRate({ left_id: p.left.id, right_id: p.right.id, chosen });
    },
    onSuccess: (r) => {
      const p = pair.data?.pair;
      if (p)
        setRevealed(
          t('compare.reveal', { a: r.reveal[p.left.id] ?? '?', b: r.reveal[p.right.id] ?? '?' }),
        );
      void qc.invalidateQueries({ queryKey: ['experiment-report'] });
    },
  });
  const next = () => {
    setRevealed(null);
    rate.reset();
    void pair.refetch();
  };

  if (pair.isPending) return <Skeleton className="h-48" />;
  if (pair.isError)
    return (
      <ErrorMessage
        message={errorText(pair.error, t('errors.loadFailed'))}
        onRetry={() => void pair.refetch()}
        retryLabel={t('common.retry')}
      />
    );
  const p = pair.data.pair;
  if (!p)
    return (
      <EmptyState
        title={pair.data.rated ? t('compare.blindDoneTitle') : t('compare.blindNoneTitle')}
        body={pair.data.rated ? t('compare.blindDoneBody') : t('compare.blindNoneBody')}
      />
    );
  return (
    <div className="flex flex-col gap-4" data-testid="blind">
      <Message tone="info">{t('compare.blindIntro')}</Message>
      <h2 className="text-lg font-semibold">{t('compare.which')}</h2>
      <div className="grid gap-4 lg:grid-cols-2">
        <SummaryCard c={p.left} title={t('compare.labelA')} blind testId="blind-a" />
        <SummaryCard c={p.right} title={t('compare.labelB')} blind testId="blind-b" />
      </div>
      {revealed ? (
        <div className="flex flex-wrap items-center gap-3">
          <Message tone="ok" testId="blind-reveal">
            {t('compare.thanks')} {revealed}
          </Message>
          <Button data-testid="blind-next" onClick={next}>
            {pair.data.remaining > 1 ? t('compare.nextPair') : t('compare.finish')}
          </Button>
        </div>
      ) : (
        <div className="flex flex-wrap gap-3">
          <Button data-testid="pick-a" disabled={rate.isPending} onClick={() => rate.mutate(p.left.id)}>
            {t('compare.runA')}
          </Button>
          <Button data-testid="pick-b" disabled={rate.isPending} onClick={() => rate.mutate(p.right.id)}>
            {t('compare.runB')}
          </Button>
          <Button variant="secondary" data-testid="pick-tie" disabled={rate.isPending} onClick={() => rate.mutate('tie')}>
            {t('compare.noPref')}
          </Button>
        </div>
      )}
      {rate.isError && <Message tone="danger">{errorText(rate.error, t('compare.rateFailed'))}</Message>}
      <p className="text-xs text-muted">{t('compare.pairsLeft', { count: pair.data.remaining })}</p>
    </div>
  );
}

function Experiment() {
  const { t } = useTranslation();
  const qc = useQueryClient();
  const [preset, setPreset] = useState('speed');
  const [repeats, setRepeats] = useState(2);
  const list = useQuery({ queryKey: ['experiments'], queryFn: api.experiments, refetchInterval: 8000 });
  const rep = useQuery({ queryKey: ['experiment-report'], queryFn: api.experimentReport, refetchInterval: 15000 });
  const start = useMutation({
    mutationFn: () => api.startExperiment({ preset, repeats }),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ['experiments'] }),
  });
  const running = (list.data?.items ?? []).filter((e) => !e.finished);
  const r = rep.data;
  return (
    <div className="flex flex-col gap-6">
      <Section title={t('experiment.runTitle')} testId="experiment-start" id="experiment">
        <p className="mb-4 text-sm leading-relaxed text-muted">{t('experiment.runBody')}</p>
        <div className="flex flex-wrap items-end gap-4">
          <label className="flex flex-col gap-1 text-sm">
            <span className="font-medium">{t('experiment.speed')}</span>
            <Select value={preset} onChange={(e) => setPreset(e.target.value)} className="w-44">
              {['speed', 'balanced', 'quality'].map((p) => (
                <option key={p} value={p}>
                  {plainT(`presets.${p}`)}
                </option>
              ))}
            </Select>
          </label>
          <label className="flex flex-col gap-1 text-sm">
            <span className="font-medium">{t('experiment.repeats')}</span>
            <Select
              value={repeats}
              onChange={(e) => setRepeats(Number(e.target.value))}
              className="w-32"
            >
              {[1, 2, 3].map((n) => (
                <option key={n} value={n}>
                  {n}
                </option>
              ))}
            </Select>
          </label>
          <Button data-testid="experiment-run" disabled={start.isPending || running.length > 0} onClick={() => start.mutate()}>
            {t('experiment.start')}
          </Button>
        </div>
        <p className="mt-3 text-xs text-muted">{t('experiment.cost', { runs: repeats * 2 * 2 })}</p>
        {start.isError && (
          <Message tone="danger" className="mt-3">
            {errorText(start.error, t('experiment.failed'))}
          </Message>
        )}
        {running.map((e) => (
          <Message key={e.id} tone="info" className="mt-3" testId="experiment-progress">
            {t('experiment.progress', { done: e.done, total: e.total })}
          </Message>
        ))}
      </Section>

      <Section title={t('experiment.resultsTitle')} testId="experiment-results">
        {rep.isPending ? (
          <Skeleton className="h-24" />
        ) : !r || r.runs === 0 ? (
          <p className="text-sm text-muted">{t('experiment.none')}</p>
        ) : (
          <div className="flex flex-col gap-4">
            {r.pipeline_check_only && <Message tone="warn">{t('experiment.fakeNote')}</Message>}
            <Message tone={r.recommendation.verdict === 'switch' ? 'ok' : 'info'} testId="experiment-reco">
              {r.recommendation.text}
            </Message>
            <div className="overflow-x-auto rounded-lg border border-border">
              <table className="w-full text-sm">
                <thead className="bg-surface-2 text-xs text-muted">
                  <tr>
                    {['team', 'runs', 'minutes', 'calls', 'retries', 'critic', 'wins'].map((h) => (
                      <th key={h} className="px-3 py-2 text-start font-medium">
                        {plainT(`experiment.cols.${h}`)}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {Object.entries(r.teams).map(([team, x]) => (
                    <tr key={team} className="border-t border-border">
                      <td className="px-3 py-2 font-medium">{team}</td>
                      <td className="px-3 py-2">{x.runs}</td>
                      <td className="px-3 py-2">{x.minutes != null ? x.minutes.toFixed(1) : '–'}</td>
                      <td className="px-3 py-2">{x.calls != null ? x.calls.toFixed(0) : '–'}</td>
                      <td className="px-3 py-2">{x.retries != null ? x.retries.toFixed(1) : '–'}</td>
                      <td className="px-3 py-2">{x.critic != null ? x.critic.toFixed(2) : '–'}</td>
                      <td className="px-3 py-2">{t('experiment.winsOf', { w: x.wins, n: x.compared })}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <p className="text-xs text-muted">{t('experiment.simNote')}</p>
          </div>
        )}
      </Section>
    </div>
  );
}

export function ComparePage() {
  const { t } = useTranslation();
  const [tab, setTab] = useState('side');
  const tabs = ['side', 'blind', 'experiment'] as const;
  return (
    <div className="flex flex-col gap-6">
      <div>
        <h1 className="text-2xl font-semibold" tabIndex={-1}>
          {t('compare.title')}
        </h1>
        <p className="mt-1 max-w-3xl text-sm leading-relaxed text-muted">{t('compare.intro')}</p>
      </div>
      <Tabs.Root value={tab} onValueChange={setTab}>
        <Tabs.List aria-label={t('compare.title')} className="flex flex-wrap gap-1 border-b border-border">
          {tabs.map((k) => (
            <Tabs.Trigger
              key={k}
              value={k}
              data-testid={`compare-tab-${k}`}
              className="-mb-px rounded-t-lg border-b-2 border-transparent px-3 py-2 text-sm font-medium text-muted hover:text-text data-[state=active]:border-accent data-[state=active]:text-accent-ink"
            >
              {t(`compare.tabs.${k}`)}
            </Tabs.Trigger>
          ))}
        </Tabs.List>
        <div className="pt-6">
          <Tabs.Content value="side" className="outline-none">
            <SideBySide />
          </Tabs.Content>
          <Tabs.Content value="blind" className="outline-none">
            <Blind />
          </Tabs.Content>
          <Tabs.Content value="experiment" className="outline-none">
            <Experiment />
          </Tabs.Content>
        </div>
      </Tabs.Root>
    </div>
  );
}
