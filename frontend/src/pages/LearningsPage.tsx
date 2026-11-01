import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Section } from '../components/Section';
import { Badge } from '../components/ui/badge';
import { Button } from '../components/ui/button';
import { Input, Select, Textarea } from '../components/ui/input';
import { EmptyState, ErrorMessage, Message, Skeleton } from '../components/ui/misc';
import { api } from '../lib/api';
import { fmtDate, fmtNum, METRIC_KINDS, platformName } from '../lib/format';
import { STATUS_TONE } from '../lib/learning';
import { errorText } from '../lib/queries';
import type { LedgerItem, PlaybookProposal } from '../lib/types';
import { plainT } from '../i18n';
import en from '../locales/en.json';

const STATUSES = ['', 'hypothesis', 'validated', 'refuted', 'retired'] as const;

function ScopeChips({ scope }: { scope: Record<string, string> }) {
  return (
    <span className="flex flex-wrap gap-1.5">
      {Object.entries(scope)
        .filter(([, v]) => v)
        .map(([k, v]) => (
          <Badge key={k} tone="neutral">
            {plainT(`library.scope.${k}`)}: {k === 'platform' ? platformName(plainT, v, en.platforms) : v}
          </Badge>
        ))}
    </span>
  );
}

function LearningCard({ item }: { item: LedgerItem }) {
  const { t } = useTranslation();
  const qc = useQueryClient();
  const [editing, setEditing] = useState(false);
  const [text, setText] = useState(item.statement);
  const refresh = () => void qc.invalidateQueries({ queryKey: ['learnings'] });
  const save = useMutation({
    mutationFn: () => api.editLearning(item.id, { statement: text }),
    onSuccess: () => {
      setEditing(false);
      refresh();
    },
  });
  const retire = useMutation({
    mutationFn: (r: boolean) => api.editLearning(item.id, { retire: r }),
    onSuccess: refresh,
  });
  const real = item.evidence.filter((e) => e.kind === 'real').length;
  return (
    <li
      data-testid="learning-card"
      className="flex flex-col gap-2 rounded-xl border border-border bg-surface p-4"
    >
      <div className="flex flex-wrap items-center gap-2">
        <Badge tone={STATUS_TONE[item.status]} data-testid="learning-status">
          {t(`library.status.${item.status}`)}
        </Badge>
        <Badge tone={item.source === 'real' ? 'accent' : 'neutral'}>
          {t(`library.source.${item.source}`)}
        </Badge>
        <span className="ms-auto text-xs text-muted">{fmtDate(item.created)}</span>
      </div>
      {editing ? (
        <div className="flex flex-col gap-2">
          <Textarea
            value={text}
            onChange={(e) => setText(e.target.value)}
            aria-label={t('library.statement')}
            data-testid="learning-edit"
          />
          <div className="flex gap-2">
            <Button size="sm" disabled={!text.trim() || save.isPending} onClick={() => save.mutate()}>
              {t('common.save')}
            </Button>
            <Button size="sm" variant="ghost" onClick={() => setEditing(false)}>
              {t('common.cancel')}
            </Button>
          </div>
        </div>
      ) : (
        <p className="text-sm leading-relaxed" dir="auto">
          {item.statement}
        </p>
      )}
      <ScopeChips scope={item.scope} />
      <p className="text-xs text-muted">
        {item.status === 'hypothesis'
          ? t('library.hypNote')
          : t('library.evidenceNote', { count: real })}
      </p>
      {(save.isError || retire.isError) && (
        <Message tone="danger">{errorText(save.error ?? retire.error, t('library.failed'))}</Message>
      )}
      <div className="flex gap-2">
        {!editing && item.status !== 'retired' && (
          <Button size="sm" variant="secondary" onClick={() => setEditing(true)}>
            {t('library.edit')}
          </Button>
        )}
        <Button
          size="sm"
          variant="ghost"
          data-testid="learning-retire"
          disabled={retire.isPending}
          onClick={() => retire.mutate(item.status === 'retired' ? false : true)}
        >
          {item.status === 'retired' ? t('library.restore') : t('library.retire')}
        </Button>
      </div>
    </li>
  );
}

