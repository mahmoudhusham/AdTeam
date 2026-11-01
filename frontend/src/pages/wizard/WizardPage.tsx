// New campaign wizard: 5 steps, autosaved as a draft.
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useCallback, useEffect, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Link, useNavigate, useParams } from 'react-router-dom';
import { IconArrowLeft, IconArrowRight, IconCheck } from '../../components/icons';
import { Button } from '../../components/ui/button';
import { Card } from '../../components/ui/card';
import { Dialog } from '../../components/ui/dialog';
import { ErrorMessage, Message, Skeleton } from '../../components/ui/misc';
import { useToast } from '../../components/ui/toast';
import { api, ApiError } from '../../lib/api';
import { errorText, keys } from '../../lib/queries';
import type { CampaignDetail, Product } from '../../lib/types';
import { cn } from '../../lib/utils';
import { normalizeProduct, validateProduct, WIZARD_STEPS, type WizardStep } from '../../lib/wizard';
import { NotFoundPage } from '../NotFoundPage';
import { AudienceStep, BrandStep, GoalStep, ProductStep } from './steps';
import { ReviewStep } from './ReviewStep';

type SaveState = 'idle' | 'saving' | 'saved' | 'error';
export type Mode = 'guided' | 'autopilot';

export function WizardPage() {
  const { id = '' } = useParams();
  const { t } = useTranslation();
  const q = useQuery({
    queryKey: keys.campaign(id),
    queryFn: () => api.campaign(id),
    staleTime: Infinity,
  });

  if (q.isPending)
    return (
      <div className="mx-auto flex max-w-3xl flex-col gap-4">
        <Skeleton className="h-8 w-1/3" />
        <Skeleton className="h-10 w-full" />
        <Skeleton className="h-96 w-full" />
      </div>
    );
  if (q.isError) {
    if (q.error instanceof ApiError && q.error.status === 404) return <NotFoundPage />;
    return (
      <ErrorMessage
        message={errorText(q.error, t('errors.loadFailed'))}
        onRetry={() => void q.refetch()}
        retryLabel={t('common.retry')}
      />
    );
  }
  if (q.data.status !== 'draft')
    return (
      <Message
        tone="info"
        title={t('wizard.startedAlready')}
        action={
          <Button asChild>
            <Link to={`/campaign/${id}`}>{t('wizard.openCampaign')}</Link>
          </Button>
        }
      />
    );
  return <Wizard campaign={q.data} />;
}

