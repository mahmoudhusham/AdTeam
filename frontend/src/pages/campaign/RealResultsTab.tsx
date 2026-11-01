import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useRef, useState, type DragEvent } from 'react';
import { useTranslation } from 'react-i18next';
import { Section } from '../../components/Section';
import { SimBadge } from '../../components/Sim';
import { Badge } from '../../components/ui/badge';
import { Button } from '../../components/ui/button';
import { Select } from '../../components/ui/input';
import { EmptyState, ErrorMessage, Message, Skeleton } from '../../components/ui/misc';
import { api, download } from '../../lib/api';
import { fmtNum, METRIC_KINDS, platformName } from '../../lib/format';
import { calScale, gapWords, missingColumns, RESULT_COLUMNS, REQUIRED_COLUMNS, STATUS_TONE } from '../../lib/learning';
import { errorText } from '../../lib/queries';
import type { CalCheck, CampaignDetail, RealPreview, RealState } from '../../lib/types';
import { cn } from '../../lib/utils';
import en from '../../locales/en.json';
import { plainT } from '../../i18n';

const kindOf = (m: string) => METRIC_KINDS[m] ?? 'count';

/** One row of "how close was the simulation": the simulated range as a bar, the real number as a dot. */
function CalRow({ c, currency }: { c: CalCheck; currency: string }) {
  const { t } = useTranslation();
  const s = calScale(c);
  const f = (v: number) => fmtNum(v, kindOf(c.metric), currency);
  return (
    <li
      data-testid="cal-row"
      className="grid gap-2 py-3 sm:grid-cols-[14rem_1fr_9rem] sm:items-center"
    >
      <div className="text-sm">
        <span className="font-medium">{platformName(plainT, c.platform, en.platforms)}</span>
        <span className="block text-muted">{c.label}</span>
      </div>
      <div
        role="img"
        aria-label={t('real.rowAria', {
          real: f(c.real),
          low: f(c.sim.p10),
          high: f(c.sim.p90),
          where: t(`real.verdict.${c.verdict}`),
        })}
        className="relative h-6"
      >
        <div className="absolute inset-x-0 top-1/2 h-px bg-border-strong" />
        <div
          className="absolute top-1/2 h-3 -translate-y-1/2 rounded-full bg-warn-soft ring-1 ring-warn/40"
          style={{ insetInlineStart: `${s.lo}%`, width: `${Math.max(s.hi - s.lo, 1.5)}%` }}
        />
        <div
          className="absolute top-1/2 h-4 w-0.5 -translate-y-1/2 bg-warn"
          style={{ insetInlineStart: `${s.mid}%` }}
        />
        <div
          className={cn(
            'absolute top-1/2 size-4 -translate-x-1/2 -translate-y-1/2 rounded-full border-2 border-surface',
            c.in_range ? 'bg-ok' : 'bg-danger',
          )}
          style={{ insetInlineStart: `${s.real}%` }}
        />
      </div>
      <div className="text-sm sm:text-end">
        <span className="font-semibold">{f(c.real)}</span>
        <span className="block text-xs text-muted">
          {t('real.simRange', { low: f(c.sim.p10), high: f(c.sim.p90) })}
        </span>
        <Badge tone={c.in_range ? 'ok' : 'danger'} className="mt-1">
          {c.in_range ? t('real.inside') : gapWords(c.error_pct, plainT)}
        </Badge>
      </div>
    </li>
  );
}

