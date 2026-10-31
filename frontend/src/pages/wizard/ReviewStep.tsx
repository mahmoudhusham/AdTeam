import type { ReactNode } from 'react';
import { useTranslation } from 'react-i18next';
import { plainT } from '../../i18n';
import { IconClock, IconPencil } from '../../components/icons';
import { PresetPicker } from '../../components/PresetPicker';
import { Term } from '../../components/Term';
import { Badge } from '../../components/ui/badge';
import { Button } from '../../components/ui/button';
import { Message, Skeleton } from '../../components/ui/misc';
import { estimateText, fmtMoney } from '../../lib/format';
import { useEstimate, useSystem } from '../../lib/queries';
import type { Product } from '../../lib/types';
import { cn } from '../../lib/utils';
import type { Issue, WizardStep } from '../../lib/wizard';
import type { Mode } from './WizardPage';

/** "en" -> "English"; unknown codes are shown as typed. */
function languageName(code: string): string {
  try {
    return (
      new Intl.DisplayNames([navigator.language || 'en'], { type: 'language' }).of(code) ?? code
    );
  } catch {
    return code;
  }
}

/** "2026-11-07" -> "7 Nov 2026" in the viewer's locale (date-only, no timezone shift). */
function friendlyDate(iso: string): string {
  const [y, m, d] = iso.split('-').map(Number);
  if (!y || !m || !d) return iso;
  return new Intl.DateTimeFormat(undefined, {
    day: 'numeric',
    month: 'short',
    year: 'numeric',
  }).format(new Date(y, m - 1, d));
}

