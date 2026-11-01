import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Link, useNavigate } from 'react-router-dom';
import { IconArrowRight, IconBook, IconPlus, IconSparkle } from '../components/icons';
import { ProductPlaceholder } from '../components/ProductPlaceholder';
import { CampaignStatusChip } from '../components/StatusChip';
import { Badge } from '../components/ui/badge';
import { Button } from '../components/ui/button';
import { Card } from '../components/ui/card';
import { Dialog } from '../components/ui/dialog';
import { ErrorMessage, Skeleton } from '../components/ui/misc';
import { useToast } from '../components/ui/toast';
import { Tooltip } from '../components/ui/tooltip';
import { api } from '../lib/api';
import { fmtDate } from '../lib/format';
import { errorText, keys, useSystem } from '../lib/queries';
import type { Campaign } from '../lib/types';
import { campaignLink } from '../lib/utils';

export function HomePage() {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const qc = useQueryClient();
  const toast = useToast();
  const sys = useSystem();
  const learnCount = useQuery({ queryKey: ['learnings', 'count'], queryFn: api.learningsCount });
  const list = useQuery({
    queryKey: keys.campaigns,
    queryFn: api.campaigns,
    refetchInterval: 10000,
  });

  useEffect(() => {
    if (sys.data && !sys.data.first_run_done) navigate('/setup', { replace: true });
  }, [sys.data, navigate]);

  const create = useMutation({
    mutationFn: () => api.createCampaign(),
    onSuccess: (c) => {
      void qc.invalidateQueries({ queryKey: keys.campaigns });
      navigate(`/new/${c.id}`);
    },
    onError: (e) => toast(errorText(e, t('home.createFailed')), 'danger'),
  });
  const demo = useMutation({
    mutationFn: api.demo,
    onSuccess: (c) => {
      void qc.invalidateQueries({ queryKey: keys.campaigns });
      navigate(`/campaign/${c.id}`);
    },
    onError: (e) => toast(errorText(e, t('home.demoFailed')), 'danger'),
  });

  // Drafts the user never even named are noise ("Start my first campaign" makes one at once).
  const campaigns = (list.data ?? []).filter(
    (c) => !(c.status === 'draft' && !c.product?.name?.trim()),
  );
  const hasDemo = campaigns.some((c) => c.is_demo);
  const resume = campaigns.find(
    (c) => !c.is_demo && ['needs_you', 'running', 'queued', 'paused', 'draft'].includes(c.status),
  );

  return (
    <div className="flex flex-col gap-8">
      <section className="flex flex-col gap-5 rounded-2xl border border-border bg-surface p-6 shadow-card sm:flex-row sm:items-center sm:justify-between sm:p-8">
        <div className="max-w-xl">
          <h1 className="text-2xl font-semibold text-text sm:text-3xl">{t('home.title')}</h1>
          <p className="mt-2 leading-relaxed text-muted">{t('home.subtitle')}</p>
        </div>
        <Button
          size="lg"
          data-testid="new-campaign"
          onClick={() => create.mutate()}
          disabled={create.isPending}
        >
          <IconPlus className="size-5" />
          {create.isPending ? t('home.creating') : t('home.newCampaign')}
        </Button>
      </section>

      {resume && (
        <section aria-labelledby="continue-h">
          <h2 id="continue-h" className="mb-3 text-lg font-semibold">
            {t('home.continueTitle')}
          </h2>
          <Link
            to={campaignLink(resume)}
            data-testid="continue"
            className="flex flex-wrap items-center gap-4 rounded-xl border border-accent/40 bg-accent-soft p-4 text-accent-ink transition-colors hover:border-accent"
          >
            <div className="min-w-0 flex-1">
              <p className="truncate font-semibold" dir="auto">
                {resume.name || t('home.untitled')}
              </p>
              <p className="text-sm">
                {resume.status === 'draft'
                  ? t('home.continueDraft')
                  : resume.status === 'needs_you'
                    ? t('home.continueNeedsYou')
                    : t('home.continueRunning')}
              </p>
            </div>
            <CampaignStatusChip status={resume.status} />
            <IconArrowRight className="size-5" />
          </Link>
        </section>
      )}

      <div className="grid gap-8 lg:grid-cols-[1fr_17rem]">
        <section aria-labelledby="campaigns-h" className="min-w-0">
          <h2 id="campaigns-h" className="mb-3 text-lg font-semibold">
            {t('home.title')}
          </h2>
          {list.isPending ? (
            <div className="grid gap-4 sm:grid-cols-2">
              {[0, 1].map((k) => (
                <Skeleton key={k} className="h-56" />
              ))}
            </div>
          ) : list.isError ? (
            <ErrorMessage
              message={errorText(list.error, t('errors.loadFailed'))}
              onRetry={() => void list.refetch()}
              retryLabel={t('common.retry')}
            />
          ) : (
            <div className="grid gap-4 sm:grid-cols-2">
              {!hasDemo && (
                <Card
                  data-testid="open-demo-card"
                  className="flex flex-col gap-3 border-dashed p-5"
                >
                  <span className="grid size-10 place-items-center rounded-full bg-accent-soft text-accent-ink">
                    <IconSparkle className="size-5" />
                  </span>
                  <h3 className="font-semibold">{t('home.demoTitle')}</h3>
                  <p className="flex-1 text-sm leading-relaxed text-muted">{t('home.demoBody')}</p>
                  <Button
                    variant="secondary"
                    data-testid="open-demo"
                    onClick={() => demo.mutate()}
                    disabled={demo.isPending}
                    className="self-start"
                  >
                    {demo.isPending ? t('home.demoOpening') : t('home.demoButton')}
                  </Button>
                </Card>
              )}
              {campaigns.map((c) => (
                <CampaignCard key={c.id} c={c} />
              ))}
            </div>
          )}
          {list.isSuccess && campaigns.length === 0 && (
            <p className="mt-4 text-sm text-muted">
              <span className="font-medium text-text">{t('home.emptyTitle')}.</span>{' '}
              {t('home.emptyBody')}
            </p>
          )}
        </section>

        <aside className="flex flex-col gap-4">
          <Card className="p-5">
            <Tooltip content={t('home.learningsHint')}>
              <h2 tabIndex={0} className="text-sm font-semibold text-muted">
                {t('home.learnings')}
              </h2>
            </Tooltip>
            <p data-testid="learnings-count" className="mt-1 text-3xl font-semibold text-text">
              {learnCount.data?.count ?? 0}
            </p>
            <p className="mt-1 text-xs leading-relaxed text-muted">{t('home.learningsHint')}</p>
          </Card>
          <Card className="p-5">
            <Link
              to="/glossary"
              className="flex items-center gap-2 text-sm font-medium text-accent-ink hover:underline"
            >
              <IconBook className="size-4" /> {t('glossary.learnMore')}
            </Link>
          </Card>
        </aside>
      </div>
    </div>
  );
}

