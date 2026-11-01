// First-run setup: Welcome → Hardware → AI engine → AI models → Voice → Cloud keys → Done.
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useEffect, useRef, useState, type ReactNode, type RefObject } from 'react';
import { useTranslation } from 'react-i18next';
import { useNavigate } from 'react-router-dom';
import { CloudKeys } from '../components/CloudKeys';
import { InstallEngine } from '../components/InstallEngine';
import { PresetPicker } from '../components/PresetPicker';
import { AddOnDownload } from './campaign/VideoPanel';
import { useStartEngine } from '../lib/useStartEngine';
import {
  IconArrowLeft,
  IconArrowRight,
  IconCheck,
  IconCpu,
  IconDisk,
  IconMemory,
} from '../components/icons';
import { Badge } from '../components/ui/badge';
import { Button } from '../components/ui/button';
import { Card } from '../components/ui/card';
import { ErrorMessage, Message, Skeleton } from '../components/ui/misc';
import { Progress } from '../components/ui/progress';
import { useToast } from '../components/ui/toast';
import { api, eventSource, token } from '../lib/api';
import { downloadEtaSeconds, fmtGB } from '../lib/format';
import { errorText, keys, useSystem } from '../lib/queries';
import type { PullEvent, SystemInfo } from '../lib/types';
import { cn, safeId } from '../lib/utils';

const STEPS = ['welcome', 'hardware', 'engine', 'models', 'voice', 'keys', 'done'] as const;
type Step = (typeof STEPS)[number];

export function SetupPage() {
  const { t } = useTranslation();
  const sys = useSystem(5000);
  const [step, setStep] = useState<Step>('welcome');
  const i = STEPS.indexOf(step);
  const headingRef = useRef<HTMLHeadingElement>(null);

  useEffect(() => {
    headingRef.current?.focus();
  }, [step]);

  return (
    <div className="mx-auto flex max-w-3xl flex-col gap-6">
      <div>
        <p className="text-sm text-muted">{t('setup.title')}</p>
        <ol
          className="mt-3 flex flex-wrap gap-2"
          aria-label={t('setup.progress', { n: i + 1, total: STEPS.length })}
        >
          {STEPS.map((s, k) => (
            <li
              key={s}
              aria-current={s === step ? 'step' : undefined}
              className={cn(
                'flex items-center gap-2 rounded-full px-3 py-1 text-sm',
                k < i && 'bg-ok-soft text-ok',
                k === i && 'bg-accent text-accent-text',
                k > i && 'bg-surface-2 text-muted',
              )}
            >
              <span className="grid size-5 place-items-center rounded-full bg-black/5 text-xs font-semibold">
                {k < i ? <IconCheck className="size-3.5" /> : k + 1}
              </span>
              {t(`setup.steps.${s}`)}
            </li>
          ))}
        </ol>
        <p className="sr-only" aria-live="polite">
          {t('setup.progress', { n: i + 1, total: STEPS.length })}
        </p>
      </div>

      <Card className="p-6 sm:p-8">
        {sys.isPending ? (
          <div className="flex flex-col gap-3">
            <Skeleton className="h-7 w-1/2" />
            <Skeleton className="h-4 w-full" />
            <Skeleton className="h-4 w-4/5" />
          </div>
        ) : sys.isError ? (
          <ErrorMessage
            message={errorText(sys.error, t('errors.loadFailed'))}
            onRetry={() => void sys.refetch()}
            retryLabel={t('common.retry')}
          />
        ) : (
          <>
            {step === 'welcome' && <Welcome headingRef={headingRef} />}
            {step === 'hardware' && <Hardware sys={sys.data} headingRef={headingRef} />}
            {step === 'engine' && <Engine sys={sys.data} headingRef={headingRef} />}
            {step === 'models' && <Models sys={sys.data} headingRef={headingRef} />}
            {step === 'voice' && <Voice headingRef={headingRef} />}
            {step === 'keys' && (
              <div className="flex flex-col gap-5">
                <Heading headingRef={headingRef}>{t('setup.keys.heading')}</Heading>
                <p className="max-w-prose leading-relaxed text-muted">{t('setup.keys.body')}</p>
                <CloudKeys testPrefix="setup-key" />
              </div>
            )}
            {step === 'done' && <Done headingRef={headingRef} />}
          </>
        )}
      </Card>

      {step !== 'done' && (
        <div className="flex justify-between gap-3">
          <Button
            variant="secondary"
            data-testid="setup-back"
            disabled={i === 0}
            onClick={() => setStep(STEPS[Math.max(0, i - 1)])}
          >
            <IconArrowLeft /> {t('common.back')}
          </Button>
          <Button
            data-testid="setup-next"
            onClick={() => setStep(STEPS[Math.min(STEPS.length - 1, i + 1)])}
          >
            {t('common.next')} <IconArrowRight />
          </Button>
        </div>
      )}
      {step === 'done' && (
        <div className="flex justify-start">
          <Button variant="ghost" data-testid="setup-back" onClick={() => setStep('keys')}>
            <IconArrowLeft /> {t('common.back')}
          </Button>
        </div>
      )}
    </div>
  );
}

