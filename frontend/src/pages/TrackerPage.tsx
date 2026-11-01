// Settings -> "Open experiment tracker": every campaign logged to the local MLflow store (§5).
import { useMutation, useQuery } from '@tanstack/react-query';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router-dom';
import { IconArrowLeft } from '../components/icons';
import { SimBadge } from '../components/Sim';
import { Badge } from '../components/ui/badge';
import { Button } from '../components/ui/button';
import { Card } from '../components/ui/card';
import { EmptyState, ErrorMessage, Skeleton } from '../components/ui/misc';
import { useToast } from '../components/ui/toast';
import { api } from '../lib/api';
import { fmtNum } from '../lib/format';
import { errorText } from '../lib/queries';
import type { TrackerRun } from '../lib/types';

const KPIS = ['clicks', 'conversions', 'cpa', 'reach'] as const;

export function TrackerPage() {
  const { t, i18n } = useTranslation();
  const toast = useToast();
  const q = useQuery({ queryKey: ['tracker'], queryFn: api.trackerRuns });
  const full = useMutation({
    mutationFn: api.trackerOpenFull,
    onSuccess: (r) => window.open(r.url, '_blank', 'noopener'),
    onError: (e) => toast(errorText(e, t('tracker.fullFailed')), 'danger'),
  });
  const [open, setOpen] = useState<string | null>(null);
  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <Button variant="ghost" size="sm" asChild>
            <Link to="/settings#settings-support">
              <IconArrowLeft /> {t('tracker.back')}
            </Link>
          </Button>
          <h1 className="mt-2 text-2xl font-semibold">{t('tracker.title')}</h1>
          <p className="mt-1 max-w-prose text-muted">{t('tracker.intro')}</p>
        </div>
        {q.data?.full_ui && (
          <Button variant="secondary" onClick={() => full.mutate()} disabled={full.isPending}>
            {t('tracker.openFull')}
          </Button>
        )}
      </div>
      {q.isError ? (
        <ErrorMessage
          message={errorText(q.error, t('errors.loadFailed'))}
          onRetry={() => void q.refetch()}
          retryLabel={t('common.retry')}
        />
      ) : !q.data ? (
        <Skeleton className="h-60" />
      ) : q.data.runs.length === 0 ? (
        <EmptyState title={t('tracker.emptyTitle')} body={t('tracker.empty')} />
      ) : (
        <ul className="flex flex-col gap-3" data-testid="tracker-runs">
          {q.data.runs.map((r) => (
            <RunCard
              key={r.run_id}
              run={r}
              open={open === r.run_id}
              onToggle={() => setOpen(open === r.run_id ? null : r.run_id)}
              locale={i18n.language}
            />
          ))}
        </ul>
      )}
    </div>
  );
}

function RunCard({
  run,
  open,
  onToggle,
  locale,
}: {
  run: TrackerRun;
  open: boolean;
  onToggle: () => void;
  locale: string;
}) {
  const { t } = useTranslation();
  const m = (k: string, q: string) => run.metrics[`total_${k}_${q}`];
  const cur = (run.params.budget ?? '').split(' ')[1] || 'USD';
  const fmt = (k: string, x: number) => fmtNum(x, k === 'cpa' ? 'money' : 'count', cur);
  const teamName = (x?: string) =>
    x === 'lean11' || x === 'full17' || x === 'custom' ? t(`settings.team.${x}.name`) : (x ?? '—');
  const speedName = (x?: string) =>
    x === 'speed' || x === 'balanced' || x === 'quality' ? t(`presets.${x}`) : (x ?? '—');
  return (
    <li>
      <Card className="flex flex-col gap-3 p-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <p className="font-semibold">{run.name}</p>
            <p className="text-xs text-muted">
              {new Date(run.start * 1000).toLocaleString(locale)} · {teamName(run.params.team)} ·{' '}
              {speedName(run.params.preset)}
            </p>
          </div>
          <div className="flex items-center gap-2">
            <SimBadge />
            {run.tags.backend === 'real' && <Badge tone="accent">{t('tracker.realModel')}</Badge>}
          </div>
        </div>
        <dl className="grid grid-cols-2 gap-2 text-sm sm:grid-cols-4">
          {KPIS.map((k) => (
            <div key={k} className="rounded-lg bg-surface-2 px-3 py-2">
              <dt className="text-xs text-muted">{t(`tracker.kpi.${k}`)}</dt>
              <dd className="font-semibold tabular-nums">
                {m(k, 'p50') === undefined ? (
                  '—'
                ) : (
                  <>
                    {fmt(k, m(k, 'p50'))}
                    {m(k, 'p10') !== undefined && m(k, 'p90') !== undefined && (
                      <span className="block text-xs font-normal text-muted">
                        {t('tracker.couldBe', {
                          low: fmt(k, m(k, 'p10')),
                          high: fmt(k, m(k, 'p90')),
                        })}
                      </span>
                    )}
                  </>
                )}
              </dd>
            </div>
          ))}
        </dl>
        <Button
          variant="ghost"
          size="sm"
          className="self-start"
          onClick={onToggle}
          aria-expanded={open}
        >
          {open ? t('tracker.hideDetails') : t('tracker.details')}
        </Button>
        {open && (
          <div className="grid gap-3 text-xs md:grid-cols-2" dir="ltr">
            <table>
              <tbody>
                {Object.entries(run.params).map(([k, v]) => (
                  <tr key={k} className="border-t border-border">
                    <th className="py-1 pe-2 text-start font-medium">{k}</th>
                    <td className="break-all py-1">{v}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            <table>
              <tbody>
                {Object.entries(run.metrics).map(([k, v]) => (
                  <tr key={k} className="border-t border-border">
                    <th className="py-1 pe-2 text-start font-medium">{k}</th>
                    <td className="py-1 tabular-nums">{v}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </li>
  );
}
