// Ads & content: generic phone-frame previews grouped by platform, with inline copy editing,
// approve/reject, "Make another version", the storyboard and landing page + email copy.
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useEffect, useState, type ReactNode } from 'react';
import { useTranslation } from 'react-i18next';
import { EditableText } from '../../components/EditableText';
import { IconCheck, IconDownload, IconPencil, IconUndo, IconX } from '../../components/icons';
import { Term } from '../../components/Term';
import { Badge } from '../../components/ui/badge';
import { Button } from '../../components/ui/button';
import { Card } from '../../components/ui/card';
import { Input, Textarea } from '../../components/ui/input';
import { EmptyState } from '../../components/ui/misc';
import { useToast } from '../../components/ui/toast';
import { plainT } from '../../i18n';
import { api, download, fileUrl, saveBlob } from '../../lib/api';
import { platformName } from '../../lib/format';
import { errorText, keys } from '../../lib/queries';
import type {
  AdVariant,
  Artifacts,
  AssetStatus,
  CampaignDetail,
  LandingEmail,
  PlatformCopy,
  Storyboard,
} from '../../lib/types';
import { cn, safeId } from '../../lib/utils';
import { buildAllCopyText, normalizeVariant, withPlatformNames } from '../../lib/workspace';
import en from '../../locales/en.json';
import { VideoPanel } from './VideoPanel';

const pName = (id: string) => platformName(plainT, id, en.platforms);
const named = (text: string) => withPlatformNames(text, en.platforms);
const saveText = (text: string, name: string) =>
  saveBlob(new Blob([text], { type: 'text/plain;charset=utf-8' }), name);
const copyLabels = () => ({
  version: (n: number) => plainT('ads.variant', { n }),
  hook: plainT('ads.hook'),
  headline: plainT('ads.headline'),
  text: plainT('ads.primaryText'),
  cta: plainT('ads.cta'),
  hashtags: plainT('ads.hashtags'),
});

function landingEmailText(le: LandingEmail): string {
  const L = (k: string) => plainT(`ads.${k}`);
  return [
    `== ${L('landingPage')} ==`,
    `${L('landingHeadline')}: ${le.landing_headline}`,
    `${L('landingSubhead')}: ${le.landing_subhead}`,
    ...(le.landing_bullets ?? []).map((b) => `- ${b}`),
    `${L('landingCta')}: ${le.landing_cta}`,
    '',
    `== ${L('email')} ==`,
    `${L('emailSubject')}: ${le.email_subject}`,
    `${L('emailPreview')}: ${le.email_preview}`,
    '',
    le.email_body,
  ].join('\n');
}

export function AdsTab({ campaign, arts }: { campaign: CampaignDetail; arts: Artifacts }) {
  const { t } = useTranslation();
  const qc = useQueryClient();
  const toast = useToast();
  const copy = arts.copy ?? {};
  const platforms = Object.keys(copy);
  const concept = arts.concepts?.concepts?.[arts.concepts.chosen_index ?? 0];
  const status = arts.asset_status ?? {};
  const sb = arts.storyboard;
  const sbPlatform = sb && platforms.includes(sb.platform) ? sb.platform : null;

  const setAsset = useMutation({
    mutationFn: (v: { platform: string; index: number; status: 'approved' | 'rejected' | null }) =>
      api.assetStatus(campaign.id, v.platform, v.index, v.status),
    onSuccess: (r) =>
      qc.setQueryData<Artifacts>(keys.artifacts(campaign.id), (old) =>
        old ? { ...old, asset_status: r.asset_status } : old,
      ),
    onError: (e) => toast(errorText(e, t('ads.statusFailed')), 'danger'),
  });

  if (!platforms.length) return <EmptyState title={t('ads.empty')} />;
  return (
    <div className="flex flex-col gap-10">
      <p className="text-sm text-muted">{t('ads.intro')}</p>
      {arts.asset_review && <AssetReview review={arts.asset_review} />}
      {platforms.map((p) => (
        <PlatformGroup
          key={p}
          campaignId={campaign.id}
          platform={p}
          pc={copy[p]}
          keyVisual={concept?.key_visual ?? ''}
          status={status}
          onStatus={(index, s) => setAsset.mutate({ platform: p, index, status: s })}
        >
          {sbPlatform === p && sb && <VideoPanel campaign={campaign} video={arts.video} />}
          {sbPlatform === p && sb && (
            <StoryboardView
              campaignId={campaign.id}
              sb={sb}
              plan={arts.video_plan}
              scrubbed={arts.storyboard_scrubbed}
            />
          )}
        </PlatformGroup>
      ))}
      {sb && !sbPlatform && <VideoPanel campaign={campaign} video={arts.video} />}
      {sb && !sbPlatform && (
        <StoryboardView
          campaignId={campaign.id}
          sb={sb}
          plan={arts.video_plan}
          scrubbed={arts.storyboard_scrubbed}
        />
      )}
      {arts.landing_email && <LandingEmailView campaignId={campaign.id} le={arts.landing_email} />}
    </div>
  );
}

