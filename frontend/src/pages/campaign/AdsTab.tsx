// Ads & content: generic phone-frame previews grouped by platform, with inline copy editing.
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { useState, type ReactElement } from 'react';
import { useTranslation } from 'react-i18next';
import { plainT } from '../../i18n';
import { IconPencil, IconUndo } from '../../components/icons';
import { Button } from '../../components/ui/button';
import { Term } from '../../components/Term';
import { Card } from '../../components/ui/card';
import { Input, Textarea } from '../../components/ui/input';
import { EmptyState } from '../../components/ui/misc';
import { useToast } from '../../components/ui/toast';
import { Tooltip } from '../../components/ui/tooltip';
import { api } from '../../lib/api';
import { platformName } from '../../lib/format';
import { errorText, keys } from '../../lib/queries';
import type { AdVariant, Artifacts, CampaignDetail, PlatformCopy } from '../../lib/types';
import { safeId } from '../../lib/utils';
import en from '../../locales/en.json';

export function AdsTab({ campaign, arts }: { campaign: CampaignDetail; arts: Artifacts }) {
  const { t } = useTranslation();
  const copy = arts.copy ?? {};
  const platforms = Object.keys(copy);
  const concept = arts.concepts?.concepts?.[arts.concepts.chosen_index ?? 0];
  if (!platforms.length) return <EmptyState title={t('ads.empty')} />;
  return (
    <div className="flex flex-col gap-8">
      <p className="text-sm text-muted">{t('ads.intro')}</p>
      {platforms.map((p) => (
        <PlatformGroup
          key={p}
          campaignId={campaign.id}
          platform={p}
          pc={copy[p]}
          keyVisual={concept?.key_visual ?? ''}
        />
      ))}
    </div>
  );
}

