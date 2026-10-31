import { useQuery } from '@tanstack/react-query';
import { useTranslation } from 'react-i18next';
import { Link, Navigate, useParams } from 'react-router-dom';
import { CampaignStatusChip } from '../../components/StatusChip';
import { Button } from '../../components/ui/button';
import { ErrorMessage, Message, Skeleton } from '../../components/ui/misc';
import { api, ApiError } from '../../lib/api';
import { errorText, keys } from '../../lib/queries';
import { NotFoundPage } from '../NotFoundPage';
import { DecisionCard } from './DecisionCard';
import { TeamAtWork } from './TeamAtWork';
import { WORKSPACE_TABS, type WorkspaceTab } from './tabs';
import { Workspace } from './Workspace';

export function CampaignPage() {
  const { id = '', tab } = useParams();
  const { t } = useTranslation();
  const q = useQuery({
    queryKey: keys.campaign(id),
    queryFn: () => api.campaign(id),
    refetchInterval: (query) => (query.state.data?.status === 'done' ? false : 3000),
  });

  if (q.isPending)
    return (
      <div className="flex flex-col gap-4" aria-busy="true" aria-label={t('campaign.loadingTitle')}>
        <Skeleton className="h-9 w-1/3" />
        <Skeleton className="h-4 w-1/2" />
        <div className="grid gap-4 sm:grid-cols-3">
          {[0, 1, 2, 3, 4, 5].map((k) => (
            <Skeleton key={k} className="h-32" />
          ))}
        </div>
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

  const c = q.data;
  if (c.status === 'draft') return <Navigate to={`/new/${c.id}`} replace />;

  const done = c.status === 'done';
  const showTeam = !done || tab === 'team';

  return (
    <div className="flex flex-col gap-6">
      <header className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <h1 className="text-2xl font-semibold text-text" dir="auto">
            {c.name}
          </h1>
          {c.product?.one_liner && (
            <p className="mt-1 text-muted" dir="auto">
              {c.product.one_liner}
            </p>
          )}
        </div>
        <CampaignStatusChip status={c.status} />
      </header>

      {c.is_demo && (
        <Message tone="info" testId="demo-banner">
          {t('campaign.demoBanner')}
        </Message>
      )}

      {showTeam ? (
        <>
          {done && (
            <Message
              tone="info"
              action={
                <Button size="sm" variant="secondary" asChild>
                  <Link to={`/campaign/${c.id}/overview`}>{t('campaign.backToWorkspace')}</Link>
                </Button>
              }
            >
              {t('campaign.readOnlyNote')}
            </Message>
          )}
          {c.decision && <DecisionCard campaign={c} decision={c.decision} />}
          <TeamAtWork campaign={c} readOnly={done} />
        </>
      ) : (
        <Workspace
          campaign={c}
          tab={
            (WORKSPACE_TABS as readonly string[]).includes(tab ?? '')
              ? (tab as WorkspaceTab)
              : 'overview'
          }
        />
      )}
    </div>
  );
}
