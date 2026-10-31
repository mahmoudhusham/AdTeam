// API client. The per-launch token arrives once in the URL (?token=...), is kept in
// sessionStorage, and is removed from the address bar.
import type {
  Artifacts,
  Campaign,
  CampaignDetail,
  Estimate,
  ProgressEvent,
  Settings,
  SystemInfo,
  TeamInfo,
} from './types';

const KEY = 'adteam-token';

function readToken(): string {
  const url = new URL(window.location.href);
  const fromUrl = url.searchParams.get('token');
  if (fromUrl) {
    try {
      sessionStorage.setItem(KEY, fromUrl);
    } catch {
      /* storage blocked: keep it in memory */
    }
    url.searchParams.delete('token');
    window.history.replaceState(null, '', url.pathname + url.search + url.hash);
    return fromUrl;
  }
  try {
    return sessionStorage.getItem(KEY) ?? '';
  } catch {
    return '';
  }
}

export const token = readToken();

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

async function req<T>(method: string, path: string, body?: unknown): Promise<T> {
  let res: Response;
  try {
    res = await fetch(path, {
      method,
      headers: {
        Authorization: `Bearer ${token}`,
        ...(body !== undefined ? { 'Content-Type': 'application/json' } : {}),
      },
      body: body !== undefined ? JSON.stringify(body) : undefined,
    });
  } catch {
    throw new ApiError(0, "Can't reach the AdTeam engine. Close and reopen the app.");
  }
  if (!res.ok) {
    let msg = 'Something went wrong. Please try again.';
    try {
      const j = await res.json();
      msg = j.detail ?? j.error ?? msg;
      if (typeof msg !== 'string') msg = 'Some fields are not valid. Please check them.';
    } catch {
      /* not json */
    }
    throw new ApiError(res.status, msg);
  }
  return (await res.json()) as T;
}

export const api = {
  system: () => req<SystemInfo>('GET', '/api/system'),
  firstRunDone: () => req('POST', '/api/system/first-run-done'),
  startOllama: () => req<{ running: boolean }>('POST', '/api/ollama/start'),
  team: (preset?: string) => req<TeamInfo>('GET', `/api/team${preset ? `?preset=${preset}` : ''}`),
  estimate: (preset: string, backend?: string) =>
    req<Estimate>('GET', `/api/estimate?preset=${preset}${backend ? `&backend=${backend}` : ''}`),
  campaigns: () => req<Campaign[]>('GET', '/api/campaigns'),
  campaign: (id: string) => req<CampaignDetail>('GET', `/api/campaigns/${id}`),
  createCampaign: (product: unknown = {}) => req<Campaign>('POST', '/api/campaigns', { product }),
  saveDraft: (id: string, body: Record<string, unknown>) =>
    req<Campaign>('PUT', `/api/campaigns/${id}`, body),
  deleteDraft: (id: string) => req('DELETE', `/api/campaigns/${id}`),
  start: (id: string, body: { mode: string; preset: string; backend?: string }) =>
    req('POST', `/api/campaigns/${id}/start`, body),
  pause: (id: string) => req('POST', `/api/campaigns/${id}/pause`),
  cancel: (id: string) => req('POST', `/api/campaigns/${id}/cancel`),
  activity: (id: string) =>
    req<{ events: ProgressEvent[]; last_id: number }>('GET', `/api/campaigns/${id}/activity`),
  answer: (decisionId: string, answer: unknown) =>
    req('POST', `/api/decisions/${decisionId}`, { answer }),
  artifacts: (id: string) => req<Artifacts>('GET', `/api/campaigns/${id}/artifacts`),
  editCopy: (id: string, platform: string, body: unknown) =>
    req<{ copy: unknown; can_undo: boolean }>('PUT', `/api/campaigns/${id}/copy/${platform}`, body),
  describe: (name: string, notes: string, backend?: string) =>
    req<{ description: string }>('POST', '/api/assist/describe', { name, notes, backend }),
  demo: () => req<Campaign>('POST', '/api/demo'),
  saveSettings: (body: Partial<{ preset: string; max_spend_usd: number }>) =>
    req<Settings>('PUT', '/api/settings', body),
};

export function eventSource(path: string): EventSource {
  const sep = path.includes('?') ? '&' : '?';
  return new EventSource(`${path}${sep}token=${encodeURIComponent(token)}`);
}