type HRef = { headingRef: RefObject<HTMLHeadingElement | null> };

function Heading({ headingRef, children }: HRef & { children: ReactNode }) {
  return (
    <h1 ref={headingRef} tabIndex={-1} className="text-2xl font-semibold text-text outline-none">
      {children}
    </h1>
  );
}

function Welcome({ headingRef }: HRef) {
  const { t } = useTranslation();
  const points = ['private', 'free', 'honest'] as const;
  return (
    <div className="flex flex-col gap-4">
      <Heading headingRef={headingRef}>{t('setup.welcome.heading')}</Heading>
      <p className="max-w-prose leading-relaxed text-muted">{t('setup.welcome.body')}</p>
      <ul className="flex flex-col gap-2">
        {points.map((p) => (
          <li key={p} className="flex items-start gap-2">
            <IconCheck className="mt-0.5 size-5 shrink-0 text-ok" />
            <span>{t(`setup.welcome.points.${p}`)}</span>
          </li>
        ))}
      </ul>
      <p className="text-sm text-muted">{t('setup.welcome.time')}</p>
    </div>
  );
}

function Stat({
  icon,
  label,
  value,
  sub,
}: {
  icon: ReactNode;
  label: string;
  value: string;
  sub?: string;
}) {
  return (
    <div className="flex items-start gap-3 rounded-xl border border-border bg-surface-2 p-4">
      <span className="text-2xl text-accent-ink">{icon}</span>
      <div>
        <p className="text-sm text-muted">{label}</p>
        <p className="text-lg font-semibold">{value}</p>
        {sub && <p className="text-xs text-muted">{sub}</p>}
      </div>
    </div>
  );
}

