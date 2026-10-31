// Live run view: org chart of agents, activity feed, progress and controls.
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useEffect, useMemo, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { plainT } from '../../i18n';
import { Avatar } from '../../components/Avatar';
import { IconChevron, IconPause, IconPlay, IconX } from '../../components/icons';
import { AgentStateChip } from '../../components/StatusChip';
import { Button } from '../../components/ui/button';
import { Card } from '../../components/ui/card';
import { Dialog } from '../../components/ui/dialog';
import { Message, Skeleton } from '../../components/ui/misc';
import { Progress } from '../../components/ui/progress';
import { useToast } from '../../components/ui/toast';
import { deriveAgents, maxProgress, type AgentView } from '../../lib/agentStatus';
import { api } from '../../lib/api';
import { humanize, minutesLeftText, timeLeftMinutes } from '../../lib/format';
import { errorText, isEngineError, keys, useEstimate } from '../../lib/queries';
import type { CampaignDetail, ProgressEvent } from '../../lib/types';
import { useCampaignEvents } from '../../lib/useCampaignEvents';
import { useStartEngine } from '../../lib/useStartEngine';
import { cn } from '../../lib/utils';
import en from '../../locales/en.json';

const ROLE_KEYS = en.campaign.roles;

function useNow(ms: number) {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const h = window.setInterval(() => setNow(Date.now()), ms);
    return () => window.clearInterval(h);
  }, [ms]);
  return now;
}

export function TeamAtWork({
  campaign: c,
  readOnly,
}: {
  campaign: CampaignDetail;
  readOnly: boolean;
}) {
  const { t } = useTranslation();
  const events = useCampaignEvents(c.id, !readOnly);
  const team = useQuery({
    queryKey: keys.team(c.team_preset),
    queryFn: () => api.team(c.team_preset),
    staleTime: Infinity,
  });
  const agents = useMemo(
    () => deriveAgents(team.data?.agents ?? [], events.all, c.status, events.streams),
    [team.data, events.all, c.status, events.streams],
  );
  const lead =
    agents.find((a) => !a.isCode && a.id === 'account_director') ?? agents.find((a) => !a.isCode);
  const rest = agents.filter((a) => a !== lead && !a.isCode);
  const code = agents.filter((a) => a.isCode);
  const titles = useMemo(() => Object.fromEntries(agents.map((a) => [a.id, a])), [agents]);

  return (
    <div className="flex flex-col gap-6">
      {!readOnly && <RunControls campaign={c} events={events.all} />}
      <div className="grid gap-6 xl:grid-cols-[1fr_20rem]">
        <section aria-labelledby="org-h" className="min-w-0">
          <h2 id="org-h" className="mb-3 text-lg font-semibold">
            {t('campaign.orgChart')}
            {team.data && (
              <span className="ms-2 text-sm font-normal text-muted">
                {t('campaign.teamSubtitle', {
                  count: team.data.agents.length,
                  preset:
                    c.preset in en.presets
                      ? t(`presets.${c.preset as keyof typeof en.presets}`)
                      : humanize(c.preset),
                })}
              </span>
            )}
          </h2>
          {team.isPending ? (
            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
              {[0, 1, 2, 3, 4, 5].map((k) => (
                <Skeleton key={k} className="h-28" />
              ))}
            </div>
          ) : (
            <div className="flex flex-col items-stretch gap-3">
              {lead && (
                <div className="flex flex-col items-center">
                  <div className="w-full max-w-sm">
                    <AgentCard a={lead} />
                  </div>
                  <span className="h-4 w-px bg-border-strong" aria-hidden="true" />
                </div>
              )}
              <ul className="grid gap-3 border-t border-border-strong pt-4 sm:grid-cols-2 lg:grid-cols-3">
                {rest.map((a) => (
                  <li key={a.id}>
                    <AgentCard a={a} />
                  </li>
                ))}
              </ul>
              {code.length > 0 && (
                <ul className="mt-1 flex flex-wrap gap-2">
                  {code.map((a) => (
                    <li key={a.id}>
                      <CodeNode a={a} />
                    </li>
                  ))}
                </ul>
              )}
            </div>
          )}
        </section>
        <ActivityFeed events={events.feed} loaded={events.loaded} titles={titles} />
      </div>
      {!readOnly && <p className="text-sm text-muted">{t('campaign.closeNote')}</p>}
    </div>
  );
}

function rolesText(roles: string[]): string {
  return roles
    .map((r) =>
      r in ROLE_KEYS ? ROLE_KEYS[r as keyof typeof ROLE_KEYS] : humanize(r).toLowerCase(),
    )
    .join(', ');
}

