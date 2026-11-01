// The video (P6): player with captions per format, downloads, "make it again" (optionally with
// private local sketches), your own photos, the voice / sketch add-ons and the paid cloud
// "final version" behind a cost confirmation.
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useEffect, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { IconDownload } from '../../components/icons';
import { Badge } from '../../components/ui/badge';
import { Button } from '../../components/ui/button';
import { Card } from '../../components/ui/card';
import { Dialog } from '../../components/ui/dialog';
import { Progress } from '../../components/ui/progress';
import { useToast } from '../../components/ui/toast';
import { api, download, eventSource, fileUrl, mediaUrl, token } from '../../lib/api';
import { errorText, keys } from '../../lib/queries';
import type { CampaignDetail, FinalPlan, VideoArtifact, VideoFormat } from '../../lib/types';
import { cn } from '../../lib/utils';

const FORMAT_KEY = {
  '9:16': 'video.format.9x16',
  '1:1': 'video.format.1x1',
  '16:9': 'video.format.16x9',
} as const;

function useJob(campaignId: string, onDone: () => void) {
  const { t } = useTranslation();
  const toast = useToast();
  const [jobId, setJobId] = useState<string | null>(null);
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
      onDone();
      toast(t('video.ready'), 'ok');
      // eslint-disable-next-line react-hooks/set-state-in-effect
      setJobId(null);
    } else if (status === 'error') {
      toast(job.data?.error || t('video.failed'), 'danger');
      setJobId(null);
    }
  }, [status, jobId, onDone, toast, t, job.data?.error]);
  return { busy: Boolean(jobId), start: setJobId };
}

export function AddOnDownload({
  name,
  sizeMb,
  onDone,
  label,
}: {
  /** Add-on key: voice, sketch, or piper-<language>. */
  name: string;
  sizeMb: number;
  onDone: () => void;
  label?: string;
}) {
  const { t } = useTranslation();
  const toast = useToast();
  const [pct, setPct] = useState<number | null>(null);
  const es = useRef<EventSource | null>(null);
  useEffect(() => () => es.current?.close(), []);
  const start = () => {
    setPct(0);
    const src = eventSource(`/api/video/models/${name}/download`);
    es.current = src;
    src.onmessage = (m) => {
      const d = JSON.parse(m.data);
      if (d.status === 'error') {
        toast(d.message, 'danger');
        src.close();
        setPct(null);
      } else if (d.done) {
        src.close();
        setPct(null);
        onDone();
      } else if (d.total) setPct((100 * d.completed) / d.total);
    };
    src.onerror = () => {
      src.close();
      setPct(null);
      toast(t('video.addonStopped'), 'danger');
    };
  };
  if (pct !== null)
    return (
      <div className="flex min-w-48 flex-col gap-1">
        <Progress
          value={pct}
          label={label ?? t(`video.addon.${name as 'voice' | 'sketch'}.title`)}
          testId={`addon-${name}-progress`}
        />
        <span className="text-xs text-muted tabular-nums">{Math.round(pct)}%</span>
      </div>
    );
  return (
    <Button variant="secondary" size="sm" onClick={start} data-testid={`addon-${name}-get`}>
      <IconDownload className="size-4" /> {t('video.addonGet', { mb: sizeMb })}
    </Button>
  );
}