function Hardware({ sys, headingRef }: HRef & { sys: SystemInfo }) {
  const { t } = useTranslation();
  const qc = useQueryClient();
  const toast = useToast();
  const hw = sys.hardware;
  const [preset, setPreset] = useState(sys.settings.preset || hw.recommended_preset);
  const save = useMutation({
    mutationFn: (p: string) => api.saveSettings({ preset: p }),
    onSuccess: () => void qc.invalidateQueries({ queryKey: keys.system }),
    onError: () => toast(t('setup.hardware.saveFailed'), 'danger'),
  });
  const rec = sys.presets[hw.recommended_preset];
  return (
    <div className="flex flex-col gap-5">
      <Heading headingRef={headingRef}>{t('setup.hardware.heading')}</Heading>
      <p className="text-muted">{t('setup.hardware.body')}</p>
      <div className="grid gap-3 sm:grid-cols-3">
        <Stat
          icon={<IconMemory />}
          label={t('setup.hardware.ram')}
          value={t('setup.hardware.ramValue', { n: Math.round(hw.ram_gb) })}
          sub={t('setup.hardware.ramFree', { n: Math.round(hw.ram_free_gb) })}
        />
        <Stat
          icon={<IconCpu />}
          label={t('setup.hardware.cores')}
          value={t('setup.hardware.coresValue', { n: hw.cores })}
          sub={t('setup.hardware.threads', { n: hw.threads })}
        />
        <Stat
          icon={<IconDisk />}
          label={t('setup.hardware.disk')}
          value={t('setup.hardware.diskValue', { n: Math.round(hw.disk_free_gb) })}
        />
      </div>
      <Message
        tone="info"
        title={`${t('setup.hardware.recommended')}: ${rec?.label ?? hw.recommended_preset}`}
      >
        {hw.reason}
      </Message>
      <div className="flex flex-col gap-2">
        <h2 className="font-semibold">{t('setup.hardware.pickHeading')}</h2>
        <p className="text-sm text-muted">{t('setup.hardware.pickHint')}</p>
        <PresetPicker
          sys={sys}
          value={preset}
          testPrefix="setup-preset-"
          onPick={(p) => {
            setPreset(p);
            save.mutate(p);
          }}
        />
      </div>
    </div>
  );
}

function Engine({ sys, headingRef }: HRef & { sys: SystemInfo }) {
  const { t } = useTranslation();
  const qc = useQueryClient();
  const start = useStartEngine();
  const o = sys.ollama;
  return (
    <div className="flex flex-col gap-5">
      <Heading headingRef={headingRef}>{t('setup.engine.heading')}</Heading>
      <p className="max-w-prose leading-relaxed text-muted">{t('setup.engine.body')}</p>
      {o.running ? (
        <Message tone="ok" testId="setup-engine-ok">
          <span className="flex items-center gap-2">
            <IconCheck className="size-5" /> {t('setup.engine.running')}
            {o.version && (
              <span className="text-xs opacity-80">
                {t('setup.engine.version', { v: o.version })}
              </span>
            )}
          </span>
        </Message>
      ) : o.installed ? (
        <Message
          tone="warn"
          title={t('setup.engine.stopped')}
          action={
            <Button
              data-testid="setup-start-engine"
              onClick={() => start.mutate()}
              disabled={start.isPending}
            >
              {start.isPending ? t('engine.starting') : t('setup.engine.start')}
            </Button>
          }
        />
      ) : (
        <div className="flex flex-col gap-3">
          <Message tone="warn" title={t('setup.engine.notInstalled')}>
            {t('setup.engine.notInstalledSteps')}
          </Message>
          <InstallEngine />
          <div className="flex flex-wrap gap-2">
            <Button
              variant="ghost"
              data-testid="setup-get-engine"
              onClick={() => window.open(o.download_page, '_blank', 'noopener')}
            >
              {t('setup.engine.get')}
            </Button>
            <Button
              variant="secondary"
              onClick={() => void qc.invalidateQueries({ queryKey: keys.system })}
            >
              {t('setup.engine.checkAgain')}
            </Button>
          </div>
        </div>
      )}
    </div>
  );
}

function Models({ sys, headingRef }: HRef & { sys: SystemInfo }) {
  const { t } = useTranslation();
  const o = sys.ollama;
  const required = o.required.length ? o.required : o.missing;
  return (
    <div className="flex flex-col gap-5">
      <Heading headingRef={headingRef}>{t('setup.models.heading')}</Heading>
      <p className="max-w-prose leading-relaxed text-muted">{t('setup.models.body')}</p>
      {!o.running && <Message tone="warn">{t('setup.models.engineFirst')}</Message>}
      {o.missing.length === 0 && (
        <Message tone="ok" testId="setup-models-ok">
          <span className="flex items-center gap-2">
            <IconCheck className="size-5" /> {t('setup.models.allReady')}
          </span>
        </Message>
      )}
      <ul className="flex flex-col gap-3">
        {required.map((m) => (
          <ModelRow key={m} model={m} missing={o.missing.includes(m)} disabled={!o.running} />
        ))}
      </ul>
      {o.missing.length > 0 && <p className="text-sm text-muted">{t('setup.models.skipNote')}</p>}
    </div>
  );
}

