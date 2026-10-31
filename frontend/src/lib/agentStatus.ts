// Derive each agent's state for the org chart from the progress events.
import type { CampaignStatus, ProgressEvent, TeamAgent } from './types';

export type AgentState =
  'waiting' | 'working' | 'reviewing' | 'done' | 'needs_you' | 'error' | 'skipped';

export interface AgentView {
  id: string;
  title: string;
  roles: string[];
  avatar: string;
  isCode: boolean;
  state: AgentState;
  message: string;
  stream: string;
}

/** Names for pipeline steps that run as plain code, not AI agents. */
export const CODE_NODES: Record<string, { title: string; avatar: string }> = {
  simulator: { title: 'Simulator', avatar: 'graph' },
  report: { title: 'Report writer', avatar: 'pen' },
  marketing_ops: { title: 'Marketing ops', avatar: 'gear' },
  video_producer: { title: 'Video producer', avatar: 'clapper' },
};

/** Ids the backend uses for housekeeping messages; never shown as team members. */
const SYSTEM_IDS = new Set(['', 'system', 'worker', 'job', 'campaign']);

export interface LatestByAgent {
  [agent: string]: { status: ProgressEvent['status']; message: string; id: number };
}

export function latestByAgent(events: ProgressEvent[]): LatestByAgent {
  const out: LatestByAgent = {};
  const sorted = [...events].sort((a, b) => a.id - b.id);
  for (const e of sorted) {
    if (!e.agent) continue;
    const prev = out[e.agent];
    out[e.agent] = {
      status: e.status,
      // Streaming chunks keep the previous plain message.
      message: e.partial_text && prev ? prev.message : e.message || prev?.message || '',
      id: e.id,
    };
  }
  return out;
}

export function adjustForCampaign(state: AgentState, campaign: CampaignStatus): AgentState {
  if (campaign === 'done') return state === 'error' || state === 'skipped' ? state : 'done';
  if (state === 'needs_you' && campaign !== 'needs_you') return 'waiting';
  if (state === 'working' || state === 'reviewing') {
    if (campaign === 'error') return 'error';
    if (campaign === 'paused' || campaign === 'cancelled') return 'waiting';
  }
  return state;
}

export function deriveAgents(
  team: TeamAgent[],
  events: ProgressEvent[],
  campaign: CampaignStatus,
  streams: Record<string, string> = {},
): AgentView[] {
  const latest = latestByAgent(events);
  const teamIds = new Set(team.map((a) => a.id));
  const views: AgentView[] = team.map((a) => {
    const l = latest[a.id];
    // Agents whose roles aren't part of this version's process never get events.
    const inactive = a.active === false && !l;
    return {
      id: a.id,
      title: a.title,
      roles: a.roles,
      avatar: a.avatar,
      isCode: false,
      state: inactive
        ? 'skipped'
        : adjustForCampaign((l?.status as AgentState) ?? 'waiting', campaign),
      message: l?.message ?? '',
      stream: streams[a.id] ?? '',
    };
  });
  const extra = Object.keys(latest).filter((id) => !teamIds.has(id) && !SYSTEM_IDS.has(id));
  for (const id of extra) {
    const known = CODE_NODES[id];
    const l = latest[id];
    views.push({
      id,
      title: known?.title ?? id.replace(/[_-]+/g, ' ').replace(/^./, (c) => c.toUpperCase()),
      roles: [],
      avatar: known?.avatar ?? 'gear',
      isCode: true,
      state: adjustForCampaign(l.status as AgentState, campaign),
      message: l.message,
      stream: streams[id] ?? '',
    });
  }
  return views;
}

export function maxProgress(events: ProgressEvent[]): number {
  let m = 0;
  for (const e of events) if (typeof e.progress === 'number' && e.progress > m) m = e.progress;
  return Math.min(1, m);
}
