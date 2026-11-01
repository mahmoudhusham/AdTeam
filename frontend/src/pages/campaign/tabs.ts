export const WORKSPACE_TABS = [
  'overview',
  'strategy',
  'ads',
  'plan',
  'partners',
  'pr',
  'results',
  'real',
  'compliance',
  'learnings',
  'export',
] as const;

export type WorkspaceTab = (typeof WORKSPACE_TABS)[number];
