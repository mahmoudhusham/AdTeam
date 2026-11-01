import * as Tabs from '@radix-ui/react-tabs';
import { useQuery } from '@tanstack/react-query';
import { useTranslation } from 'react-i18next';
import { Link, useNavigate } from 'react-router-dom';
import { ErrorMessage, Skeleton } from '../../components/ui/misc';
import { api } from '../../lib/api';
import { errorText, keys } from '../../lib/queries';
import type { CampaignDetail } from '../../lib/types';
import { AdsTab } from './AdsTab';
import { ComplianceTab } from './ComplianceTab';
import { ExportTab } from './ExportTab';
import { LearningsTab } from './LearningsTab';
import { OverviewTab } from './OverviewTab';
import { PartnersTab } from './PartnersTab';
import { PlanTab } from './PlanTab';
import { PrTab } from './PrTab';
import { RealResultsTab } from './RealResultsTab';
import { ResultsTab } from './ResultsTab';
import { StrategyTab } from './StrategyTab';
import { WORKSPACE_TABS, type WorkspaceTab } from './tabs';

export function Workspace({ campaign, tab }: { campaign: CampaignDetail; tab: WorkspaceTab }) {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const arts = useQuery({
    queryKey: keys.artifacts(campaign.id),
    queryFn: () => api.artifacts(campaign.id),
  });

  return (
    <div className="flex flex-col gap-4">
      <div className="flex justify-end">
        <Link
          to={`/campaign/${campaign.id}/team`}
          data-testid="see-team"
          className="text-sm font-medium text-accent-ink underline-offset-4 hover:underline"
        >
          {t('campaign.seeTeam')}
        </Link>
      </div>
      <Tabs.Root
        value={tab}
        onValueChange={(v) => navigate(`/campaign/${campaign.id}/${v}`, { replace: true })}
      >
        <Tabs.List
          aria-label={t('tabs.label')}
          className="flex flex-wrap gap-1 border-b border-border"
        >
          {WORKSPACE_TABS.map((k) => (
            <Tabs.Trigger
              key={k}
              value={k}
              data-testid={`tab-${k}`}
              className="-mb-px rounded-t-lg border-b-2 border-transparent px-3 py-2 text-sm font-medium text-muted hover:text-text data-[state=active]:border-accent data-[state=active]:text-accent-ink"
            >
              {t(`tabs.${k}`)}
            </Tabs.Trigger>
          ))}
        </Tabs.List>
        <div className="pt-6">
          {arts.isPending ? (
            <div className="flex flex-col gap-4">
              <Skeleton className="h-24" />
              <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
                {[0, 1, 2, 3].map((k) => (
                  <Skeleton key={k} className="h-32" />
                ))}
              </div>
            </div>
          ) : arts.isError ? (
            <ErrorMessage
              message={errorText(arts.error, t('errors.loadFailed'))}
              onRetry={() => void arts.refetch()}
              retryLabel={t('common.retry')}
            />
          ) : (
            <>
              <Tabs.Content value="overview" className="outline-none">
                <OverviewTab campaign={campaign} arts={arts.data} />
              </Tabs.Content>
              <Tabs.Content value="strategy" className="outline-none">
                <StrategyTab arts={arts.data} />
              </Tabs.Content>
              <Tabs.Content value="ads" className="outline-none">
                <AdsTab campaign={campaign} arts={arts.data} />
              </Tabs.Content>
              <Tabs.Content value="plan" className="outline-none">
                <PlanTab campaign={campaign} arts={arts.data} />
              </Tabs.Content>
              <Tabs.Content value="partners" className="outline-none">
                <PartnersTab campaign={campaign} arts={arts.data} />
              </Tabs.Content>
              <Tabs.Content value="pr" className="outline-none">
                <PrTab campaign={campaign} arts={arts.data} />
              </Tabs.Content>
              <Tabs.Content value="results" className="outline-none">
                <ResultsTab campaign={campaign} arts={arts.data} />
              </Tabs.Content>
              <Tabs.Content value="real" className="outline-none">
                <RealResultsTab campaign={campaign} />
              </Tabs.Content>
              <Tabs.Content value="compliance" className="outline-none">
                <ComplianceTab campaign={campaign} arts={arts.data} />
              </Tabs.Content>
              <Tabs.Content value="learnings" className="outline-none">
                <LearningsTab arts={arts.data} />
              </Tabs.Content>
              <Tabs.Content value="export" className="outline-none">
                <ExportTab campaign={campaign} arts={arts.data} />
              </Tabs.Content>
            </>
          )}
        </div>
      </Tabs.Root>
    </div>
  );
}
