import { useMutation } from '@tanstack/react-query';
import { useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { ChipInput } from '../../components/ChipInput';
import { GoalIcon, IconSparkle, IconUpload } from '../../components/icons';
import { Term } from '../../components/Term';
import { Button } from '../../components/ui/button';
import { Dialog } from '../../components/ui/dialog';
import { Field, Input, Select, Textarea } from '../../components/ui/input';
import { Message } from '../../components/ui/misc';
import { useToast } from '../../components/ui/toast';
import { api } from '../../lib/api';
import { errorText, isEngineError } from '../../lib/queries';
import type { Product } from '../../lib/types';
import { useStartEngine } from '../../lib/useStartEngine';
import { cn } from '../../lib/utils';
import {
  BUDGET_MAX,
  BUDGET_MIN,
  CURRENCIES,
  flightDays,
  notSureDefaults,
  OBJECTIVES,
  type Issue,
  type IssueKey,
} from '../../lib/wizard';

export interface StepProps {
  product: Product;
  update: (patch: Partial<Product>) => void;
  campaignId?: string;
  showErrors: boolean;
  issues: Issue[];
}

function useFieldError({ issues, showErrors }: Pick<StepProps, 'issues' | 'showErrors'>) {
  const { t } = useTranslation();
  return (field: IssueKey) =>
    showErrors && issues.some((i) => i.field === field)
      ? t(`wizard.fieldErrors.${field}`)
      : undefined;
}

function Intro({ heading, body }: { heading: string; body?: string }) {
  return (
    <div className="mb-6">
      <h2 className="text-lg font-semibold">{heading}</h2>
      {body && <p className="mt-1 text-sm text-muted">{body}</p>}
    </div>
  );
}

// ---------------------------------------------------------------- 1 Product

export function ProductStep(props: StepProps) {
  const { product: p, update } = props;
  const { t } = useTranslation();
  const err = useFieldError(props);
  const [helpOpen, setHelpOpen] = useState(false);
  return (
    <div>
      <Intro heading={t('wizard.product.heading')} body={t('wizard.product.intro')} />
      <div className="flex flex-col gap-5">
        <Field label={t('wizard.product.name')} error={err('name')}>
          {({ id, describedBy, invalid }) => (
            <Input
              id={id}
              data-testid="field-name"
              dir="auto"
              value={p.name}
              onChange={(e) => update({ name: e.target.value })}
              placeholder={t('wizard.product.namePh')}
              aria-describedby={describedBy}
              aria-invalid={invalid}
              aria-required
            />
          )}
        </Field>
        <Field
          label={t('wizard.product.oneLiner')}
          hint={t('wizard.product.oneLinerHint')}
          error={err('one_liner')}
        >
          {({ id, describedBy, invalid }) => (
            <Input
              id={id}
              data-testid="field-one_liner"
              dir="auto"
              value={p.one_liner}
              onChange={(e) => update({ one_liner: e.target.value })}
              placeholder={t('wizard.product.oneLinerPh')}
              aria-describedby={describedBy}
              aria-invalid={invalid}
              aria-required
            />
          )}
        </Field>
        <Field
          label={t('wizard.product.description')}
          action={
            <Button
              size="sm"
              variant="secondary"
              data-testid="help-write"
              onClick={() => setHelpOpen(true)}
            >
              <IconSparkle className="size-4" /> {t('wizard.product.helpWrite')}
            </Button>
          }
        >
          {({ id, describedBy }) => (
            <Textarea
              id={id}
              data-testid="field-description"
              dir="auto"
              rows={5}
              value={p.description}
              onChange={(e) => update({ description: e.target.value })}
              placeholder={t('wizard.product.descriptionPh')}
              aria-describedby={describedBy}
            />
          )}
        </Field>
        <div className="grid gap-5 sm:grid-cols-2">
          <Field label={t('wizard.product.category')}>
            {({ id }) => (
              <Input
                id={id}
                data-testid="field-category"
                dir="auto"
                value={p.category}
                onChange={(e) => update({ category: e.target.value })}
                placeholder={t('wizard.product.categoryPh')}
              />
            )}
          </Field>
          <div className="grid grid-cols-[1fr_7rem] gap-2">
            <Field label={t('wizard.product.price')} optional optionalLabel={t('common.optional')}>
              {({ id }) => (
                <Input
                  id={id}
                  data-testid="field-price"
                  type="number"
                  inputMode="decimal"
                  min={0}
                  step="0.01"
                  value={p.price?.amount ?? ''}
                  onChange={(e) => {
                    const v = e.target.value;
                    update({
                      price:
                        v === ''
                          ? null
                          : { amount: Number(v), currency: p.price?.currency ?? p.budget.currency },
                    });
                  }}
                  placeholder={t('wizard.product.pricePh')}
                />
              )}
            </Field>
            <Field label={t('wizard.product.currency')}>
              {({ id }) => (
                <Select
                  id={id}
                  data-testid="field-price-currency"
                  value={p.price?.currency ?? p.budget.currency}
                  disabled={!p.price}
                  onChange={(e) =>
                    p.price && update({ price: { ...p.price, currency: e.target.value } })
                  }
                >
                  {CURRENCIES.map((c) => (
                    <option key={c} value={c}>
                      {c}
                    </option>
                  ))}
                </Select>
              )}
            </Field>
          </div>
        </div>
        <Field
          label={t('wizard.product.website')}
          optional
          optionalLabel={t('common.optional')}
          error={err('landing_url')}
        >
          {({ id, describedBy, invalid }) => (
            <Input
              id={id}
              data-testid="field-landing_url"
              type="url"
              dir="ltr"
              value={p.landing_url}
              onChange={(e) => update({ landing_url: e.target.value })}
              placeholder={t('wizard.product.websitePh')}
              aria-describedby={describedBy}
              aria-invalid={invalid}
            />
          )}
        </Field>
        {props.campaignId && (
          <PhotoDrop campaignId={props.campaignId} product={p} update={update} />
        )}
      </div>
      <HelpWriteDialog
        open={helpOpen}
        onOpenChange={setHelpOpen}
        name={p.name}
        onWritten={(description) => update({ description })}
      />
    </div>
  );
}

/** Drag-and-drop product photos (used first in the video, §7). Uploads right away. */
function PhotoDrop({
  campaignId,
  product,
  update,
}: {
  campaignId: string;
  product: Product;
  update: StepProps['update'];
}) {
  const { t } = useTranslation();
  const toast = useToast();
  const [over, setOver] = useState(false);
  const input = useRef<HTMLInputElement>(null);
  const imgs = product.assets?.product_images ?? [];
  const add = useMutation({
    mutationFn: async (files: File[]) => {
      let list = imgs;
      for (const f of files) list = (await api.addPhoto(campaignId, f)).product_images;
      return list;
    },
    onSuccess: (list) => {
      update({
        assets: { logo: '', product_videos: [], ...product.assets, product_images: list },
      });
      toast(t('wizard.product.photosAdded', { count: list.length }), 'ok');
    },
    onError: (e) => toast(errorText(e, t('wizard.product.photoFailed')), 'danger'),
  });
  const clear = useMutation({
    mutationFn: () => api.clearPhotos(campaignId),
    onSuccess: () =>
      update({ assets: { logo: '', product_videos: [], ...product.assets, product_images: [] } }),
  });
  const files = (list: FileList | null) => {
    const ok = Array.from(list ?? []).filter((f) => /\.(jpe?g|png|webp)$/i.test(f.name));
    if (ok.length) add.mutate(ok);
    else if (list?.length) toast(t('wizard.product.photoFailed'), 'danger');
  };
  return (
    <div className="flex flex-col gap-1.5">
      <span className="text-sm font-medium" id="photos-label">
        {t('wizard.product.photos')}{' '}
        <span className="font-normal text-muted">({t('common.optional')})</span>
      </span>
      <div
        data-testid="photo-dropzone"
        onDragOver={(e) => {
          e.preventDefault();
          setOver(true);
        }}
        onDragLeave={() => setOver(false)}
        onDrop={(e) => {
          e.preventDefault();
          setOver(false);
          files(e.dataTransfer.files);
        }}
        className={cn(
          'flex flex-col items-center gap-2 rounded-xl border-2 border-dashed px-4 py-6 text-center',
          over ? 'border-accent bg-accent-soft' : 'border-border bg-surface-2 text-muted',
        )}
      >
        <IconUpload className="size-6" />
        <p className="text-sm">{t('wizard.product.photosDrop')}</p>
        <input
          ref={input}
          type="file"
          multiple
          accept="image/jpeg,image/png,image/webp"
          className="sr-only"
          aria-labelledby="photos-label"
          data-testid="photo-input"
          onChange={(e) => {
            files(e.target.files);
            e.target.value = '';
          }}
        />
        <Button
          variant="secondary"
          size="sm"
          disabled={add.isPending}
          onClick={() => input.current?.click()}
        >
          {add.isPending ? t('wizard.product.photosUploading') : t('wizard.product.photosPick')}
        </Button>
        {imgs.length > 0 && (
          <p className="text-xs" data-testid="photo-count">
            {t('wizard.product.photosCount', { count: imgs.length })}{' '}
            <button
              type="button"
              className="font-medium text-accent-ink underline underline-offset-4"
              onClick={() => clear.mutate()}
            >
              {t('wizard.product.photosClear')}
            </button>
          </p>
        )}
      </div>
    </div>
  );
}

function HelpWriteDialog({
  open,
  onOpenChange,
  name,
  onWritten,
}: {
  open: boolean;
  onOpenChange: (v: boolean) => void;
  name: string;
  onWritten: (text: string) => void;
}) {
  const { t } = useTranslation();
  const toast = useToast();
  const startEngine = useStartEngine();
  const [notes, setNotes] = useState('');
  const [empty, setEmpty] = useState(false);
  const write = useMutation({
    mutationFn: () => api.describe(name, notes),
    onSuccess: (r) => {
      onWritten(r.description);
      toast(t('wizard.helpWrite.done'), 'ok');
      onOpenChange(false);
      setNotes('');
    },
  });
  const submit = () => {
    if (!notes.trim()) {
      setEmpty(true);
      return;
    }
    write.mutate();
  };
  return (
    <Dialog
      open={open}
      onOpenChange={(v) => {
        onOpenChange(v);
        if (!v) write.reset();
      }}
      title={t('wizard.helpWrite.title')}
      description={t('wizard.helpWrite.body')}
      testId="help-write-dialog"
      footer={
        <>
          <Button variant="secondary" onClick={() => onOpenChange(false)}>
            {t('common.cancel')}
          </Button>
          <Button data-testid="help-write-submit" onClick={submit} disabled={write.isPending}>
            {write.isPending ? t('wizard.helpWrite.writing') : t('wizard.helpWrite.submit')}
          </Button>
        </>
      }
    >
      <Field
        label={t('wizard.helpWrite.notes')}
        error={empty ? t('wizard.helpWrite.emptyNotes') : undefined}
      >
        {({ id, describedBy, invalid }) => (
          <Textarea
            id={id}
            data-testid="help-write-notes"
            dir="auto"
            rows={4}
            value={notes}
            onChange={(e) => {
              setNotes(e.target.value);
              setEmpty(false);
            }}
            placeholder={t('wizard.helpWrite.notesPh')}
            aria-describedby={describedBy}
            aria-invalid={invalid}
          />
        )}
      </Field>
      {write.isError && (
        <Message
          tone="danger"
          className="mt-3"
          action={
            isEngineError(write.error) ? (
              <Button
                size="sm"
                onClick={() => startEngine.mutate()}
                disabled={startEngine.isPending}
              >
                {startEngine.isPending ? t('engine.starting') : t('errors.startEngine')}
              </Button>
            ) : (
              <Button size="sm" variant="secondary" onClick={submit}>
                {t('common.retry')}
              </Button>
            )
          }
        >
          {isEngineError(write.error)
            ? t('errors.engineDown')
            : errorText(write.error, t('errors.generic'))}
        </Message>
      )}
    </Dialog>
  );
}

// ---------------------------------------------------------------- 2 Audience

const COUNTRIES = [
  'United States',
  'United Kingdom',
  'Canada',
  'Australia',
  'Ireland',
  'Germany',
  'France',
  'Spain',
  'Italy',
  'Netherlands',
  'Sweden',
  'Saudi Arabia',
  'United Arab Emirates',
  'Egypt',
  'Qatar',
  'Kuwait',
  'Jordan',
  'Morocco',
  'Turkey',
  'India',
  'Pakistan',
  'Indonesia',
  'Malaysia',
  'Singapore',
  'Japan',
  'South Korea',
  'Brazil',
  'Mexico',
  'Argentina',
  'South Africa',
  'Nigeria',
  'Kenya',
];

export function AudienceStep({ product: p, update }: StepProps) {
  const { t } = useTranslation();
  const market = p.target_markets[0] ?? { country: '', cities: [] };
  const setMarket = (m: { country: string; cities: string[] }) =>
    update({ target_markets: [m, ...p.target_markets.slice(1)] });
  return (
    <div>
      <Intro heading={t('wizard.audience.heading')} body={t('wizard.audience.intro')} />
      <div className="flex flex-col gap-5">
        <Field label={t('wizard.audience.country')}>
          {({ id }) => (
            <>
              <Input
                id={id}
                data-testid="field-country"
                dir="auto"
                list="country-list"
                autoComplete="off"
                value={market.country}
                onChange={(e) => setMarket({ ...market, country: e.target.value })}
                placeholder={t('wizard.audience.countryPh')}
              />
              <datalist id="country-list">
                {COUNTRIES.map((c) => (
                  <option key={c} value={c} />
                ))}
              </datalist>
            </>
          )}
        </Field>
        <ChipInput
          field="cities"
          label={t('wizard.audience.cities')}
          values={market.cities}
          onChange={(cities) => setMarket({ ...market, cities })}
          placeholder={t('wizard.audience.citiesPh')}
          hint={t('wizard.audience.citiesHint')}
        />
        <ChipInput
          field="languages"
          label={t('wizard.audience.languages')}
          values={p.languages}
          onChange={(languages) => update({ languages })}
          placeholder={t('wizard.audience.languagesPh')}
          hint={t('wizard.audience.languagesHint')}
          suggestions={['en', 'ar', 'fr', 'es', 'de', 'pt', 'hi', 'tr', 'id']}
        />
        <Field label={t('wizard.audience.whoBuys')} hint={t('wizard.audience.whoBuysHint')}>
          {({ id, describedBy }) => (
            <Textarea
              id={id}
              data-testid="field-who_buys"
              dir="auto"
              rows={3}
              value={p.who_buys}
              onChange={(e) => update({ who_buys: e.target.value })}
              placeholder={t('wizard.audience.whoBuysPh')}
              aria-describedby={describedBy}
            />
          )}
        </Field>
      </div>
    </div>
  );
}

// ---------------------------------------------------------------- 3 Goal & budget

export function GoalStep(props: StepProps) {
  const { product: p, update } = props;
  const { t } = useTranslation();
  const err = useFieldError(props);
  const [notSure, setNotSure] = useState(false);
  const days = flightDays(p);
  return (
    <div>
      <Intro heading={t('wizard.goal.heading')} />
      <div className="flex flex-col gap-6">
        <div className="flex justify-end">
          <Button
            variant="secondary"
            data-testid="not-sure"
            onClick={() => {
              update(notSureDefaults());
              setNotSure(true);
            }}
          >
            {t('wizard.goal.notSure')}
          </Button>
        </div>
        {notSure && (
          <Message tone="info" testId="not-sure-note">
            {t('wizard.goal.notSureNote')}
          </Message>
        )}
        <fieldset>
          <legend className="mb-2 text-sm font-medium">{t('wizard.goal.goalLabel')}</legend>
          <div role="radiogroup" className="grid gap-3 sm:grid-cols-2">
            {OBJECTIVES.map((o) => {
              const sel = p.objective === o;
              return (
                <button
                  key={o}
                  type="button"
                  role="radio"
                  aria-checked={sel}
                  data-testid={`goal-${o}`}
                  onClick={() => update({ objective: o })}
                  className={cn(
                    'flex items-start gap-3 rounded-xl border p-4 text-start transition-colors',
                    sel
                      ? 'border-accent bg-accent-soft'
                      : 'border-border hover:border-border-strong',
                  )}
                >
                  <span
                    className={cn(
                      'grid size-10 shrink-0 place-items-center rounded-full text-xl',
                      sel ? 'bg-accent text-accent-text' : 'bg-surface-2 text-accent-ink',
                    )}
                  >
                    <GoalIcon goal={o} />
                  </span>
                  <span>
                    <span className="block font-semibold">{t(`wizard.goal.goals.${o}.title`)}</span>
                    <span className="mt-0.5 block text-sm leading-relaxed text-muted">
                      {t(`wizard.goal.goals.${o}.body`)}
                    </span>
                  </span>
                </button>
              );
            })}
          </div>
        </fieldset>

        <div className="flex flex-col gap-3">
          <div className="grid grid-cols-[1fr_7rem] gap-2">
            <Field label={t('wizard.goal.budget')} error={err('budget')}>
              {({ id, describedBy, invalid }) => (
                <Input
                  id={id}
                  data-testid="field-budget"
                  type="number"
                  inputMode="decimal"
                  min={0}
                  step={50}
                  value={p.budget.amount || ''}
                  onChange={(e) =>
                    update({ budget: { ...p.budget, amount: Number(e.target.value) || 0 } })
                  }
                  aria-describedby={describedBy}
                  aria-invalid={invalid}
                  aria-required
                />
              )}
            </Field>
            <Field label={t('wizard.goal.currency')}>
              {({ id }) => (
                <Select
                  id={id}
                  data-testid="field-currency"
                  value={p.budget.currency}
                  onChange={(e) => update({ budget: { ...p.budget, currency: e.target.value } })}
                >
                  {CURRENCIES.map((c) => (
                    <option key={c} value={c}>
                      {c}
                    </option>
                  ))}
                </Select>
              )}
            </Field>
          </div>
          <input
            type="range"
            aria-label={t('wizard.goal.budgetSlider')}
            data-testid="budget-slider"
            min={BUDGET_MIN}
            max={BUDGET_MAX}
            step={100}
            value={Math.min(BUDGET_MAX, Math.max(BUDGET_MIN, p.budget.amount || BUDGET_MIN))}
            onChange={(e) => update({ budget: { ...p.budget, amount: Number(e.target.value) } })}
            className="w-full accent-[var(--accent)]"
          />
          <div className="flex justify-between text-xs text-muted tabular-nums">
            <span>
              {BUDGET_MIN.toLocaleString()} {p.budget.currency}
            </span>
            <span>
              {BUDGET_MAX.toLocaleString()} {p.budget.currency}
            </span>
          </div>
        </div>

        <fieldset>
          <legend className="mb-2 text-sm font-medium">
            {t('wizard.goal.dates')} (<Term id="flight" />)
          </legend>
          <div className="grid gap-4 sm:grid-cols-2">
            <Field label={t('wizard.goal.start')} error={err('start')}>
              {({ id, describedBy, invalid }) => (
                <Input
                  id={id}
                  data-testid="field-start"
                  type="date"
                  value={p.flight.start}
                  onChange={(e) => update({ flight: { ...p.flight, start: e.target.value } })}
                  aria-describedby={describedBy}
                  aria-invalid={invalid}
                  aria-required
                />
              )}
            </Field>
            <Field label={t('wizard.goal.end')} error={err('end') ?? err('endBeforeStart')}>
              {({ id, describedBy, invalid }) => (
                <Input
                  id={id}
                  data-testid="field-end"
                  type="date"
                  min={p.flight.start || undefined}
                  value={p.flight.end}
                  onChange={(e) => update({ flight: { ...p.flight, end: e.target.value } })}
                  aria-describedby={describedBy}
                  aria-invalid={invalid}
                  aria-required
                />
              )}
            </Field>
          </div>
          {days !== null && days > 0 && (
            <p className="mt-2 text-sm text-muted">{t('wizard.goal.days', { count: days })}</p>
          )}
        </fieldset>
      </div>
    </div>
  );
}

// ---------------------------------------------------------------- 4 Brand & rules

const VOICE_ADJECTIVES = ['Warm', 'Witty', 'Premium', 'Practical', 'Bold', 'Calm'] as const;

function hasWord(text: string, w: string) {
  return new RegExp(`(^|[^\\p{L}])${w}([^\\p{L}]|$)`, 'iu').test(text);
}

function toggleWord(text: string, w: string): string {
  if (hasWord(text, w)) {
    return text
      .replace(new RegExp(`(^|[,;\\s]+)${w}(?=[,;\\s]|$)`, 'iu'), '$1')
      .replace(/^[,;\s]+/, '')
      .replace(/\s*,\s*,/g, ',')
      .replace(/[,;\s]+$/, '')
      .trim();
  }
  const t = text.trim();
  return t ? `${w}, ${t}` : w;
}

export function BrandStep({ product: p, update }: StepProps) {
  const { t } = useTranslation();
  return (
    <div>
      <Intro heading={t('wizard.brand.heading')} />
      <div className="flex flex-col gap-6">
        <div className="flex flex-col gap-2">
          <span className="text-sm font-medium" id="voice-label">
            {t('wizard.brand.voice')}
          </span>
          <p className="text-xs text-muted">{t('wizard.brand.voiceHint')}</p>
          <div role="group" aria-labelledby="voice-label" className="flex flex-wrap gap-2">
            {VOICE_ADJECTIVES.map((w) => {
              const on = hasWord(p.brand_voice, w);
              return (
                <button
                  key={w}
                  type="button"
                  aria-pressed={on}
                  data-testid={`voice-${w.toLowerCase()}`}
                  onClick={() => update({ brand_voice: toggleWord(p.brand_voice, w) })}
                  className={cn(
                    'rounded-full border px-3 py-1 text-sm transition-colors',
                    on
                      ? 'border-accent bg-accent text-accent-text'
                      : 'border-border-strong hover:bg-surface-2',
                  )}
                >
                  {t(`wizard.brand.adjectives.${w}`)}
                </button>
              );
            })}
          </div>
          <Textarea
            data-testid="field-brand_voice"
            aria-labelledby="voice-label"
            dir="auto"
            rows={2}
            value={p.brand_voice}
            onChange={(e) => update({ brand_voice: e.target.value })}
            placeholder={t('wizard.brand.voicePh')}
          />
        </div>
        <div className="grid gap-5 sm:grid-cols-2">
          <ChipInput
            field="must_say"
            label={t('wizard.brand.mustSay')}
            values={p.must_say}
            onChange={(must_say) => update({ must_say })}
            placeholder={t('wizard.brand.mustSayPh')}
            hint={t('wizard.brand.mustSayHint')}
          />
          <ChipInput
            field="must_not_say"
            label={t('wizard.brand.mustAvoid')}
            values={p.must_not_say}
            onChange={(must_not_say) => update({ must_not_say })}
            placeholder={t('wizard.brand.mustAvoidPh')}
            hint={t('wizard.brand.mustAvoidHint')}
          />
          <ChipInput
            field="competitors"
            label={t('wizard.brand.competitors')}
            values={p.competitors}
            onChange={(competitors) => update({ competitors })}
            placeholder={t('wizard.brand.competitorsPh')}
          />
          <ChipInput
            field="constraints"
            label={t('wizard.brand.constraints')}
            values={p.constraints}
            onChange={(constraints) => update({ constraints })}
            placeholder={t('wizard.brand.constraintsPh')}
          />
        </div>
        <label className="flex items-start gap-3 rounded-xl border border-border p-4">
          <input
            type="checkbox"
            data-testid="field-regulated"
            checked={p.regulated}
            onChange={(e) => update({ regulated: e.target.checked })}
            className="mt-1 size-4 accent-[var(--accent)]"
            aria-describedby="regulated-hint"
          />
          <span>
            <span className="block font-medium">{t('wizard.brand.regulated')}</span>
            <span id="regulated-hint" className="mt-0.5 block text-sm leading-relaxed text-muted">
              {t('wizard.brand.regulatedHint')}
            </span>
          </span>
        </label>
      </div>
    </div>
  );
}
