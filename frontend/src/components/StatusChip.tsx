import { useTranslation } from 'react-i18next';
import type { AgentState } from '../lib/agentStatus';
import type { CampaignStatus } from '../lib/types';
import { Badge, type Tone } from './ui/badge';

const CAMPAIGN_TONES: Record<CampaignStatus, Tone> = {
  draft: 'neutral',
  queued: 'neutral',
  running: 'accent',
  needs_you: 'warn',
  done: 'ok',
  error: 'danger',
  cancelled: 'neutral',
  paused: 'neutral',
};

export function CampaignStatusChip({ status }: { status: CampaignStatus }) {
  const { t } = useTranslation();
  return (
    <Badge
      tone={CAMPAIGN_TONES[status] ?? 'neutral'}
      data-testid="status-chip"
      data-status={status}
    >
      {t(`status.${status}`)}
    </Badge>
  );
}

const AGENT_TONES: Record<AgentState, Tone> = {
  waiting: 'neutral',
  working: 'accent',
  reviewing: 'accent',
  done: 'ok',
  needs_you: 'warn',
  error: 'danger',
  skipped: 'neutral',
};

export function AgentStateChip({ state }: { state: AgentState }) {
  const { t } = useTranslation();
  return (
    <Badge tone={AGENT_TONES[state]}>
      {(state === 'working' || state === 'reviewing') && (
        <span className="size-1.5 animate-pulse rounded-full bg-current" aria-hidden="true" />
      )}
      {t(`agentState.${state}`)}
    </Badge>
  );
}
