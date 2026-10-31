export const WORKSPACE_TABS = [
  'overview',
  'ads',
  'plan',
  'partners',
  'pr',
  'results',
  'compliance',
  'learnings',
  'export',
] as const;

export type WorkspaceTab = (typeof WORKSPACE_TABS)[number];