export function VideoPanel({
  campaign,
  video,
}: {
  campaign: CampaignDetail;
  video?: VideoArtifact;
}) {
  const { t } = useTranslation();
  const qc = useQueryClient();
  const toast = useToast();
  const id = campaign.id;
  const videos = video?.videos ?? [];
  const [fmt, setFmt] = useState<VideoFormat>(videos[0]?.format ?? '9:16');
  const [sketches, setSketches] = useState(Boolean(video?.sketch));
  const [finalOpen, setFinalOpen] = useState(false);
  const [clips, setClips] = useState(false);
  const fileRef = useRef<HTMLInputElement>(null);
  const models = useQuery({ queryKey: ['videoModels'], queryFn: api.videoModels });
  const refresh = () => {
    void qc.invalidateQueries({ queryKey: keys.artifacts(id) });
    void qc.invalidateQueries({ queryKey: keys.campaign(id) });
  };
  const job = useJob(id, refresh);
  const again = useMutation({
    mutationFn: () => api.makeVideo(id, sketches),
    onSuccess: (r) => job.start(r.job_id),
    onError: (e) => toast(errorText(e, t('video.failed')), 'danger'),
  });
  const plan = useQuery({
    queryKey: ['finalPlan', id, clips],
    queryFn: () => api.finalPlan(id, clips),
    enabled: finalOpen,
  });
  const final = useMutation({
    mutationFn: (p: FinalPlan) => api.makeFinal(id, clips, p.cost_usd),
    onSuccess: (r) => {
      setFinalOpen(false);
      job.start(r.job_id);
    },
    onError: (e) => toast(errorText(e, t('video.failed')), 'danger'),
  });
  const photos = useMutation({
    mutationFn: async (files: File[]) => {
      for (const f of files) await api.addPhoto(id, f);
    },
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: keys.campaign(id) });
      toast(t('video.photosAdded'), 'ok');
    },
    onError: (e) => toast(errorText(e, t('video.photoFailed')), 'danger'),
  });
  const nPhotos = campaign.product?.assets?.product_images?.length ?? 0;
  const current = videos.find((v) => v.format === fmt) ?? videos[0];
  const bust = Math.round((video as { rendered_at?: number } | undefined)?.rendered_at ?? 0);
  const busy = job.busy || again.isPending;
  const m = models.data;
  const voiceNote =
    video?.voice_mode === 'kokoro' || video?.voice_mode === 'piper'
      ? t('video.voiceLocal')
      : video?.voice_mode === 'cloud'
        ? t('video.voiceCloud')
        : video?.voice_mode === 'captions_only_language'
          ? t('video.voiceNoLanguage')
          : t('video.voiceNone');
  // Piper fallback voice (e.g. Arabic) for this campaign's language, if one exists and isn't installed.
  const lang = (campaign.product?.languages?.[0] ?? 'en').toLowerCase().split('-')[0];
  const piper = m?.piper?.[lang];
  const offerPiper = Boolean(piper && !piper.installed && (lang !== 'en' || !m?.voice.installed));
  const dl = (path: string, name: string) =>
    void download(fileUrl(id, path), name).catch((e) =>
      toast(errorText(e, t('export.failed')), 'danger'),
    );

  return (
    <Card className="flex flex-col gap-4 p-5" data-testid="video-panel">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <h3 className="text-base font-semibold">{t('video.title')}</h3>
          <p className="text-sm text-muted">
            {video?.status === 'rendered'
              ? t('video.meta', { s: Math.round(video.duration_s ?? 0), voice: voiceNote })
              : t('video.notYet')}
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          {video?.sketch && (
            <Badge tone="warn" data-testid="video-sketch-badge">
              {t('video.sketchBadge')}
            </Badge>
          )}
          {video?.final && <Badge tone="ok">{t('video.finalBadge')}</Badge>}
        </div>
      </div>

      {(video?.status === 'blocked' || video?.status === 'failed') && (
        <p className="rounded-lg border border-danger/40 bg-danger-soft p-3 text-sm" role="alert">
          {video.error}
        </p>
      )}

      {current && (
        <div className="flex flex-col gap-4 lg:flex-row">
          <div className="flex flex-col items-center gap-2 lg:w-[22rem]">
            <div role="tablist" aria-label={t('video.formats')} className="flex gap-1 self-stretch">
              {videos.map((v) => (
                <button
                  key={v.format}
                  role="tab"
                  aria-selected={v.format === current.format}
                  data-testid={`video-format-${v.format.replace(':', 'x')}`}
                  onClick={() => setFmt(v.format)}
                  className={cn(
                    'flex-1 rounded-lg border px-2 py-1 text-sm',
                    v.format === current.format
                      ? 'border-accent bg-accent/10 font-medium'
                      : 'border-border text-muted hover:bg-surface-2',
                  )}
                >
                  {t(FORMAT_KEY[v.format])}
                </button>
              ))}
            </div>
            <video
              key={current.path + bust}
              data-testid="video-player"
              controls
              preload="metadata"
              poster={mediaUrl(id, current.thumb, bust)}
              src={mediaUrl(id, current.path, bust)}
              className={cn(
                'w-full rounded-xl border border-border bg-black',
                current.format === '9:16' ? 'max-h-[34rem] max-w-[19rem]' : '',
              )}
              style={{ aspectRatio: `${current.width} / ${current.height}` }}
            >
              {video?.captions && (
                <track
                  kind="captions"
                  srcLang={video.language ?? 'en'}
                  label={t('video.captions')}
                  src={mediaUrl(id, video.captions, bust)}
                />
              )}
            </video>
          </div>
          <div className="flex flex-1 flex-col gap-3 text-sm">
            <p className="text-muted">{t('video.captionsNote')}</p>
            {video?.sketch && <p className="text-muted">{t('video.sketchNote')}</p>}
            <div className="flex flex-wrap gap-2">
              {videos.map((v) => (
                <Button
                  key={v.path}
                  variant="secondary"
                  size="sm"
                  data-testid={`video-download-${v.format.replace(':', 'x')}`}
                  onClick={() => dl(v.path, v.path.split('/').pop() ?? 'video.mp4')}
                >
                  <IconDownload className="size-4" /> {t('video.downloadFormat', { f: v.format })}
                </Button>
              ))}
              {video?.captions && (
                <Button
                  variant="secondary"
                  size="sm"
                  onClick={() => dl(video.captions as string, 'captions.vtt')}
                >
                  <IconDownload className="size-4" /> {t('video.downloadCaptions')}
                </Button>
              )}
              {video?.voiceover && (
                <Button
                  variant="secondary"
                  size="sm"
                  onClick={() => dl(video.voiceover as string, 'voiceover.wav')}
                >
                  <IconDownload className="size-4" /> {t('video.downloadVoice')}
                </Button>
              )}
            </div>
          </div>
        </div>
      )}

      <div className="flex flex-col gap-3 rounded-xl border border-border bg-surface-2 p-4 text-sm">
        <h4 className="font-semibold">{t('video.changeTitle')}</h4>
        <div className="flex flex-wrap items-center gap-2">
          <input
            ref={fileRef}
            type="file"
            accept="image/png,image/jpeg,image/webp"
            multiple
            className="hidden"
            data-testid="video-photo-input"
            onChange={(e) => {
              const files = Array.from(e.target.files ?? []);
              if (files.length) photos.mutate(files);
              e.target.value = '';
            }}
          />
          <Button
            variant="secondary"
            size="sm"
            disabled={photos.isPending}
            onClick={() => fileRef.current?.click()}
          >
            {t('video.addPhotos')}
          </Button>
          <span className="text-muted">
            {nPhotos ? t('video.photosCount', { count: nPhotos }) : t('video.photosNone')}
          </span>
        </div>
        <label className="flex items-start gap-2">
          <input
            type="checkbox"
            className="mt-1 size-4 accent-[var(--color-accent)]"
            checked={sketches}
            disabled={!m?.sketch.installed || !m?.sketch.runtime}
            onChange={(e) => setSketches(e.target.checked)}
            data-testid="video-sketches"
          />
          <span>
            {t('video.useSketches')}
            <span className="block text-xs text-muted">{t('video.useSketchesHint')}</span>
          </span>
        </label>
        <div className="flex flex-wrap gap-2">
          <Button disabled={busy} onClick={() => again.mutate()} data-testid="video-make-again">
            {busy ? t('video.working') : t('video.makeAgain')}
          </Button>
          <Button
            variant="secondary"
            disabled={busy}
            onClick={() => setFinalOpen(true)}
            data-testid="video-final"
          >
            {t('video.makeFinal')}
          </Button>
        </div>
      </div>

      {m && (!m.voice.installed || !m.sketch.installed) && (
        <div className="flex flex-col gap-3 text-sm" data-testid="video-addons">
          <h4 className="font-semibold">{t('video.addonsTitle')}</h4>
          {(['voice', 'sketch'] as const)
            .filter((k) => !m[k].installed)
            .map((k) => (
              <div
                key={k}
                className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-border p-3"
              >
                <div className="max-w-xl">
                  <p className="font-medium">{t(`video.addon.${k}.title`)}</p>
                  <p className="text-xs text-muted">{t(`video.addon.${k}.body`)}</p>
                  <p className="text-xs text-muted">{t('video.licence', { l: m[k].licence })}</p>
                </div>
                <AddOnDownload
                  name={k}
                  sizeMb={m[k].size_mb}
                  onDone={() => void models.refetch()}
                />
              </div>
            ))}
        </div>
      )}
      {offerPiper && piper && (
        <div
          className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-border p-3 text-sm"
          data-testid="video-piper"
        >
          <div className="max-w-xl">
            <p className="font-medium">{t('video.piperTitle')}</p>
            <p className="text-xs text-muted">{t('video.piperBody')}</p>
            <p className="text-xs text-muted">{t('video.licence', { l: piper.licence })}</p>
          </div>
          <AddOnDownload
            name={piper.key}
            label={t('video.piperTitle')}
            sizeMb={piper.size_mb}
            onDone={() => void models.refetch()}
          />
        </div>
      )}
      {m?.voice.installed && (
        <div className="flex flex-wrap items-center gap-2 text-sm">
          <span className="text-muted">{t('video.voiceSample')}</span>
          <audio
            controls
            preload="none"
            src={`/api/video/voice-sample?token=${encodeURIComponent(token)}`}
            className="h-8"
          />
        </div>
      )}

      <Dialog
        open={finalOpen}
        onOpenChange={setFinalOpen}
        title={t('video.finalTitle')}
        description={t('video.finalBody')}
        testId="video-final-dialog"
        footer={
          <>
            <Button variant="secondary" onClick={() => setFinalOpen(false)}>
              {t('common.cancel')}
            </Button>
            <Button
              disabled={!plan.data || Boolean(plan.data.blocked) || final.isPending}
              onClick={() => plan.data && final.mutate(plan.data)}
              data-testid="video-final-confirm"
            >
              {plan.data
                ? t('video.finalConfirm', { cost: plan.data.cost_usd.toFixed(2) })
                : t('video.working')}
            </Button>
          </>
        }
      >
        {plan.isError && (
          <p className="text-sm text-danger">{errorText(plan.error, t('video.failed'))}</p>
        )}
        {plan.data && (
          <div className="flex flex-col gap-3 text-sm">
            <label className="flex items-center gap-2">
              <input
                type="checkbox"
                className="size-4"
                checked={clips}
                onChange={(e) => setClips(e.target.checked)}
              />
              {t('video.finalClips', { s: plan.data.clip_seconds || 5 })}
            </label>
            <p className="text-2xl font-semibold tabular-nums" data-testid="video-final-cost">
              ${plan.data.cost_usd.toFixed(2)}
            </p>
            <p className="text-muted">
              {t('video.finalLimit', {
                left: plan.data.spend_left_usd.toFixed(2),
                limit: plan.data.spend_limit_usd.toFixed(2),
                checked: plan.data.prices_checked,
              })}
            </p>
            <div>
              <p className="font-medium">{t('video.finalSends')}</p>
              <ol className="mt-1 list-decimal ps-5 text-xs text-muted">
                {plan.data.prompts.map((p, i) => (
                  <li key={i} dir="auto">
                    {p}
                  </li>
                ))}
              </ol>
              <p className="mt-1 text-xs text-muted">{t('video.finalPrivacy')}</p>
            </div>
            {plan.data.blocked && (
              <p
                className="rounded-lg border border-warn/40 bg-warn-soft p-3"
                role="alert"
                data-testid="video-final-blocked"
              >
                {plan.data.blocked}
              </p>
            )}
          </div>
        )}
      </Dialog>
    </Card>
  );
}
