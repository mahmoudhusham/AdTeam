import { describe, expect, it } from 'vitest';
import { deriveAgents, latestByAgent, maxProgress } from './agentStatus';
import type { ProgressEvent, TeamAgent } from './types';

const team: TeamAgent[] = [
  {
    id: 'account_director',
    title: 'Account Director',
    roles: ['account_director'],
    tier: 'strategic',
    avatar: 'compass',
  },
  { id: 'planner', title: 'Planner', roles: ['researcher'], tier: 'worker', avatar: 'magnifier' },
  { id: 'copywriter', title: 'Copywriter', roles: ['copywriter'], tier: 'worker', avatar: 'pen' },
];

let n = 0;
const ev = (
  agent: string,
  status: ProgressEvent['status'],
  extra: Partial<ProgressEvent> = {},
): ProgressEvent => ({
  id: ++n,
  ts: 1000 + n,
  agent,
  status,
  message: `${agent} ${status}`,
  ...extra,
});

describe('agent status from events', () => {
  it('uses the latest event per agent and defaults to waiting', () => {
    const events = [
      ev('account_director', 'working'),
      ev('account_director', 'done', { progress: 0.1 }),
      ev('planner', 'working', { message: 'The Planner is researching the market' }),
    ];
    const views = deriveAgents(team, events, 'running');
    expect(views.map((v) => [v.id, v.state])).toEqual([
      ['account_director', 'done'],
      ['planner', 'working'],
      ['copywriter', 'waiting'],
    ]);
    expect(views[1].message).toBe('The Planner is researching the market');
  });

  it('keeps the plain message when streaming chunks arrive', () => {
    const events = [
      ev('planner', 'working', { message: 'Researching' }),
      ev('planner', 'working', { message: 'Researching', partial_text: '{"mar' }),
    ];
    expect(latestByAgent(events).planner.message).toBe('Researching');
  });

  it('adds code steps that are not in the team', () => {
    const views = deriveAgents(
      team,
      [ev('simulator', 'working'), ev('report', 'waiting')],
      'running',
    );
    const code = views.filter((v) => v.isCode);
    expect(code.map((v) => v.title)).toEqual(['Simulator', 'Report writer']);
  });

  it('reflects the campaign state', () => {
    const working = [ev('copywriter', 'working')];
    expect(deriveAgents(team, working, 'error').find((v) => v.id === 'copywriter')?.state).toBe(
      'error',
    );
    expect(deriveAgents(team, working, 'paused').find((v) => v.id === 'copywriter')?.state).toBe(
      'waiting',
    );
    expect(deriveAgents(team, working, 'done').every((v) => v.state === 'done')).toBe(true);
    const asked = [ev('account_director', 'needs_you')];
    expect(deriveAgents(team, asked, 'needs_you')[0].state).toBe('needs_you');
    expect(deriveAgents(team, asked, 'queued')[0].state).toBe('waiting');
  });

  it('takes the highest progress value', () => {
    expect(
      maxProgress([
        ev('a', 'done', { progress: 0.2 }),
        ev('b', 'done', { progress: 0.55 }),
        ev('c', 'working'),
      ]),
    ).toBe(0.55);
    expect(maxProgress([])).toBe(0);
  });
});