function Voice({ headingRef }: HRef) {
  const { t } = useTranslation();
  const m = useQuery({ queryKey: ['videoModels'], queryFn: api.videoModels });
  return (
    <div className="flex flex-col gap-5">
      <Heading headingRef={headingRef}>{t('setup.voice.heading')}</Heading>
      <p className="max-w-prose leading-relaxed text-muted">{t('setup.voice.body')}</p>
      {!m.data ? (
        <Skeleton className="h-16" />
      ) : m.data.voice.installed ? (
        <div className="flex flex-col gap-3" data-testid="setup-voice-ok">
          <Message tone="ok">
            <span className="flex items-center gap-2">
              <IconCheck className="size-5" /> {t('setup.voice.ready')}
            </span>
          </Message>
          <div className="flex flex-wrap items-center gap-2 text-sm">
            <span className="text-muted">{t('setup.voice.play')}</span>
            <audio
              controls
              preload="none"
              src={`/api/video/voice-sample?token=${encodeURIComponent(token)}`}
              className="h-8"
              data-testid="setup-voice-sample"
            />
          </div>
        </div>
      ) : (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-border p-4">
          <div className="max-w-md">
            <p className="font-medium">{t('video.addon.voice.title')}</p>
            <p className="text-sm text-muted">{t('setup.voice.optional')}</p>
          </div>
          <AddOnDownload
            name="voice"
            sizeMb={m.data.voice.size_mb}
            onDone={() => void m.refetch()}
          />
        </div>
      )}
    </div>
  );
}

export function ModelRow({
  model,
  missing,
  disabled,
  update = false,
}: {
  model: string;
  missing: boolean;
  disabled: boolean;
  /** Settings -> Model updates: offer a re-pull (Ollama only fetches what changed). */
  update?: boolean;
}) {
  const { t } = useTranslation();
  const qc = useQueryClient();
  const [state, setState] = useState<'idle' | 'running' | 'failed' | 'done'>('idle');
  const [ev, setEv] = useState<PullEvent | null>(null);
  const [eta, setEta] = useState<number | null>(null);
  const esRef = useRef<EventSource | null>(null);
  const startRef = useRef<{ at: number; completed: number; total: number } | null>(null);

  useEffect(() => () => esRef.current?.close(), []);

  const begin = () => {
    esRef.current?.close();
    setState('running');
    setEv(null);
    setEta(null);
    startRef.current = null;
    const es = eventSource(`/api/ollama/pull?model=${encodeURIComponent(model)}`);
    esRef.current = es;
    es.onmessage = (m) => {
      let d: PullEvent;
      try {
        d = JSON.parse(m.data) as PullEvent;
      } catch {
        return;
      }
      if (d.error || d.status === 'error') {
        es.close();
        setState('failed');
        return;
      }
      if (d.total && d.completed !== undefined) {
        const now = Date.now();
        if (!startRef.current || startRef.current.total !== d.total)
          startRef.current = { at: now, completed: d.completed, total: d.total };
        setEta(
          downloadEtaSeconds(
            d.completed,
            d.total,
            startRef.current.at,
            now,
            startRef.current.completed,
          ),
        );
      }
      setEv(d);
      if (d.done || d.status === 'success') {
        es.close();
        setState('done');
        void qc.invalidateQueries({ queryKey: keys.system });
      }
    };
    es.onerror = () => {
      es.close();
      setState((s) => (s === 'done' ? s : 'failed'));
    };
  };

  const ready = update ? state === 'done' : !missing || state === 'done';
  const pct = ev?.percent ?? (ev?.total ? ((ev.completed ?? 0) / ev.total) * 100 : 0);
  const etaText =
    eta === null
      ? ''
      : eta < 90
        ? t('time.secondsLeft', { n: Math.round(eta) })
        : t('time.minutesLeftShort', { n: Math.round(eta / 60) });

  return (
    <li className="flex flex-col gap-2 rounded-xl border border-border p-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <span className="font-medium" dir="ltr">
          {model}
        </span>
        {ready ? (
          <Badge tone="ok" data-testid={`model-ready-${safeId(model)}`}>
            <IconCheck className="size-3.5" />{' '}
            {update ? t('settings.models.upToDate') : t('setup.models.ready')}
          </Badge>
        ) : state === 'running' ? (
          <span className="text-sm text-muted">{t('setup.models.downloading')}</span>
        ) : (
          <Button
            size="sm"
            data-testid={`${update ? 'settings-update' : 'setup-download'}-${safeId(model)}`}
            onClick={begin}
            disabled={disabled}
            variant={update ? 'secondary' : undefined}
          >
            {state === 'failed'
              ? t('setup.models.retry')
              : update
                ? t('settings.models.check')
                : t('setup.models.download')}
          </Button>
        )}
      </div>
      {state === 'running' && (
        <div className="flex flex-col gap-1">
          <Progress
            value={pct}
            label={model}
            testId={`setup-progress-${safeId(model)}`}
            valueText={`${Math.round(pct)}%`}
          />
          <p className="text-xs text-muted tabular-nums">
            {ev?.total
              ? `${t('setup.models.progress', { pct: Math.round(pct), size: fmtGB(ev.total) })}${etaText ? ` · ${etaText}` : ''}`
              : t('setup.models.preparing')}
          </p>
        </div>
      )}
      {state === 'failed' && (
        <p className="text-sm text-danger">{ev?.message ?? t('setup.models.failed')}</p>
      )}
    </li>
  );
}