function AssetReview({ review }: { review: NonNullable<Artifacts['asset_review']> }) {
  const { t } = useTranslation();
  if (!review.notes?.length && !review.rationale) return null;
  return (
    <Card className="p-5" data-testid="asset-review">
      <h2 className="text-base font-semibold">{t('ads.cdReview')}</h2>
      {review.rationale && (
        <p className="mt-1 text-sm leading-relaxed text-muted" dir="auto">
          {named(review.rationale)}
        </p>
      )}
      {review.notes?.length > 0 && (
        <ul className="mt-3 flex flex-col gap-2">
          {review.notes.map((n, i) => (
            <li key={i} className="flex items-start gap-2 text-sm">
              <Badge tone={n.approved ? 'ok' : 'warn'}>
                {n.approved ? t('ads.reviewOk') : t('ads.reviewRevise')}
              </Badge>
              <span dir="auto">
                <span className="font-medium">{named(n.asset)}</span>
                {n.note && <>: {named(n.note)}</>}
              </span>
            </li>
          ))}
        </ul>
      )}
    </Card>
  );
}

function useAnotherVersion(campaignId: string, platform: string) {
  const { t } = useTranslation();
  const qc = useQueryClient();
  const toast = useToast();
  const [jobId, setJobId] = useState<string | null>(null);
  const start = useMutation({
    mutationFn: () => api.anotherVersion(campaignId, platform),
    onSuccess: (r) => setJobId(r.job_id),
    onError: (e) => toast(errorText(e, t('ads.anotherFailed')), 'danger'),
  });
  const job = useQuery({
    queryKey: ['job', campaignId, jobId],
    queryFn: () => api.job(campaignId, jobId as string),
    enabled: Boolean(jobId),
    refetchInterval: (q) =>
      q.state.data?.status === 'done' || q.state.data?.status === 'error' ? false : 2000,
  });
  const status = job.data?.status;
  useEffect(() => {
    if (!jobId || !status) return;
    if (status === 'done') {
      void qc.invalidateQueries({ queryKey: keys.artifacts(campaignId) });
      toast(t('ads.anotherDone'), 'ok');
      // eslint-disable-next-line react-hooks/set-state-in-effect
      setJobId(null);
    } else if (status === 'error') {
      toast(job.data?.error || t('ads.anotherFailed'), 'danger');
      setJobId(null);
    }
  }, [status, jobId, campaignId, qc, toast, t, job.data?.error]);
  return { busy: start.isPending || Boolean(jobId), run: () => start.mutate() };
}