function PlatformGroup({
  campaignId,
  platform,
  pc,
  keyVisual,
}: {
  campaignId: string;
  platform: string;
  pc: PlatformCopy;
  keyVisual: string;
}) {
  const { t } = useTranslation();
  const qc = useQueryClient();
  const toast = useToast();
  const [canUndo, setCanUndo] = useState(false);
  const [editing, setEditing] = useState<number | null>(null);
  const name = platformName(plainT, platform, en.platforms);
  const pid = safeId(platform);

  const apply = (r: { copy: unknown; can_undo: boolean }) => {
    qc.setQueryData<Artifacts>(keys.artifacts(campaignId), (old) =>
      old ? { ...old, copy: { ...(old.copy ?? {}), [platform]: r.copy as PlatformCopy } } : old,
    );
    setCanUndo(r.can_undo);
  };
  const save = useMutation({
    mutationFn: (variants: AdVariant[]) => api.editCopy(campaignId, platform, { variants }),
    onSuccess: (r) => {
      apply(r);
      setEditing(null);
      toast(t('ads.saved'), 'ok');
    },
    onError: (e) => toast(errorText(e, t('ads.saveFailed')), 'danger'),
  });
  const undo = useMutation({
    mutationFn: () => api.editCopy(campaignId, platform, { undo: true }),
    onSuccess: (r) => {
      apply(r);
      toast(t('ads.undone'), 'ok');
    },
    onError: (e) => {
      setCanUndo(false);
      toast(errorText(e, t('ads.saveFailed')), 'danger');
    },
  });

  const variants = pc.variants ?? [];

  return (
    <section
      aria-labelledby={`plat-${pid}`}
      data-testid={`platform-${pid}`}
      className="flex flex-col gap-4"
    >
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 id={`plat-${pid}`} className="text-lg font-semibold">
            {name}
          </h2>
          {pc.format && (
            <p className="text-sm text-muted">{t('ads.format', { format: pc.format })}</p>
          )}
        </div>
        <div className="flex flex-wrap gap-2">
          <Button
            variant="secondary"
            size="sm"
            data-testid={`undo-${platform}`}
            disabled={!canUndo || undo.isPending}
            onClick={() => undo.mutate()}
          >
            <IconUndo /> {t('ads.undo')}
          </Button>
          <Later>
            <Button
              variant="secondary"
              size="sm"
              aria-disabled="true"
              className="cursor-not-allowed opacity-60"
            >
              {t('ads.makeAnother')}
            </Button>
          </Later>
        </div>
      </div>
      <ul className="grid justify-items-center gap-6 sm:grid-cols-2 lg:grid-cols-3">
        {variants.map((v, i) => (
          <li key={i} className="w-full max-w-[19rem]">
            <AdCard
              platform={platform}
              platformLabel={name}
              index={i}
              variant={v}
              keyVisual={keyVisual}
              isVideo={/video/i.test(pc.format ?? '')}
              editing={editing === i}
              saving={save.isPending}
              onEdit={() => setEditing(i)}
              onCancel={() => setEditing(null)}
              onSave={(nv) => save.mutate(variants.map((x, k) => (k === i ? nv : x)))}
            />
          </li>
        ))}
      </ul>
      {(pc.video_script || pc.hashtags?.length || pc.rationale) && (
        <Card className="grid gap-4 p-5 md:grid-cols-2">
          {pc.video_script && (
            <div>
              <h3 className="text-sm font-semibold">{t('ads.videoScript')}</h3>
              <p className="mt-1 text-sm leading-relaxed whitespace-pre-wrap" dir="auto">
                {pc.video_script}
              </p>
            </div>
          )}
          <div className="flex flex-col gap-4">
            {pc.hashtags?.length > 0 && (
              <div>
                <h3 className="text-sm font-semibold">{t('ads.hashtags')}</h3>
                <p className="mt-1 flex flex-wrap gap-1.5">
                  {pc.hashtags.map((h) => (
                    <span
                      key={h}
                      dir="auto"
                      className="rounded-full bg-surface-2 px-2.5 py-0.5 text-sm text-accent-ink"
                    >
                      {h.startsWith('#') ? h : `#${h}`}
                    </span>
                  ))}
                </p>
              </div>
            )}
            {pc.rationale && (
              <div>
                <h3 className="text-sm font-semibold">{t('ads.why')}</h3>
                <p className="mt-1 text-sm leading-relaxed text-muted" dir="auto">
                  {withPlatformNames(pc.rationale)}
                </p>
              </div>
            )}
          </div>
        </Card>
      )}
    </section>
  );
}

/** Model text says "meta"/"tiktok"; show the display names users know. */
function withPlatformNames(text: string): string {
  return text.replace(/\b(meta|tiktok|youtube|linkedin|google_search|snapchat)\b/gi, (m) =>
    platformName(plainT, m.toLowerCase(), en.platforms),
  );
}

function Later({ children }: { children: ReactElement }) {
  const { t } = useTranslation();
  return <Tooltip content={t('common.comingLater')}>{children}</Tooltip>;
}

