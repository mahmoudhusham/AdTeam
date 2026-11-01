// API client. The per-launch token arrives once in the URL (?token=...), is kept in
// sessionStorage, and is removed from the address bar.
import type {
  AssetStatus,
  CompareCampaign,
  ExperimentReport,
  ExperimentStatus,
  LearnedPrior,
  LedgerItem,
  PlaybookProposal,
  RealPreview,
  RealState,
  ComplianceTicks,
  JobStatus,
  Artifacts,
  Campaign,
  CampaignDetail,
  Estimate,
  ProgressEvent,
  Settings,
  SimSummary,
  TrackerRun,
  SystemInfo,
  TeamInfo,
  FinalPlan,
  VideoModels,
} from './types';

import { plainT } from '../i18n';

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
  /** Structured detail from the server (e.g. a cost confirmation request). */
  data?: unknown;
  constructor(status: number, message: string, data?: unknown) {
    super(message);
    this.status = status;
    this.data = data;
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
    throw new ApiError(0, plainT('errors.unreachable'));
  }
  if (!res.ok) {
    let msg = plainT('errors.generic');
    let data: unknown;
    try {
      const j = await res.json();
      msg = j.detail ?? j.error ?? msg;
      if (typeof msg !== 'string') {
        data = msg;
        const m = (msg as { message?: unknown } | null)?.message;
        msg = typeof m === 'string' ? m : plainT('errors.invalidFields');
      }
    } catch {
      /* not json */
    }
    throw new ApiError(res.status, msg, data);
  }
  const type = res.headers.get('content-type') ?? '';
  return (type.includes('json') ? await res.json() : await res.text()) as T;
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
  start: (
    id: string,
    body: { mode: string; preset: string; backend?: string; confirmed_usd?: number },
  ) =>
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
  settings: () => req<Settings>('GET', '/api/settings'),
  saveKeys: (body: Record<string, string>) => req<Settings>('PUT', '/api/settings/keys', body),
  teamRoles: () => req<{ roles: string[] }>('GET', '/api/team/roles'),
  restore: (file: File) =>
    rawPut<{ ok: boolean; campaign_files: number; kept_existing: boolean }>('/api/restore', file),
  diagnostics: () => req<string>('GET', '/api/diagnostics'),
  trackerRuns: () => req<{ runs: TrackerRun[]; full_ui: boolean }>('GET', '/api/tracker/runs'),
  trackerOpenFull: () => req<{ url: string }>('POST', '/api/tracker/open-full'),
  installerInfo: () => req<{ url: string; size_mb: number | null }>('GET', '/api/ollama/installer-info'),
  guide: () => req<string>('GET', '/api/help/guide'),
  saveSettings: (body: Partial<Omit<Settings, 'keys' | 'spent_usd'>> & Record<string, unknown>) =>
    req<Settings>('PUT', '/api/settings', body),
  tick: (id: string, itemId: string, body: { ticked: boolean; note?: string }) =>
    req<{ compliance_ticks: ComplianceTicks; pending: number }>(
      'PUT',
      `/api/campaigns/${id}/compliance/${encodeURIComponent(itemId)}`,
      body,
    ),
  assetStatus: (
    id: string,
    platform: string,
    index: number,
    status: 'approved' | 'rejected' | null,
  ) =>
    req<{ asset_status: AssetStatus }>(
      'PUT',
      `/api/campaigns/${id}/assets/${encodeURIComponent(platform)}/${index}`,
      { status },
    ),
  editText: (id: string, body: { key: string; value?: string; undo?: boolean }) =>
    req<{ value: string; can_undo: boolean }>('PUT', `/api/campaigns/${id}/text`, body),
  anotherVersion: (id: string, platform: string) =>
    req<{ job_id: string }>(
      'POST',
      `/api/campaigns/${id}/variants/${encodeURIComponent(platform)}`,
    ),
  whatIf: (id: string, body: { shares?: Record<string, number>; budget?: number; days?: number }) =>
    req<SimSummary>('POST', `/api/campaigns/${id}/whatif`, body),
  job: (id: string, jobId: string) => req<JobStatus>('GET', `/api/campaigns/${id}/jobs/${jobId}`),

  // learning loop (P5)
  learnings: (p: { status?: string; source?: string; q?: string } = {}) => {
    const qs = new URLSearchParams(Object.entries(p).filter(([, v]) => v) as [string, string][]);
    return req<{ items: LedgerItem[]; count: number }>('GET', `/api/learnings?${qs}`);
  },
  learningsCount: () => req<{ count: number }>('GET', '/api/learnings/count'),
  editLearning: (id: string, body: { statement?: string; retire?: boolean }) =>
    req<LedgerItem>('PUT', `/api/learnings/${id}`, body),
  resolveLearning: (id: string, body: { campaign_id: string; outcome: string }) =>
    req('POST', `/api/learnings/${id}/resolve`, body),
  realState: (id: string) => req<RealState>('GET', `/api/campaigns/${id}/real-results`),
  realUpload: (id: string, file: File) =>
    rawPut<RealPreview>(`/api/campaigns/${id}/real-results/upload`, file),
  realImport: (id: string, mapping: Record<string, string | null>) =>
    req<RealState>('POST', `/api/campaigns/${id}/real-results`, { mapping }),
  priors: () => req<{ learned: LearnedPrior[]; updates: number }>('GET', '/api/priors'),
  resetPriors: () => req('POST', '/api/priors/reset'),
  proposals: () => req<{ items: PlaybookProposal[] }>('GET', '/api/playbook-proposals'),
  decideProposal: (id: string, action: 'approve' | 'reject') =>
    req<PlaybookProposal>('POST', `/api/playbook-proposals/${id}/${action}`),
  allCampaigns: () => req<Campaign[]>('GET', '/api/campaigns?all=1'),
  compare: (ids: string[]) =>
    req<{ campaigns: CompareCampaign[] }>('GET', `/api/compare?ids=${ids.join(',')}`),
  blindPair: () =>
    req<{
      pair: { left: CompareCampaign; right: CompareCampaign } | null;
      remaining: number;
      rated: number;
    }>('GET', '/api/blind/pair'),
  blindRate: (body: { left_id: string; right_id: string; chosen: string }) =>
    req<{ ok: boolean; reveal: Record<string, string>; remaining: number }>(
      'POST',
      '/api/blind/rate',
      body,
    ),
  experiments: () => req<{ items: ExperimentStatus[] }>('GET', '/api/experiments'),
  startExperiment: (body: { preset: string; repeats: number; backend?: string }) =>
    req<ExperimentStatus>('POST', '/api/experiments', body),
  experimentReport: () => req<ExperimentReport>('GET', '/api/experiments/report'),

  // video (P6)
  videoModels: () => req<VideoModels>('GET', '/api/video/models'),
  makeVideo: (id: string, sketches: boolean) =>
    req<{ job_id: string }>('POST', `/api/campaigns/${id}/video`, { sketches }),
  finalPlan: (id: string, clips: boolean) =>
    req<FinalPlan>('GET', `/api/campaigns/${id}/video/final-plan?clips=${clips}`),
  makeFinal: (id: string, clips: boolean, confirmedUsd: number) =>
    req<{ job_id: string }>('POST', `/api/campaigns/${id}/video/final`, {
      clips,
      confirmed_usd: confirmedUsd,
    }),
  addPhoto: (id: string, file: File) =>
    rawPut<{ product_images: string[] }>(`/api/campaigns/${id}/photos`, file),
  clearPhotos: (id: string) =>
    req<{ product_images: string[] }>('DELETE', `/api/campaigns/${id}/photos`),
};