export function ReviewStep({
  product: p,
  issues,
  mode,
  preset,
  onMode,
  onPreset,
  onGo,
  onStart,
  starting,
}: {
  product: Product;
  issues: Issue[];
  mode: Mode;
  preset: string;
  onMode: (m: Mode) => void;
  onPreset: (p: string) => void;
  onGo: (s: WizardStep) => void;
  onStart: () => void;
  starting: boolean;
}) {
  const { t } = useTranslation();
  const sys = useSystem();
  const est = useEstimate(preset);
  const market = p.target_markets[0];
  const list = (xs: string[]) => (xs.length ? xs.join(' · ') : t('common.notGiven'));
  const blocked = issues.length > 0;

  return (
    <div className="flex flex-col gap-8">
      <section aria-labelledby="sum-h">
        <h2 id="sum-h" className="mb-3 text-lg font-semibold">
          {t('wizard.review.summary')}
        </h2>
        <div className="rounded-xl border border-border bg-surface-2 p-5">
          <div className="flex flex-wrap items-start justify-between gap-2">
            <div className="min-w-0">
              <p className="text-lg font-semibold" dir="auto">
                {p.name || t('common.notGiven')}
              </p>
              <p className="text-muted" dir="auto">
                {p.one_liner}
              </p>
            </div>
            <EditLink step="product" onGo={onGo} />
          </div>
          {p.description && (
            <p className="mt-3 line-clamp-4 text-sm leading-relaxed" dir="auto">
              {p.description}
            </p>
          )}
          <dl className="mt-4 grid gap-x-6 gap-y-3 text-sm sm:grid-cols-2">
            <Row label={t('wizard.product.category')} value={p.category || t('common.notGiven')} />
            <Row
              label={t('wizard.product.price')}
              value={
                p.price ? fmtMoney(p.price.amount, p.price.currency) : t('wizard.review.noPrice')
              }
            />
            <Row
              label={t('wizard.review.market')}
              value={
                market?.country
                  ? `${market.country}${market.cities.length ? ` (${market.cities.join(', ')})` : ''}`
                  : t('common.notGiven')
              }
              step="audience"
              onGo={onGo}
            />
            <Row
              label={t('wizard.audience.languages')}
              value={list(p.languages.map(languageName))}
            />
            <Row
              label={t('wizard.review.goal')}
              value={t(`wizard.goal.goals.${p.objective}.title`)}
              step="goal"
              onGo={onGo}
            />
            <Row
              label={t('wizard.review.budget')}
              value={
                p.budget.amount > 0
                  ? fmtMoney(p.budget.amount, p.budget.currency)
                  : t('common.notGiven')
              }
            />
            <Row
              label={<Term id="flight">{t('wizard.review.dates')}</Term>}
              value={
                p.flight.start && p.flight.end
                  ? `${friendlyDate(p.flight.start)} → ${friendlyDate(p.flight.end)}`
                  : t('common.notGiven')
              }
            />
            <Row
              label={t('wizard.review.voice')}
              value={p.brand_voice || t('common.notGiven')}
              step="brand"
              onGo={onGo}
            />
            <Row label={t('wizard.review.mustSay')} value={list(p.must_say)} />
            <Row label={t('wizard.review.mustAvoid')} value={list(p.must_not_say)} />
            <Row label={t('wizard.review.competitors')} value={list(p.competitors)} />
            <Row
              label={t('wizard.review.regulated')}
              value={p.regulated ? t('common.yes') : t('common.no')}
            />
          </dl>
        </div>
      </section>

      <section aria-labelledby="mode-h">
        <h2 id="mode-h" className="mb-3 text-lg font-semibold">
          {t('wizard.review.modeLabel')}
        </h2>
        <div role="radiogroup" aria-labelledby="mode-h" className="grid gap-3 sm:grid-cols-2">
          {(['guided', 'autopilot'] as const).map((m) => (
            <button
              key={m}
              type="button"
              role="radio"
              aria-checked={mode === m}
              data-testid={`mode-${m}`}
              onClick={() => onMode(m)}
              className={cn(
                'flex flex-col gap-1 rounded-xl border p-4 text-start transition-colors',
                mode === m
                  ? 'border-accent bg-accent-soft'
                  : 'border-border hover:border-border-strong',
              )}
            >
              <span className="flex flex-wrap items-center gap-2 font-semibold">
                {t(`wizard.review.${m}`)}
                {m === 'guided' && <Badge tone="accent">{t('wizard.review.recommended')}</Badge>}
              </span>
              <span className="text-sm leading-relaxed text-muted">
                {t(`wizard.review.${m}Body`)}
              </span>
            </button>
          ))}
        </div>
      </section>

      <section aria-labelledby="preset-h">
        <h2 id="preset-h" className="mb-3 text-lg font-semibold">
          {t('wizard.review.presetLabel')}
        </h2>
        {sys.data ? (
          <PresetPicker sys={sys.data} value={preset} onPick={onPreset} testPrefix="preset-" />
        ) : (
          <Skeleton className="h-24" />
        )}
        <div
          data-testid="estimate"
          className="mt-4 flex items-start gap-3 rounded-xl border border-border bg-surface p-4"
          aria-live="polite"
        >
          <IconClock className="mt-0.5 size-5 shrink-0 text-accent-ink" />
          <div>
            <p className="text-sm text-muted">{t('wizard.review.estimate')}</p>
            <p className="font-semibold">
              {est.data ? estimateText(plainT, est.data) : t('wizard.review.estimateLoading')}
            </p>
            {est.data && (
              <p className="text-xs text-muted">
                {est.data.measured
                  ? t('wizard.review.estimateMeasured')
                  : t('wizard.review.estimateGuess')}
              </p>
            )}
          </div>
        </div>
      </section>

      <section className="flex flex-col gap-3">
        {blocked && (
          <Message tone="warn" title={t('wizard.review.missing')} testId="start-missing">
            <ul className="mt-1 flex flex-col gap-1">
              {issues.map((i) => (
                <li key={i.field}>
                  <button
                    type="button"
                    className="underline underline-offset-4"
                    onClick={() => onGo(i.step)}
                  >
                    {t(`wizard.issues.${i.field}`)}
                  </button>
                </li>
              ))}
            </ul>
          </Message>
        )}
        <Button
          size="lg"
          data-testid="wizard-start"
          onClick={onStart}
          disabled={blocked || starting}
          aria-describedby={blocked ? 'start-missing-text' : undefined}
          className="self-start"
        >
          {starting ? t('wizard.review.starting') : t('wizard.review.start')}
        </Button>
        {blocked && (
          <span id="start-missing-text" className="sr-only">
            {t('wizard.review.missing')}{' '}
            {issues.map((i) => t(`wizard.issues.${i.field}`)).join(', ')}
          </span>
        )}
      </section>
    </div>
  );
}

function Row({
  label,
  value,
  step,
  onGo,
}: {
  label: ReactNode;
  value: string;
  step?: WizardStep;
  onGo?: (s: WizardStep) => void;
}) {
  return (
    <div className="min-w-0">
      <dt className="flex items-center gap-2 text-muted">
        {label}
        {step && onGo && <EditLink step={step} onGo={onGo} small />}
      </dt>
      <dd className="mt-0.5 break-words" dir="auto">
        {value}
      </dd>
    </div>
  );
}

function EditLink({
  step,
  onGo,
  small,
}: {
  step: WizardStep;
  onGo: (s: WizardStep) => void;
  small?: boolean;
}) {
  const { t } = useTranslation();
  const label = t('wizard.review.editStep', { step: t(`wizard.steps.${step}`) });
  return (
    <Button
      variant="ghost"
      size="sm"
      onClick={() => onGo(step)}
      aria-label={label}
      className={small ? 'h-6 px-1.5' : undefined}
    >
      <IconPencil className="size-3.5" />
      {!small && t('common.edit')}
    </Button>
  );
}