function AgentCard({ a }: { a: AgentView }) {
  const { t } = useTranslation();
  const [open, setOpen] = useState(false);
  const boxRef = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (open && boxRef.current) boxRef.current.scrollTop = boxRef.current.scrollHeight;
  }, [open, a.stream]);
  const active = a.state === 'working' || a.state === 'reviewing';
  return (
    <div
      data-testid={`agent-${a.id}`}
      data-status={a.state}
      className={cn(
        'flex h-full flex-col gap-2 rounded-xl border bg-surface p-4 shadow-card transition-colors',
        active
          ? 'border-accent'
          : a.state === 'needs_you'
            ? 'border-warn'
            : a.state === 'error'
              ? 'border-danger'
              : 'border-border',
      )}
    >
      <div className="flex items-start gap-3">
        <Avatar kind={a.avatar} label={t('avatar.label', { name: a.title })} />
        <div className="min-w-0 flex-1">
          <p className="font-semibold break-words text-text">{a.title}</p>
          {a.roles.length > 0 && <p className="text-xs text-muted">{rolesText(a.roles)}</p>}
          <div className="mt-1.5">
            <AgentStateChip state={a.state} />
          </div>
        </div>
      </div>
      {a.message && (
        <p className="text-sm leading-relaxed text-text" dir="auto">
          {a.message}
        </p>
      )}
      <button
        type="button"
        data-testid={`agent-stream-${a.id}`}
        aria-expanded={open}
        aria-controls={`stream-${a.id}`}
        onClick={() => setOpen((o) => !o)}
        className="mt-auto inline-flex items-center gap-1 self-start rounded-md text-xs font-medium text-accent-ink hover:underline"
      >
        <IconChevron className={cn('size-3.5 transition-transform', open && 'rotate-180')} />
        {open ? t('campaign.hideStream') : t('campaign.showStream')}
      </button>
      {open && (
        <div
          id={`stream-${a.id}`}
          ref={boxRef}
          role="log"
          aria-label={t('campaign.streamLabel', { name: a.title })}
          className="max-h-48 overflow-y-auto rounded-lg bg-surface-2 p-3 text-sm leading-relaxed whitespace-pre-wrap text-text"
          dir="auto"
        >
          {a.stream || <span className="text-muted">{t('campaign.streamEmpty')}</span>}
        </div>
      )}
    </div>
  );
}

function CodeNode({ a }: { a: AgentView }) {
  const { t } = useTranslation();
  return (
    <div
      data-testid={`agent-${a.id}`}
      data-status={a.state}
      className="flex items-center gap-2 rounded-full border border-dashed border-border-strong bg-surface py-1 ps-1 pe-3"
    >
      <Avatar kind={a.avatar} size="sm" />
      <span className="text-sm font-medium">{a.title}</span>
      <span className="text-xs text-muted">· {t('campaign.codeNode')}</span>
      <AgentStateChip state={a.state} />
    </div>
  );
}

function ActivityFeed({
  events,
  loaded,
  titles,
}: {
  events: ProgressEvent[];
  loaded: boolean;
  titles: Record<string, AgentView>;
}) {
  const { t } = useTranslation();
  const items = [...events].reverse().slice(0, 80);
  return (
    <section aria-labelledby="feed-h" className="min-w-0">
      <h2 id="feed-h" className="mb-3 text-lg font-semibold">
        {t('campaign.activity')}
      </h2>
      <Card className="p-0">
        <ol
          data-testid="activity-feed"
          aria-live="polite"
          aria-relevant="additions"
          className="flex max-h-[32rem] flex-col divide-y divide-border overflow-y-auto"
        >
          {!loaded && (
            <li className="flex flex-col gap-2 p-4">
              <Skeleton className="h-4 w-4/5" />
              <Skeleton className="h-4 w-3/5" />
            </li>
          )}
          {loaded && items.length === 0 && (
            <li className="p-4 text-sm text-muted">{t('campaign.activityEmpty')}</li>
          )}
          {items.map((e) => {
            const a = titles[e.agent];
            return (
              <li key={e.id} className="flex items-start gap-3 p-3">
                <Avatar kind={a?.avatar ?? 'gear'} size="sm" />
                <div className="min-w-0">
                  <p className="text-sm leading-relaxed text-text" dir="auto">
                    {e.message}
                  </p>
                  <p className="text-xs text-muted">
                    {new Date(e.ts * 1000).toLocaleTimeString([], {
                      hour: '2-digit',
                      minute: '2-digit',
                    })}
                  </p>
                </div>
              </li>
            );
          })}
        </ol>
      </Card>
    </section>
  );
}