function ProposalCard({ p }: { p: PlaybookProposal }) {
  const { t } = useTranslation();
  const qc = useQueryClient();
  const decide = useMutation({
    mutationFn: (a: 'approve' | 'reject') => api.decideProposal(p.id, a),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ['proposals'] }),
  });
  return (
    <li data-testid="proposal-card" className="rounded-xl border border-border bg-surface p-4">
      <p className="text-sm font-medium" dir="auto">
        {p.plain}
      </p>
      {p.reason && <p className="mt-1 text-sm text-muted">{p.reason}</p>}
      <details className="mt-2 text-sm">
        <summary className="cursor-pointer text-accent-ink">{t('library.details')}</summary>
        <p className="mt-2 text-xs text-muted">{t('library.detailsBody', { role: p.role })}</p>
        <pre
          dir="ltr"
          className="mt-2 max-h-56 overflow-auto rounded-lg bg-surface-2 p-3 text-xs leading-relaxed"
        >
          {p.diff || p.rule}
        </pre>
      </details>
      {p.status === 'pending' ? (
        <div className="mt-3 flex gap-2">
          <Button size="sm" data-testid="proposal-approve" disabled={decide.isPending} onClick={() => decide.mutate('approve')}>
            {t('library.approve')}
          </Button>
          <Button size="sm" variant="secondary" data-testid="proposal-reject" disabled={decide.isPending} onClick={() => decide.mutate('reject')}>
            {t('library.reject')}
          </Button>
        </div>
      ) : (
        <p className="mt-3 text-xs text-muted">
          {p.status === 'approved'
            ? p.commit
              ? t('library.approvedCommit', { commit: p.commit })
              : t('library.approvedSaved')
            : t('library.rejected')}
        </p>
      )}
      {decide.isError && (
        <Message tone="danger" className="mt-3">
          {errorText(decide.error, t('library.failed'))}
        </Message>
      )}
    </li>
  );
}

function Priors() {
  const { t } = useTranslation();
  const qc = useQueryClient();
  const q = useQuery({ queryKey: ['priors'], queryFn: api.priors });
  const [confirm, setConfirm] = useState(false);
  const reset = useMutation({
    mutationFn: api.resetPriors,
    onSuccess: () => {
      setConfirm(false);
      void qc.invalidateQueries({ queryKey: ['priors'] });
    },
  });
  const rows = q.data?.learned ?? [];
  return (
    <Section title={t('library.priorsTitle')} testId="priors-section">
      <p className="mb-3 text-sm text-muted">{t('library.priorsBody')}</p>
      {rows.length === 0 ? (
        <p className="text-sm text-muted">{t('library.priorsNone')}</p>
      ) : (
        <>
          <ul className="flex flex-col gap-2 text-sm">
            {rows.map((r) => {
              const k = METRIC_KINDS[r.metric] ?? 'count';
              return (
                <li key={`${r.platform}-${r.metric}`}>
                  <span className="font-medium">
                    {platformName(plainT, r.platform, en.platforms)} · {plainT(`real.metric.${r.metric}`)}
                  </span>
                  <span className="block text-muted">
                    {t('library.priorRow', {
                      a: fmtNum(r.benchmark.p10, k),
                      b: fmtNum(r.benchmark.p90, k),
                      c: fmtNum(r.learned.p10, k),
                      d: fmtNum(r.learned.p90, k),
                      n: r.campaigns,
                    })}
                  </span>
                </li>
              );
            })}
          </ul>
          <div className="mt-4">
            {confirm ? (
              <span className="flex items-center gap-2 text-sm">
                {t('library.resetAsk')}
                <Button size="sm" variant="danger" data-testid="priors-reset-yes" onClick={() => reset.mutate()}>
                  {t('library.resetYes')}
                </Button>
                <Button size="sm" variant="ghost" onClick={() => setConfirm(false)}>
                  {t('common.cancel')}
                </Button>
              </span>
            ) : (
              <Button size="sm" variant="secondary" data-testid="priors-reset" onClick={() => setConfirm(true)}>
                {t('library.reset')}
              </Button>
            )}
          </div>
        </>
      )}
    </Section>
  );
}