function AdCard({
  platform,
  platformLabel,
  index,
  variant,
  keyVisual,
  isVideo,
  editing,
  saving,
  onEdit,
  onCancel,
  onSave,
}: {
  platform: string;
  platformLabel: string;
  index: number;
  variant: AdVariant;
  keyVisual: string;
  isVideo: boolean;
  editing: boolean;
  saving: boolean;
  onEdit: () => void;
  onCancel: () => void;
  onSave: (v: AdVariant) => void;
}) {
  const { t } = useTranslation();
  const [draft, setDraft] = useState<AdVariant>(variant);
  const field = (k: keyof AdVariant) => ({
    value: draft[k] ?? '',
    onChange: (e: { target: { value: string } }) =>
      setDraft((d) => ({ ...d, [k]: e.target.value })),
    'data-testid': `edit-${platform}-${index}-${k}`,
    dir: 'auto' as const,
  });

  return (
    <div className="flex flex-col gap-3">
      <figure
        data-testid={`ad-${platform}-${index}`}
        aria-label={t('ads.preview', { n: index + 1, platform: platformLabel })}
        className="rounded-[2rem] border-[6px] border-border-strong bg-surface p-3 shadow-card"
      >
        <div className="mx-auto mb-2 h-1.5 w-14 rounded-full bg-border" aria-hidden="true" />
        <div className="mb-2 flex items-center justify-between px-1">
          <span className="text-xs font-semibold text-text">{platformLabel}</span>
          <span className="text-[11px] text-muted">{t('ads.sponsored')}</span>
        </div>
        {editing ? (
          <div className="flex flex-col gap-2 px-1">
            <label className="text-xs font-medium text-muted">
              <Term id="hook">{t('ads.hook')}</Term>
              <Input className="mt-1" {...field('hook')} />
            </label>
            <div
              className="grid aspect-square place-items-center rounded-xl bg-surface-2 p-3 text-center text-xs text-muted italic"
              dir="auto"
            >
              {keyVisual || t(isVideo ? 'ads.videoPlaceholder' : 'ads.imagePlaceholder')}
            </div>
            <label className="text-xs font-medium text-muted">
              {t('ads.headline')}
              <Input className="mt-1" {...field('headline')} />
            </label>
            <label className="text-xs font-medium text-muted">
              {t('ads.primaryText')}
              <Textarea className="mt-1 min-h-20" rows={3} {...field('primary_text')} />
            </label>
            <label className="text-xs font-medium text-muted">
              <Term id="cta">{t('ads.cta')}</Term>
              <Input className="mt-1" {...field('cta')} />
            </label>
          </div>
        ) : (
          <div className="flex flex-col gap-2 px-1">
            <p className="text-sm font-semibold text-text" dir="auto">
              {variant.hook}
            </p>
            <div
              className="grid aspect-square place-items-center rounded-xl bg-surface-2 p-4 text-center text-xs leading-relaxed text-muted italic"
              dir="auto"
            >
              <span>
                <span className="mb-1 flex items-center justify-center gap-1.5 font-medium not-italic">
                  {isVideo && <span aria-hidden="true">▶</span>}
                  {t(isVideo ? 'ads.videoPlaceholder' : 'ads.imagePlaceholder')}
                </span>
                {keyVisual}
              </span>
            </div>
            <p className="text-sm font-semibold text-text" dir="auto">
              {variant.headline}
            </p>
            <p className="text-sm leading-relaxed text-text" dir="auto">
              {variant.primary_text}
            </p>
            <span
              className="mt-1 block rounded-lg bg-accent py-2 text-center text-sm font-medium text-accent-text"
              dir="auto"
            >
              {variant.cta}
            </span>
          </div>
        )}
      </figure>
      <div className="flex flex-wrap items-center gap-2">
        <span className="me-auto text-xs text-muted">{t('ads.variant', { n: index + 1 })}</span>
        {editing ? (
          <>
            <Button size="sm" variant="secondary" onClick={onCancel}>
              {t('ads.cancelEdit')}
            </Button>
            <Button
              size="sm"
              data-testid={`save-${platform}-${index}`}
              disabled={saving}
              onClick={() => onSave(draft)}
            >
              {t('ads.save')}
            </Button>
          </>
        ) : (
          <>
            <Button
              size="sm"
              variant="secondary"
              data-testid={`edit-${platform}-${index}`}
              onClick={() => {
                setDraft(variant);
                onEdit();
              }}
            >
              <IconPencil className="size-3.5" /> {t('common.edit')}
            </Button>
            <Later>
              <Button
                size="sm"
                variant="secondary"
                aria-disabled="true"
                className="cursor-not-allowed opacity-60"
              >
                {t('ads.approve')}
              </Button>
            </Later>
            <Later>
              <Button
                size="sm"
                variant="secondary"
                aria-disabled="true"
                className="cursor-not-allowed opacity-60"
              >
                {t('ads.reject')}
              </Button>
            </Later>
          </>
        )}
      </div>
    </div>
  );
}