function Done({ headingRef }: HRef) {
  const { t } = useTranslation();
  const qc = useQueryClient();
  const navigate = useNavigate();
  const toast = useToast();
  const finish = async () => {
    await api.firstRunDone();
    void qc.invalidateQueries({ queryKey: keys.system });
  };
  useEffect(() => {
    void api.firstRunDone().catch(() => undefined);
  }, []);
  const demo = useMutation({
    mutationFn: async () => {
      await finish();
      return api.demo();
    },
    onSuccess: (c) => {
      void qc.invalidateQueries({ queryKey: keys.campaigns });
      navigate(`/campaign/${c.id}`);
    },
    onError: (e) => toast(errorText(e, t('home.demoFailed')), 'danger'),
  });
  const create = useMutation({
    mutationFn: async () => {
      await finish();
      return api.createCampaign();
    },
    onSuccess: (c) => {
      void qc.invalidateQueries({ queryKey: keys.campaigns });
      navigate(`/new/${c.id}`);
    },
    onError: (e) => toast(errorText(e, t('setup.done.failed')), 'danger'),
  });
  return (
    <div className="flex flex-col items-start gap-4">
      <span className="grid size-12 place-items-center rounded-full bg-ok-soft text-ok">
        <IconCheck className="size-7" />
      </span>
      <Heading headingRef={headingRef}>{t('setup.done.heading')}</Heading>
      <p className="max-w-prose leading-relaxed text-muted">{t('setup.done.body')}</p>
      <div className="flex flex-wrap gap-3">
        <Button
          size="lg"
          data-testid="setup-demo"
          onClick={() => demo.mutate()}
          disabled={demo.isPending}
        >
          {demo.isPending ? t('home.demoOpening') : t('setup.done.demo')}
        </Button>
        <Button
          size="lg"
          variant="secondary"
          data-testid="setup-finish"
          onClick={() => create.mutate()}
          disabled={create.isPending}
        >
          {create.isPending ? t('home.creating') : t('setup.done.start')}
        </Button>
      </div>
    </div>
  );
}