function Upload({ campaign, onDone }: { campaign: CampaignDetail; onDone: () => void }) {
  const { t } = useTranslation();
  const qc = useQueryClient();
  const input = useRef<HTMLInputElement>(null);
  const [over, setOver] = useState(false);
  const [preview, setPreview] = useState<RealPreview | null>(null);
  const [mapping, setMapping] = useState<Record<string, string | null>>({});

  const up = useMutation({
    mutationFn: (f: File) => api.realUpload(campaign.id, f),
    onSuccess: (p) => {
      setPreview(p);
      setMapping(p.mapping);
    },
  });
  const run = useMutation({
    mutationFn: () => api.realImport(campaign.id, mapping),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ['real', campaign.id] });
      void qc.invalidateQueries({ queryKey: ['learnings'] });
      void qc.invalidateQueries({ queryKey: ['priors'] });
      onDone();
    },
  });
  const template = useMutation({
    mutationFn: () =>
      download(`/api/campaigns/${campaign.id}/real-results/template`, 'results-template.csv'),
  });

  const pick = (f?: File | null) => f && up.mutate(f);
  const drop = (e: DragEvent) => {
    e.preventDefault();
    setOver(false);
    pick(e.dataTransfer.files?.[0]);
  };
  const missing = missingColumns(mapping);

  return (
    <div className="flex flex-col gap-4">
      <Section
        title={t('real.addTitle')}
        aside={
          <Button
            variant="secondary"
            size="sm"
            data-testid="real-template"
            onClick={() => template.mutate()}
          >
            {t('real.template')}
          </Button>
        }
      >
        <p className="mb-4 text-sm leading-relaxed text-muted">{t('real.addBody')}</p>
        <div
          data-testid="real-drop"
          onDragOver={(e) => {
            e.preventDefault();
            setOver(true);
          }}
          onDragLeave={() => setOver(false)}
          onDrop={drop}
          className={cn(
            'flex flex-col items-center gap-3 rounded-xl border-2 border-dashed px-4 py-8 text-center transition-colors',
            over ? 'border-accent bg-accent-soft' : 'border-border-strong bg-surface-2',
          )}
        >
          <p className="text-sm">{up.isPending ? t('real.reading') : t('real.drop')}</p>
          <Button variant="secondary" onClick={() => input.current?.click()} disabled={up.isPending}>
            {t('real.choose')}
          </Button>
          <input
            ref={input}
            type="file"
            data-testid="real-file"
            accept=".csv,.tsv,.txt,.xlsx"
            className="sr-only"
            aria-label={t('real.choose')}
            onChange={(e) => {
              pick(e.target.files?.[0]);
              e.target.value = '';
            }}
          />
        </div>
        {up.isError && (
          <Message tone="danger" className="mt-3">
            {errorText(up.error, t('real.uploadFailed'))}
          </Message>
        )}
        {template.isError && (
          <Message tone="danger" className="mt-3">
            {errorText(template.error, t('real.uploadFailed'))}
          </Message>
        )}
      </Section>

      {preview && (
        <Section title={t('real.mapTitle')} testId="real-mapping">
          <p className="mb-4 text-sm leading-relaxed text-muted">
            {t('real.mapBody', { file: preview.filename, rows: preview.rows })}
          </p>
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
            {RESULT_COLUMNS.map((col) => {
              const required = (REQUIRED_COLUMNS as readonly string[]).includes(col);
              return (
                <label key={col} className="flex flex-col gap-1 text-sm">
                  <span className="font-medium">
                    {t(`real.col.${col}`)}
                    {required && <span className="text-danger"> *</span>}
                  </span>
                  <Select
                    data-testid={`map-${col}`}
                    value={mapping[col] ?? ''}
                    onChange={(e) => setMapping({ ...mapping, [col]: e.target.value || null })}
                  >
                    <option value="">{t('real.notInFile')}</option>
                    {preview.headers.map((h) => (
                      <option key={h} value={h}>
                        {h}
                      </option>
                    ))}
                  </Select>
                </label>
              );
            })}
          </div>
          <h3 className="mt-5 mb-2 text-sm font-semibold">{t('real.previewTitle')}</h3>
          <div className="overflow-x-auto rounded-lg border border-border">
            <table className="w-full text-start text-xs">
              <thead className="bg-surface-2 text-muted">
                <tr>
                  {preview.headers.map((h) => (
                    <th key={h} className="px-3 py-2 text-start font-medium whitespace-nowrap">
                      {h}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {preview.preview.map((r, i) => (
                  <tr key={i} className="border-t border-border">
                    {r.map((c, j) => (
                      <td key={j} className="px-3 py-1.5 whitespace-nowrap">
                        {c}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {missing.length > 0 && (
            <Message tone="warn" className="mt-4">
              {t('real.missing', { cols: missing.map((m) => plainT(`real.col.${m}`)).join(', ') })}
            </Message>
          )}
          {run.isError && (
            <Message tone="danger" className="mt-4">
              {errorText(run.error, t('real.importFailed'))}
            </Message>
          )}
          <div className="mt-4 flex items-center gap-3">
            <Button
              data-testid="real-import"
              disabled={missing.length > 0 || run.isPending}
              onClick={() => run.mutate()}
            >
              {run.isPending ? t('real.importing') : t('real.import')}
            </Button>
          </div>
        </Section>
      )}
    </div>
  );
}

function Outcome({ campaign, state }: { campaign: CampaignDetail; state: RealState }) {
  const { t } = useTranslation();
  const qc = useQueryClient();
  const currency = campaign.product.budget?.currency ?? 'USD';
  const cmp = state.comparison;
  const resolve = useMutation({
    mutationFn: (v: { id: string; outcome: string }) =>
      api.resolveLearning(v.id, { campaign_id: campaign.id, outcome: v.outcome }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ['real', campaign.id] });
      void qc.invalidateQueries({ queryKey: ['learnings'] });
    },
  });
  const learned = (state.learnings ?? []).filter((l) => l.status !== 'hypothesis');

  return (
    <div className="flex flex-col gap-6" data-testid="real-outcome">
      {state.demo_note && <Message tone="info">{state.demo_note}</Message>}
      {state.warnings?.map((w) => (
        <Message key={w} tone="warn">
          {w}
        </Message>
      ))}
      <Section
        title={t('real.closeTitle')}
        aside={<SimBadge />}
        testId="calibration"
      >
        {cmp && cmp.total > 0 ? (
          <>
            <Message tone={cmp.inside >= cmp.total / 2 ? 'ok' : 'warn'} testId="cal-plain">
              {cmp.plain}
            </Message>
            <p className="mt-4 text-xs text-muted">{t('real.legend')}</p>
            <ul className="mt-1 divide-y divide-border">
              {cmp.checks.map((c) => (
                <CalRow key={`${c.platform}-${c.metric}`} c={c} currency={currency} />
              ))}
            </ul>
          </>
        ) : (
          <EmptyState title={t('real.noOverlapTitle')} body={t('real.noOverlapBody')} />
        )}
      </Section>

      <div className="grid gap-6 lg:grid-cols-2">
        <Section title={t('real.learnedTitle')} testId="real-learned">
          {learned.length === 0 ? (
            <p className="text-sm text-muted">{t('real.learnedNone')}</p>
          ) : (
            <ul className="flex flex-col gap-3">
              {learned.map((l) => (
                <li key={l.id} className="flex flex-wrap items-start gap-2 text-sm">
                  <Badge tone={STATUS_TONE[l.status]}>{t(`library.status.${l.status}`)}</Badge>
                  <span className="min-w-0 flex-1" dir="auto">
                    {l.statement}
                  </span>
                </li>
              ))}
            </ul>
          )}
        </Section>
        <Section title={t('real.priorsTitle')} testId="real-priors">
          {(state.prior_changes ?? []).length === 0 ? (
            <p className="text-sm text-muted">{t('real.priorsNone')}</p>
          ) : (
            <ul className="flex flex-col gap-2 text-sm">
              {state.prior_changes?.map((p) => {
                const k = kindOf(p.metric);
                return (
                  <li key={`${p.platform}-${p.metric}`} dir="auto">
                    <span className="font-medium">
                      {platformName(plainT, p.platform, en.platforms)} · {plainT(`real.metric.${p.metric}`)}
                    </span>
                    <span className="block text-muted">
                      {t('real.priorChange', {
                        a: fmtNum(p.before.p10, k, currency),
                        b: fmtNum(p.before.p90, k, currency),
                        c: fmtNum(p.after.p10, k, currency),
                        d: fmtNum(p.after.p90, k, currency),
                      })}
                    </span>
                  </li>
                );
              })}
            </ul>
          )}
          <p className="mt-3 text-xs text-muted">{t('real.priorsHint')}</p>
        </Section>
      </div>

      <Section title={t('real.hypTitle')} testId="real-hypotheses">
        <p className="mb-3 text-sm text-muted">{t('real.hypBody')}</p>
        {state.hypotheses.length === 0 ? (
          <p className="text-sm text-muted">{t('real.hypNone')}</p>
        ) : (
          <ul className="flex flex-col gap-3">
            {state.hypotheses.map((h) => (
              <li
                key={h.id}
                className="flex flex-wrap items-center gap-3 rounded-lg border border-border p-3 text-sm"
              >
                <span className="min-w-0 flex-1" dir="auto">
                  {h.statement}
                </span>
                <span className="flex gap-2">
                  {(['supported', 'contradicted', 'unclear'] as const).map((o) => (
                    <Button
                      key={o}
                      size="sm"
                      variant="secondary"
                      data-testid={`hyp-${o}`}
                      disabled={resolve.isPending || Boolean(state.is_demo)}
                      onClick={() => resolve.mutate({ id: h.id, outcome: o })}
                    >
                      {t(`real.outcome.${o}`)}
                    </Button>
                  ))}
                </span>
              </li>
            ))}
          </ul>
        )}
        {resolve.isError && (
          <Message tone="danger" className="mt-3">
            {errorText(resolve.error, t('real.importFailed'))}
          </Message>
        )}
      </Section>
    </div>
  );
}

export function RealResultsTab({ campaign }: { campaign: CampaignDetail }) {
  const { t } = useTranslation();
  const [replacing, setReplacing] = useState(false);
  const q = useQuery({
    queryKey: ['real', campaign.id],
    queryFn: () => api.realState(campaign.id),
    enabled: campaign.status === 'done',
  });

  if (campaign.status !== 'done')
    return <EmptyState title={t('real.notDoneTitle')} body={t('real.notDoneBody')} />;
  if (q.isPending) return <Skeleton className="h-40" />;
  if (q.isError)
    return (
      <ErrorMessage
        message={errorText(q.error, t('errors.loadFailed'))}
        onRetry={() => void q.refetch()}
        retryLabel={t('common.retry')}
      />
    );

  const imported = q.data.imported && !replacing;
  return (
    <div className="flex flex-col gap-6">
      <Message tone="info">{t('real.intro')}</Message>
      {imported ? (
        <>
          <div className="flex justify-end">
            <Button variant="secondary" size="sm" data-testid="real-replace" onClick={() => setReplacing(true)}>
              {t('real.replace')}
            </Button>
          </div>
          <Outcome campaign={campaign} state={q.data} />
        </>
      ) : (
        <Upload campaign={campaign} onDone={() => setReplacing(false)} />
      )}
    </div>
  );
}