function PlatformGroup({
  campaignId,
  platform,
  pc,
  keyVisual,
  status,
  onStatus,
  children,
}: {
  campaignId: string;
  platform: string;
  pc: PlatformCopy;
  keyVisual: string;
  status: AssetStatus;
  onStatus: (index: number, s: 'approved' | 'rejected' | null) => void;
  children?: ReactNode;
}) {
  const { t } = useTranslation();
  const qc = useQueryClient();
  const toast = useToast();
  const [canUndo, setCanUndo] = useState(false);
  const [editing, setEditing] = useState<number | null>(null);
  const another = useAnotherVersion(campaignId, platform);
  const name = pName(platform);
  const pid = safeId(platform);

  const apply = (r: { copy: unknown; can_undo: boolean }) => {
    qc.setQueryData<Artifacts>(keys.artifacts(campaignId), (old) =>
      old ? { ...old, copy: { ...(old.copy ?? {}), [platform]: r.copy as PlatformCopy } } : old,
    );
    setCanUndo(r.can_undo);
    // Compliance is re-checked after every edit: refetch so new findings show up.
    void qc.invalidateQueries({ queryKey: keys.artifacts(campaignId) });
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

  const variants = (pc.variants ?? []).map(normalizeVariant);
  const isVideo = /video/i.test(pc.format ?? '');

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
          <Button
            variant="secondary"
            size="sm"
            data-testid={`download-${platform}`}
            onClick={() =>
              saveText(
                buildAllCopyText({ [platform]: { ...pc, variants } }, pName, copyLabels()),
                `${safeId(platform)}-ads.txt`,
              )
            }
          >
            <IconDownload className="size-4" /> {t('ads.download')}
          </Button>
          <Button
            variant="secondary"
            size="sm"
            data-testid={`another-version-${platform}`}
            disabled={another.busy}
            aria-busy={another.busy}
            onClick={another.run}
          >
            {another.busy && (
              <span
                className="size-3.5 animate-spin rounded-full border-2 border-current border-t-transparent"
                aria-hidden="true"
              />
            )}
            {another.busy ? t('ads.writingAnother') : t('ads.makeAnother')}
          </Button>
        </div>
      </div>
      {another.busy && (
        <p className="text-sm text-muted" role="status">
          {t('ads.writingAnotherNote')}
        </p>
      )}
      <ul className="grid justify-items-center gap-6 sm:grid-cols-2 lg:grid-cols-3">
        {variants.map((v, i) => (
          <li key={i} className="w-full max-w-[19rem]">
            <AdCard
              platform={platform}
              platformLabel={name}
              index={i}
              variant={v}
              keyVisual={keyVisual}
              isVideo={isVideo}
              editing={editing === i}
              saving={save.isPending}
              status={status[`${platform}:${i}`] ?? null}
              onStatus={(s) => onStatus(i, s)}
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
                  {named(pc.rationale)}
                </p>
              </div>
            )}
          </div>
        </Card>
      )}
      {children}
    </section>
  );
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
  status,
  onStatus,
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
  status: 'approved' | 'rejected' | null;
  onStatus: (s: 'approved' | 'rejected' | null) => void;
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
        data-status={status ?? 'none'}
        aria-label={t('ads.preview', { n: index + 1, platform: platformLabel })}
        className={cn(
          'rounded-[2rem] border-[6px] bg-surface p-3 shadow-card',
          status === 'approved'
            ? 'border-ok/60'
            : status === 'rejected'
              ? 'border-danger/50 opacity-75'
              : 'border-border-strong',
        )}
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
      <span className="flex min-h-6 items-center gap-2 text-xs text-muted">
        {t('ads.variant', { n: index + 1 })}
        {status && (
          <Badge
            tone={status === 'approved' ? 'ok' : 'danger'}
            data-testid={`status-${platform}-${index}`}
          >
            {status === 'approved' ? t('ads.approved') : t('ads.rejected')}
          </Badge>
        )}
      </span>
      <div className="-mt-1 flex flex-wrap items-center gap-1.5 [&>button]:px-2.5">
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
            <Button
              size="sm"
              variant="secondary"
              data-testid={`approve-${platform}-${index}`}
              aria-pressed={status === 'approved'}
              aria-label={t('ads.approveLabel', { n: index + 1, platform: platformLabel })}
              className={cn(status === 'approved' && 'border-ok bg-ok-soft text-ok')}
              onClick={() => onStatus(status === 'approved' ? null : 'approved')}
            >
              <IconCheck className="size-3.5" /> {t('ads.approve')}
            </Button>
            <Button
              size="sm"
              variant="secondary"
              data-testid={`reject-${platform}-${index}`}
              aria-pressed={status === 'rejected'}
              aria-label={t('ads.rejectLabel', { n: index + 1, platform: platformLabel })}
              className={cn(status === 'rejected' && 'border-danger bg-danger-soft text-danger')}
              onClick={() => onStatus(status === 'rejected' ? null : 'rejected')}
            >
              <IconX className="size-3.5" /> {t('ads.reject')}
            </Button>
          </>
        )}
      </div>
    </div>
  );
}

