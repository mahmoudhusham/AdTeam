export type Range = { p10: number; p50: number; p90: number };

export interface Product {
  name: string;
  one_liner: string;
  description: string;
  category: string;
  price: { amount: number; currency: string } | null;
  target_markets: { country: string; cities: string[] }[];
  languages: string[];
  objective: 'awareness' | 'consideration' | 'conversion' | 'launch';
  budget: { amount: number; currency: string };
  flight: { start: string; end: string };
  brand_voice: string;
  must_say: string[];
  must_not_say: string[];
  competitors: string[];
  landing_url: string;
  constraints: string[];
  who_buys: string;
  regulated: boolean;
  assets?: { logo: string; product_images: string[]; product_videos: string[] };
}

export type CampaignStatus =
  'draft' | 'queued' | 'running' | 'needs_you' | 'done' | 'error' | 'cancelled' | 'paused';

export interface Campaign {
  id: string;
  name: string;
  status: CampaignStatus;
  mode: 'guided' | 'autopilot';
  preset: string;
  team_preset: string;
  is_demo: boolean;
  headline: string;
  created: number;
  updated: number;
  product: Product;
  folder: string;
}

export interface Job {
  id: string;
  status: string;
  error: string | null;
  created: number;
  started: number | null;
  finished: number | null;
  usage: Record<string, number>;
}

export interface Decision {
  id: string;
  kind: 'approve_brief' | 'pick_concept' | string;
  payload: Record<string, unknown>;
  status: string;
}

export interface CampaignDetail extends Campaign {
  job: Job | null;
  decision: Decision | null;
  /** Campaigns that will run before this one while it is queued. */
  queue_ahead?: number;
}

export interface ProgressEvent {
  id: number;
  ts: number;
  agent: string;
  role?: string | null;
  status: 'waiting' | 'working' | 'reviewing' | 'done' | 'needs_you' | 'error' | 'skipped';
  message: string;
  partial_text?: string | null;
  progress?: number | null;
}

export interface Preset {
  label: string;
  description: string;
  strategic_model: string;
  worker_model: string;
  copy_platforms: number;
  copy_variants: number;
  n_concepts: number;
}

export interface Settings {
  preset: string;
  campaigns_dir: string;
  max_spend_usd?: number;
  app_data_dir?: string;
}

/** One message from GET /api/ollama/pull (Server-Sent Events, JSON data). */
export interface PullEvent {
  status: string;
  completed?: number;
  total?: number;
  percent?: number;
  done?: boolean;
  message?: string;
  error?: string;
}

export interface SystemInfo {
  hardware: {
    ram_gb: number;
    ram_free_gb: number;
    cores: number;
    threads: number;
    disk_free_gb: number;
    recommended_preset: string;
    reason: string;
  };
  ollama: {
    installed: boolean;
    running: boolean;
    version: string | null;
    models: string[];
    required: string[];
    missing: string[];
    download_page: string;
  };
  settings: Settings;
  presets: Record<string, Preset>;
  first_run_done: boolean;
}

export interface TeamAgent {
  id: string;
  title: string;
  roles: string[];
  tier: string;
  avatar: string;
  /** False when none of the agent's roles are in this version's process yet. */
  active?: boolean;
}

export interface TeamInfo {
  preset: string;
  description: string;
  agents: TeamAgent[];
  code_roles: string[];
}

export interface Estimate {
  minutes: number;
  low: number;
  high: number;
  calls: number;
  model: string;
  measured: boolean;
}

export interface Concept {
  title: string;
  idea: string;
  key_visual: string;
  sample_headline: string;
  tone: string;
  why_it_works: string;
}

export interface AdVariant {
  hook: string;
  headline: string;
  primary_text: string;
  cta: string;
}

export interface PlatformCopy {
  platform: string;
  format: string;
  variants: AdVariant[];
  video_script: string;
  hashtags: string[];
  rationale: string;
}

export interface Brief {
  objective: string;
  audience_summary: string;
  key_message: string;
  kpis: { name: string; target: string; why: string }[];
  constraints: string[];
  deliverables: string[];
  budget_notes: string;
  timeline: string;
  assumptions: string[];
  open_questions: string[];
  rationale: string;
}

export interface SimSummary {
  total: Record<string, Range>;
  channels: Record<string, Record<string, Range>>;
  daily: {
    day: number[];
    conversions: Record<'p10' | 'p50' | 'p90', number[]>;
    cumulative_conversions: Record<'p10' | 'p50' | 'p90', number[]>;
  };
  top_assumptions: { driver: string; label: string; low: number; high: number }[];
  meta: {
    draws: number;
    days: number;
    currency: string;
    price: number | null;
    assumptions_fixed: string[];
  };
}

export interface Artifacts {
  brief?: Brief;
  research?: {
    market_summary: string;
    segments: { name: string; description: string }[];
    rationale: string;
  };
  messaging?: { positioning: string; value_props: string[]; rationale: string };
  strategy?: {
    insight: string;
    creative_platform: string;
    target_segment: string;
    rationale: string;
  };
  concepts?: {
    concepts: Concept[];
    chosen_index: number;
    choice_reason: string;
    rationale: string;
  };
  copy?: Record<string, PlatformCopy>;
  media_plan?: {
    lines: {
      platform: string;
      placement: string;
      budget_share: number;
      bucket: string;
      reason: string;
    }[];
    flighting: string;
    rationale: string;
  };
  simulation?: SimSummary;
  analysis?: {
    headline: string;
    what_works: string[];
    risks: string[];
    next_steps: string[];
    rationale: string;
  };
}