function RunControls({
  campaign: c,
  events,
}: {
  campaign: CampaignDetail;
  events: ProgressEvent[];
}) {
  const { t } = useTranslation();
  const qc = useQueryClient();
  const toast = useToast();
  const startEngine = useStartEngine();
  const est = useEstimate(c.preset);
  const now = useNow(5000);
  const [confirm, setConfirm] = useState(false);
  const invalidate = () => {
    void qc.invalidateQueries({ queryKey: keys.campaign(c.id) });
    void qc.invalidateQueries({ queryKey: keys.campaigns });
  };
  const onErr = (e: unknown) => toast(errorText(e, t('campaign.actionFailed')), 'danger');
  const pause = useMutation({
    mutationFn: () => api.pause(c.id),
    onSuccess: invalidate,
    onError: onErr,
  });
  const cancel = useMutation({
    mutationFn: () => api.cancel(c.id),
    onSuccess: () => {
      setConfirm(false);
      invalidate();
    },
    onError: onErr,
  });
  const resume = useMutation({
    mutationFn: () => api.start(c.id, { mode: c.mode, preset: c.preset }),
    onSuccess: invalidate,
    onError: onErr,
  });

  const progress = maxProgress(events);
  const started = c.job?.started ?? c.job?.created ?? null;
  const elapsedMin = started ? Math.max(0, (now / 1000 - started) / 60) : 0;
  const left = est.data ? timeLeftMinutes(est.data.minutes, elapsedMin, progress) : null;
  const active = ['queued', 'running', 'needs_you'].includes(c.status);
  const stopped = ['paused', 'error', 'cancelled'].includes(c.status);
  const pct = Math.round(progress * 100);
  const errText = c.job?.error || t('campaign.errorFallback');
  const engineProblem = c.status === 'error' && /ai engine|ollama/i.test(c.job?.error ?? '');

  return (
    <Card className="flex flex-col gap-4 p-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="min-w-0 flex-1">
          <p className="text-sm font-medium">{t('campaign.progressLabel')}</p>
          <p className="text-sm text-muted tabular-nums" aria-live="polite">
            {t('campaign.progressValue', { pct })}
            {c.status === 'running' && left !== null && ` · ${minutesLeftText(plainT, left)}`}
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          {active && (
            <>
              <Button
                variant="secondary"
                data-testid="pause"
                onClick={() => pause.mutate()}
                disabled={pause.isPending}
              >
                <IconPause /> {pause.isPending ? t('campaign.pausing') : t('campaign.pause')}
              </Button>
              <Button variant="secondary" data-testid="cancel" onClick={() => setConfirm(true)}>
                <IconX /> {t('campaign.cancel')}
              </Button>
            </>
          )}
          {stopped && (
            <Button
              data-testid="resume"
              onClick={() => resume.mutate()}
              disabled={resume.isPending}
            >
              <IconPlay /> {c.status === 'paused' ? t('campaign.resume') : t('campaign.retry')}
            </Button>
          )}
        </div>
      </div>
      <Progress
        value={c.status === 'done' ? 100 : pct}
        label={t('campaign.progressLabel')}
        valueText={t('campaign.progressValue', { pct })}
        testId="progress-bar"
      />
      {c.status === 'queued' && (
        <p className="text-sm text-muted">
          {c.queue_ahead
            ? t('campaign.queuedAhead', { count: c.queue_ahead })
            : t('campaign.queuedNote')}
        </p>
      )}
      {c.status === 'paused' && <Message tone="info">{t('campaign.pausedNote')}</Message>}
      {c.status === 'cancelled' && <Message tone="info">{t('campaign.cancelledNote')}</Message>}
      {c.status === 'error' && (
        <Message
          tone="danger"
          title={t('campaign.errorTitle')}
          testId="run-error"
          action={
            <div className="flex flex-wrap gap-2">
              {engineProblem && (
                <Button
                  size="sm"
                  onClick={() => startEngine.mutate()}
                  disabled={startEngine.isPending}
                >
                  {startEngine.isPending ? t('engine.starting') : t('errors.startEngine')}
                </Button>
              )}
              <Button
                size="sm"
                variant="secondary"
                onClick={() => resume.mutate()}
                disabled={resume.isPending}
              >
                {t('campaign.retry')}
              </Button>
            </div>
          }
        >
          {errText}
        </Message>
      )}
      {resume.isError && isEngineError(resume.error) && (
        <Message tone="danger">{t('errors.engineDown')}</Message>
      )}
      <Dialog
        open={confirm}
        onOpenChange={setConfirm}
        title={t('campaign.cancelTitle')}
        description={t('campaign.cancelBody')}
        testId="cancel-dialog"
        footer={
          <>
            <Button variant="secondary" onClick={() => setConfirm(false)}>
              {t('campaign.cancelKeep')}
            </Button>
            <Button
              variant="danger"
              data-testid="cancel-confirm"
              onClick={() => cancel.mutate()}
              disabled={cancel.isPending}
            >
              {t('campaign.cancelConfirm')}
            </Button>
          </>
        }
      />
    </Card>
  );
}