/** A file URL usable in <video>/<audio>/<track> src (they can't send the auth header). */
export function mediaUrl(id: string, relPath: string, bust?: number): string {
  return `${fileUrl(id, relPath)}&token=${encodeURIComponent(token)}${bust ? `&v=${bust}` : ''}`;
}

/** PUT a file as the raw request body (the API reads its name from X-Filename). */
async function rawPut<T>(path: string, file: File): Promise<T> {
  let res: Response;
  try {
    res = await fetch(path, {
      method: 'PUT',
      headers: { Authorization: `Bearer ${token}`, 'X-Filename': encodeURIComponent(file.name) },
      body: file,
    });
  } catch {
    throw new ApiError(0, plainT('errors.unreachable'));
  }
  if (!res.ok) {
    let msg = plainT('errors.generic');
    try {
      const j = await res.json();
      if (typeof (j.detail ?? j.error) === 'string') msg = j.detail ?? j.error;
    } catch {
      /* not json */
    }
    throw new ApiError(res.status, msg);
  }
  return (await res.json()) as T;
}

/** URL of a file inside the campaign folder (GET /api/campaigns/:id/file?path=...). */
export function fileUrl(id: string, relPath: string): string {
  return `/api/campaigns/${id}/file?path=${encodeURIComponent(relPath)}`;
}

/** Fetch a file with the auth header and hand it to the browser as a download. */
export async function download(path: string, fallbackName: string): Promise<void> {
  let res: Response;
  try {
    res = await fetch(path, { headers: { Authorization: `Bearer ${token}` } });
  } catch {
    throw new ApiError(0, plainT('errors.unreachable'));
  }
  if (!res.ok) {
    let msg = plainT('errors.generic');
    try {
      const j = await res.json();
      if (typeof (j.detail ?? j.error) === 'string') msg = j.detail ?? j.error;
    } catch {
      /* not json */
    }
    throw new ApiError(res.status, msg);
  }
  const cd = res.headers.get('content-disposition') ?? '';
  const m = /filename\*?=(?:UTF-8'')?"?([^";]+)"?/i.exec(cd);
  const name = m ? decodeURIComponent(m[1]) : fallbackName;
  saveBlob(await res.blob(), name);
}

/** Offer a blob as a file download via a temporary link. */
export function saveBlob(blob: Blob, name: string): void {
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = name;
  document.body.appendChild(a);
  a.click();
  a.remove();
  window.setTimeout(() => URL.revokeObjectURL(url), 10000);
}

export function eventSource(path: string): EventSource {
  const sep = path.includes('?') ? '&' : '?';
  return new EventSource(`${path}${sep}token=${encodeURIComponent(token)}`);
}
