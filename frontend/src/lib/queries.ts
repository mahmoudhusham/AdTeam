import { MutationCache, QueryCache, QueryClient, useQuery } from '@tanstack/react-query';
import { api, ApiError } from './api';

export const UNAUTHORIZED_EVENT = 'adteam:unauthorized';

function onAnyError(e: unknown) {
  if (e instanceof ApiError && e.status === 401)
    window.dispatchEvent(new Event(UNAUTHORIZED_EVENT));
}

export const queryClient = new QueryClient({
  queryCache: new QueryCache({ onError: onAnyError }),
  mutationCache: new MutationCache({ onError: onAnyError }),
  defaultOptions: {
    queries: {
      retry: (n, e) => !(e instanceof ApiError && [401, 403, 404].includes(e.status)) && n < 2,
      refetchOnWindowFocus: true,
      staleTime: 2000,
    },
  },
});

export const keys = {
  system: ['system'] as const,
  campaigns: ['campaigns'] as const,
  campaign: (id: string) => ['campaign', id] as const,
  artifacts: (id: string) => ['artifacts', id] as const,
  activity: (id: string) => ['activity', id] as const,
  team: (preset: string) => ['team', preset] as const,
  estimate: (preset: string) => ['estimate', preset] as const,
};

export const settingsKey = ['settings'] as const;

export function useSettings() {
  return useQuery({ queryKey: settingsKey, queryFn: api.settings });
}

export function useSystem(poll = 15000) {
  return useQuery({ queryKey: keys.system, queryFn: api.system, refetchInterval: poll });
}

export function useEstimate(preset: string | undefined, backend?: string) {
  return useQuery({
    queryKey: [...keys.estimate(preset ?? ''), backend ?? ''],
    queryFn: () => api.estimate(preset as string, backend),
    enabled: Boolean(preset),
    staleTime: 60000,
  });
}

/** Message to show for any thrown error; never raw JSON or stack traces. */
export function errorText(e: unknown, fallback: string): string {
  if (e instanceof ApiError && e.message && e.status !== 500) return e.message;
  return fallback;
}

/** True when an error looks like "the AI engine isn't running". */
export function isEngineError(e: unknown): boolean {
  return e instanceof ApiError && e.status === 503;
}