function CampaignCard({ c }: { c: Campaign }) {
  const { t } = useTranslation();
  const qc = useQueryClient();
  const toast = useToast();
  const [confirm, setConfirm] = useState(false);
  const del = useMutation({
    mutationFn: () => api.deleteDraft(c.id),
    onSuccess: () => {
      setConfirm(false);
      void qc.invalidateQueries({ queryKey: keys.campaigns });
    },
    onError: (e) => toast(errorText(e, t('home.deleteFailed')), 'danger'),
  });
  return (
    <div className="relative">
      {c.status === 'draft' && (
        <>
          <Button
            size="sm"
            variant="secondary"
            data-testid={`delete-draft-${c.id}`}
            className="absolute end-3 top-3 z-10"
            onClick={() => setConfirm(true)}
          >
            {t('home.deleteDraft')}
          </Button>
          <Dialog
            open={confirm}
            onOpenChange={setConfirm}
            title={t('home.deleteTitle')}
            description={t('home.deleteBody', { name: c.name || t('home.untitled') })}
            footer={
              <>
                <Button variant="secondary" onClick={() => setConfirm(false)}>
                  {t('home.deleteKeep')}
                </Button>
                <Button
                  variant="danger"
                  data-testid={`delete-draft-confirm-${c.id}`}
                  onClick={() => del.mutate()}
                  disabled={del.isPending}
                >
                  {t('home.deleteDraft')}
                </Button>
              </>
            }
          />
        </>
      )}
      <CampaignLink c={c} />
    </div>
  );
}

function CampaignLink({ c }: { c: Campaign }) {
  const { t } = useTranslation();
  return (
    <Link
      to={campaignLink(c)}
      data-testid={`campaign-card-${c.id}`}
      className="group flex h-full flex-col overflow-hidden rounded-xl border border-border bg-surface shadow-card transition-colors hover:border-accent"
    >
      <ProductPlaceholder label={t('home.productImage')} className="h-28" />
      <div className="flex flex-1 flex-col gap-2 p-4">
        <div className="flex flex-wrap items-center gap-2">
          <CampaignStatusChip status={c.status} />
          {c.is_demo && <Badge tone="accent">{t('home.demoChip')}</Badge>}
        </div>
        <h3 className="line-clamp-2 font-semibold text-text group-hover:text-accent-ink" dir="auto">
          {c.name || t('home.untitled')}
        </h3>
        {c.product?.one_liner && (
          <p className="line-clamp-2 text-sm text-muted" dir="auto">
            {c.product.one_liner}
          </p>
        )}
        {c.status === 'done' && c.headline && (
          <p className="line-clamp-3 rounded-lg bg-surface-2 p-2 text-sm text-text" dir="auto">
            {c.headline}
          </p>
        )}
        <p className="mt-auto pt-1 text-xs text-muted">
          {t('home.edited', { date: fmtDate(c.updated) })}
        </p>
      </div>
    </Link>
  );
}