function Wizard({ campaign }: { campaign: CampaignDetail }) {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const qc = useQueryClient();
  const toast = useToast();
  const [product, setProduct] = useState<Product>(() => normalizeProduct(campaign.product));
  const [mode, setMode] = useState<Mode>(campaign.mode === 'autopilot' ? 'autopilot' : 'guided');
  const [preset, setPreset] = useState<string>(campaign.preset || 'balanced');
  const [step, setStep] = useState<WizardStep>('product');
  const [attempted, setAttempted] = useState<Partial<Record<WizardStep, boolean>>>({});
  const [save, setSave] = useState<SaveState>('idle');
  const dirty = useRef(false);
  const latest = useRef({ product, mode, preset });
  const headingRef = useRef<HTMLHeadingElement>(null);

  useEffect(() => {
    latest.current = { product, mode, preset };
  }, [product, mode, preset]);

  const saveNow = useCallback(async () => {
    if (!dirty.current) return;
    dirty.current = false;
    setSave('saving');
    try {
      await api.saveDraft(campaign.id, latest.current);
      setSave('saved');
      void qc.invalidateQueries({ queryKey: keys.campaigns });
    } catch (e) {
      dirty.current = true;
      setSave('error');
      if (e instanceof ApiError && e.status === 409) navigate(`/campaign/${campaign.id}`);
    }
  }, [campaign.id, qc, navigate]);

  // Debounced autosave (~600 ms after the last change).
  useEffect(() => {
    if (!dirty.current) return;
    const h = window.setTimeout(() => void saveNow(), 600);
    return () => window.clearTimeout(h);
  }, [product, mode, preset, saveNow]);

  // Retry failed saves every few seconds.
  useEffect(() => {
    if (save !== 'error') return;
    const h = window.setTimeout(() => void saveNow(), 4000);
    return () => window.clearTimeout(h);
  }, [save, saveNow]);

  // Save when leaving the page.
  useEffect(() => () => void saveNow(), [saveNow]);

  const update = useCallback((patch: Partial<Product>) => {
    dirty.current = true;
    setProduct((p) => ({ ...p, ...patch }));
  }, []);

  const i = WIZARD_STEPS.indexOf(step);
  const go = (s: WizardStep) => {
    setStep(s);
    window.scrollTo({ top: 0 });
    window.setTimeout(() => headingRef.current?.focus(), 0);
  };
  const issues = validateProduct(product);

  // A paid cloud AI model: the server answers 402 with the cost; we ask, then send the yes.
  const [cost, setCost] = useState<{ usd: number; left_usd: number } | null>(null);
  const start = useMutation({
    mutationFn: async (confirmedUsd?: number) => {
      dirty.current = true;
      await saveNow();
      return api.start(campaign.id, {
        mode,
        preset,
        ...(confirmedUsd !== undefined ? { confirmed_usd: confirmedUsd } : {}),
      });
    },
    onSuccess: async () => {
      void qc.invalidateQueries({ queryKey: keys.campaigns });
      // Refresh before navigating: the campaign page redirects drafts back to the wizard,
      // so a stale cached "draft" status would bounce the user back here.
      await qc.refetchQueries({ queryKey: keys.campaign(campaign.id) });
      navigate(`/campaign/${campaign.id}`);
    },
    onError: (e) => {
      const d =
        e instanceof ApiError
          ? (e.data as { needs_confirmation?: boolean; usd: number; left_usd: number } | undefined)
          : undefined;
      if (e instanceof ApiError && e.status === 402 && d?.needs_confirmation) setCost(d);
      else toast(errorText(e, t('wizard.review.startFailed')), 'danger');
    },
  });

  const stepProps = {
    product,
    update,
    showErrors: Boolean(attempted[step]),
    issues,
    campaignId: campaign.id,
  };

  return (
    <div className="mx-auto flex max-w-3xl flex-col gap-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <p className="text-sm text-muted">{t('wizard.title')}</p>
          <h1 ref={headingRef} tabIndex={-1} className="text-2xl font-semibold outline-none">
            {t(`wizard.steps.${step}`)}
          </h1>
        </div>
        <SavedIndicator state={save} />
      </div>

      <nav aria-label={t('wizard.stepOf', { n: i + 1, total: WIZARD_STEPS.length })}>
        <ol className="grid grid-cols-5 gap-2">
          {WIZARD_STEPS.map((s, k) => (
            <li key={s}>
              <button
                type="button"
                onClick={() => go(s)}
                aria-current={s === step ? 'step' : undefined}
                data-testid={`wizard-step-${s}`}
                className="flex w-full flex-col items-start gap-1.5 text-start"
              >
                <span
                  className={cn('h-1.5 w-full rounded-full', k <= i ? 'bg-accent' : 'bg-surface-2')}
                />
                <span
                  className={cn(
                    'text-xs font-medium',
                    s === step ? 'text-accent-ink' : 'text-muted',
                  )}
                >
                  <span className="sr-only">
                    {t('wizard.stepOf', { n: k + 1, total: WIZARD_STEPS.length })}:{' '}
                  </span>
                  {t(`wizard.steps.${s}`)}
                </span>
              </button>
            </li>
          ))}
        </ol>
      </nav>

      <Card className="p-5 sm:p-7">
        {step === 'product' && <ProductStep {...stepProps} />}
        {step === 'audience' && <AudienceStep {...stepProps} />}
        {step === 'goal' && <GoalStep {...stepProps} />}
        {step === 'brand' && <BrandStep {...stepProps} />}
        {step === 'review' && (
          <ReviewStep
            product={product}
            issues={issues}
            mode={mode}
            preset={preset}
            onMode={(m) => {
              dirty.current = true;
              setMode(m);
            }}
            onPreset={(p) => {
              dirty.current = true;
              setPreset(p);
            }}
            onGo={go}
            onStart={() => start.mutate(undefined)}
            starting={start.isPending}
          />
        )}
      </Card>

      <div className="flex justify-between gap-3">
        <Button
          variant="secondary"
          data-testid="wizard-back"
          disabled={i === 0}
          onClick={() => go(WIZARD_STEPS[Math.max(0, i - 1)])}
        >
          <IconArrowLeft /> {t('common.back')}
        </Button>
        {step !== 'review' && (
          <Button
            data-testid="wizard-next"
            onClick={() => {
              setAttempted((a) => ({ ...a, [step]: true }));
              void saveNow();
              go(WIZARD_STEPS[Math.min(WIZARD_STEPS.length - 1, i + 1)]);
            }}
          >
            {t('common.next')} <IconArrowRight />
          </Button>
        )}
      </div>
      <Dialog
        open={Boolean(cost)}
        onOpenChange={(o) => !o && setCost(null)}
        title={t('wizard.review.paidTitle')}
        description={t('wizard.review.paidBody', {
          usd: cost?.usd.toFixed(2) ?? '',
          left: cost?.left_usd.toFixed(2) ?? '',
        })}
        testId="paid-run-confirm"
        footer={
          <>
            <Button variant="ghost" onClick={() => setCost(null)}>
              {t('common.cancel')}
            </Button>
            <Button
              data-testid="paid-run-yes"
              onClick={() => {
                const usd = cost?.usd;
                setCost(null);
                start.mutate(usd);
              }}
            >
              {t('wizard.review.paidYes', { usd: cost?.usd.toFixed(2) ?? '' })}
            </Button>
          </>
        }
      />
    </div>
  );
}

function SavedIndicator({ state }: { state: SaveState }) {
  const { t } = useTranslation();
  return (
    <p
      data-testid="saved-indicator"
      data-state={state}
      aria-live="polite"
      className={cn(
        'flex items-center gap-1.5 text-sm',
        state === 'error' ? 'text-warn' : 'text-muted',
      )}
    >
      {state === 'saving' && t('common.saving')}
      {state === 'saved' && (
        <>
          <IconCheck className="size-4 text-ok" /> {t('common.saved')}
        </>
      )}
      {state === 'error' && t('common.saveFailed')}
    </p>
  );
}