export function LearningsPage() {
  const { t } = useTranslation();
  const [status, setStatus] = useState('');
  const [source, setSource] = useState('');
  const [search, setSearch] = useState('');
  const list = useQuery({
    queryKey: ['learnings', status, source, search],
    queryFn: () => api.learnings({ status, source, q: search }),
  });
  const props = useQuery({ queryKey: ['proposals'], queryFn: api.proposals });
  const pending = (props.data?.items ?? []).filter((p) => p.status === 'pending');
  const decided = (props.data?.items ?? []).filter((p) => p.status !== 'pending');

  return (
    <div className="flex flex-col gap-6">
      <div>
        <h1 className="text-2xl font-semibold" tabIndex={-1}>
          {t('library.title')}
        </h1>
        <p className="mt-1 max-w-3xl text-sm leading-relaxed text-muted">{t('library.intro')}</p>
      </div>

      <Section title={t('library.proposalsTitle')} testId="proposals-section">
        <p className="mb-3 text-sm text-muted">{t('library.proposalsBody')}</p>
        {props.isPending ? (
          <Skeleton className="h-16" />
        ) : pending.length === 0 ? (
          <p className="text-sm text-muted">{t('library.proposalsNone')}</p>
        ) : (
          <ul className="flex flex-col gap-3">
            {pending.map((p) => (
              <ProposalCard key={p.id} p={p} />
            ))}
          </ul>
        )}
        {decided.length > 0 && (
          <details className="mt-4 text-sm">
            <summary className="cursor-pointer text-muted">
              {t('library.decided', { count: decided.length })}
            </summary>
            <ul className="mt-3 flex flex-col gap-3">
              {decided.map((p) => (
                <ProposalCard key={p.id} p={p} />
              ))}
            </ul>
          </details>
        )}
      </Section>

      <Section title={t('library.listTitle')} testId="library-list">
        <div className="mb-4 flex flex-wrap gap-3">
          <Select
            aria-label={t('library.filterStatus')}
            data-testid="filter-status"
            className="w-44"
            value={status}
            onChange={(e) => setStatus(e.target.value)}
          >
            {STATUSES.map((s) => (
              <option key={s} value={s}>
                {s ? t(`library.status.${s}`) : t('library.allStatuses')}
              </option>
            ))}
          </Select>
          <Select
            aria-label={t('library.filterSource')}
            className="w-52"
            value={source}
            onChange={(e) => setSource(e.target.value)}
          >
            <option value="">{t('library.allSources')}</option>
            <option value="sim">{t('library.source.sim')}</option>
            <option value="real">{t('library.source.real')}</option>
          </Select>
          <Input
            type="search"
            aria-label={t('library.search')}
            placeholder={t('library.search')}
            className="w-64"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
        </div>
        {list.isPending ? (
          <Skeleton className="h-24" />
        ) : list.isError ? (
          <ErrorMessage
            message={errorText(list.error, t('errors.loadFailed'))}
            onRetry={() => void list.refetch()}
            retryLabel={t('common.retry')}
          />
        ) : list.data.items.length === 0 ? (
          <EmptyState title={t('learnings.noneTitle')} body={t('learnings.noneBody')} />
        ) : (
          <ul className="flex flex-col gap-3">
            {list.data.items.map((i) => (
              <LearningCard key={i.id} item={i} />
            ))}
          </ul>
        )}
      </Section>

      <Priors />
    </div>
  );
}