function StoryboardView({
  campaignId,
  sb,
  plan,
  scrubbed,
}: {
  campaignId: string;
  sb: Storyboard;
  plan: Artifacts['video_plan'];
  scrubbed?: string[];
}) {
  const { t } = useTranslation();
  const toast = useToast();
  const total = (sb.scenes ?? []).reduce((s, x) => s + (Number(x.duration_s) || 0), 0);
  return (
    <Card className="flex flex-col gap-4 p-5" data-testid="storyboard">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <h3 className="text-base font-semibold">
            {t('ads.storyboard')}
            {sb.title && <span className="font-normal text-muted"> · {sb.title}</span>}
          </h3>
          <p className="text-sm text-muted">
            {t('ads.storyboardMeta', {
              platform: pName(sb.platform),
              n: sb.scenes?.length ?? 0,
              s: Math.round(total || plan?.duration_s || 0),
            })}
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Button
            variant="secondary"
            size="sm"
            data-testid="download-storyboard"
            onClick={() =>
              void download(
                fileUrl(campaignId, `creative/storyboards/${sb.platform}.json`),
                `storyboard-${sb.platform}.json`,
              ).catch((e) => toast(errorText(e, t('export.failed')), 'danger'))
            }
          >
            <IconDownload className="size-4" /> {t('ads.downloadStoryboard')}
          </Button>
        </div>
      </div>
      {sb.visual_system && (
        <p className="text-sm leading-relaxed" dir="auto">
          <span className="font-medium">{t('ads.visualSystem')}: </span>
          {sb.visual_system}
        </p>
      )}
      <ol className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
        {(sb.scenes ?? []).map((s, i) => (
          <li
            key={i}
            className="flex flex-col gap-1.5 rounded-xl border border-border bg-surface-2 p-3 text-sm"
          >
            <div className="flex items-center justify-between">
              <span className="font-semibold">{t('ads.scene', { n: i + 1 })}</span>
              <span className="text-xs text-muted tabular-nums">
                {t('ads.seconds', { count: Number(s.duration_s) || 0 })}
              </span>
            </div>
            <p dir="auto">
              <span className="text-xs font-medium text-muted">{t('ads.visual')}: </span>
              <span className="italic">{s.visual}</span>
            </p>
            {s.voiceover && (
              <p dir="auto">
                <span className="text-xs font-medium text-muted">{t('ads.voiceover')}: </span>“
                {s.voiceover}”
              </p>
            )}
            {s.on_screen_text && (
              <p dir="auto">
                <span className="text-xs font-medium text-muted">{t('ads.onScreen')}: </span>
                <span className="font-medium">{s.on_screen_text}</span>
              </p>
            )}
            {s.transition && (
              <p className="text-xs text-muted" dir="auto">
                {t('ads.transition')}: {s.transition}
              </p>
            )}
          </li>
        ))}
      </ol>
      {sb.end_card && (
        <p className="text-sm" dir="auto">
          <span className="font-medium">{t('ads.endCard')}: </span>
          {sb.end_card}
        </p>
      )}
      {sb.image_prompts?.length > 0 && (
        <div>
          <h4 className="text-sm font-semibold">{t('ads.imagePrompts')}</h4>
          <p className="text-xs text-muted">{t('ads.imagePromptsHint')}</p>
          <ul className="mt-1 list-disc ps-5 text-sm">
            {sb.image_prompts.map((p) => (
              <li key={p} dir="auto">
                {p}
              </li>
            ))}
          </ul>
        </div>
      )}
      {scrubbed && scrubbed.length > 0 && (
        <p className="text-xs text-muted">{t('ads.scrubbed', { names: scrubbed.join(', ') })}</p>
      )}
    </Card>
  );
}

function LandingEmailView({ campaignId, le }: { campaignId: string; le: LandingEmail }) {
  const { t } = useTranslation();
  const text = (k: keyof LandingEmail, label: string, multiline = false) => (
    <EditableText
      campaignId={campaignId}
      textKey={`landing_email.${k}`}
      value={String(le[k] ?? '')}
      label={label}
      multiline={multiline}
      headingLevel="h4"
    />
  );
  return (
    <section aria-labelledby="le-h" data-testid="landing-email" className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 id="le-h" className="text-lg font-semibold">
          {t('ads.landingEmail')}
        </h2>
        <Button
          variant="secondary"
          size="sm"
          data-testid="download-landing-email"
          onClick={() => saveText(landingEmailText(le), 'landing-page-and-email.txt')}
        >
          <IconDownload className="size-4" /> {t('ads.download')}
        </Button>
      </div>
      <div className="grid gap-6 lg:grid-cols-2">
        <Card className="flex flex-col gap-4 p-5">
          <h3 className="text-base font-semibold">{t('ads.landingPage')}</h3>
          {text('landing_headline', t('ads.landingHeadline'))}
          {text('landing_subhead', t('ads.landingSubhead'), true)}
          {le.landing_bullets?.length > 0 && (
            <div>
              <h4 className="text-sm font-semibold">{t('ads.landingBullets')}</h4>
              <ul className="mt-1 list-disc ps-5 text-sm">
                {le.landing_bullets.map((b) => (
                  <li key={b} dir="auto">
                    {b}
                  </li>
                ))}
              </ul>
            </div>
          )}
          {text('landing_cta', t('ads.landingCta'))}
        </Card>
        <Card className="flex flex-col gap-4 p-5">
          <h3 className="text-base font-semibold">{t('ads.email')}</h3>
          {text('email_subject', t('ads.emailSubject'))}
          {text('email_preview', t('ads.emailPreview'))}
          {text('email_body', t('ads.emailBody'), true)}
        </Card>
      </div>
      {le.rationale && (
        <p className="text-sm text-muted" dir="auto">
          {named(le.rationale)}
        </p>
      )}
    </section>
  );
}
