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
  experiment_id?: string;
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

export interface TierSetting {
  provider: 'ollama' | 'anthropic' | 'openai_compatible' | 'fake';
  model: string;
  base_url: string | null;
}

export interface CloudKey {
  set: boolean;
  saved: boolean;
  what: string;
}

export interface CustomAgent {
  title: string;
  roles: string[];
  tier: 'strategic' | 'worker';
  avatar?: string;
}

export interface Settings {
  preset: string;
  campaigns_dir: string;
  max_spend_usd?: number;
  app_data_dir?: string;
  team_preset?: 'lean11' | 'full17' | 'custom';
  custom_team?: Record<string, CustomAgent> | null;
  spent_usd?: number;
  strategic?: TierSetting;
  worker?: TierSetting;
  strategic_override?: boolean;
  worker_override?: boolean;
  notifications?: boolean;
  video?: {
    quality: 'standard' | 'draft' | 'preview';
    formats: string[];
    voice: boolean;
    sketches: boolean;
    cloud_voice: boolean;
  };
  cloud_voice_usd_per_ad?: number;
  prices?: Record<string, string | number>;
  keys?: Record<string, CloudKey>;
}

export interface TrackerRun {
  run_id: string;
  name: string;
  start: number;
  status: string;
  params: Record<string, string>;
  tags: Record<string, string>;
  metrics: Record<string, number>;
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
  sensitivity?: SensitivityRow[];
  optimization?: Optimization;
  earned?: {
    creators: { count: number; fees: number; reach: Range; conversions: Range } | null;
    organic: {
      reach: Range;
      conversions: Range;
      breakout_chance: number;
      strength: number;
      p99_reach: number;
    };
  };
  all_in?: Record<string, Range>;
  creative?: {
    ranking: Record<
      string,
      { order: number[]; multipliers: number[]; texts: string[]; ctr_mult: number }
    >;
    panel: {
      mean_intent: number;
      cvr_mult: number;
      intent_distribution: number[];
      objections: { segment: string; reaction: string }[];
      likes: { segment: string; reaction: string }[];
      note: string;
    } | null;
    validation: { plain: string };
  };
  meta: {
    draws: number;
    days: number;
    currency: string;
    price: number | null;
    assumptions_fixed: string[];
    budget?: number;
    shares?: Record<string, number>;
    season_peak?: number;
    what_if?: boolean;
    notes?: string[];
  };
}

export type Optimization =
  | { applied: false; reason: string }
  | {
      applied: true;
      day: number;
      decision: {
        day: number;
        move: { from: string; to: string; amount: number } | null;
        rotate: string[];
      };
      without: { conversions: Range; cpa: Range | null };
      with: { conversions: Range; cpa: Range | null };
      uplift_pct: Range;
      better_in: number;
    };

export interface Segment {
  name: string;
  description: string;
  size_hint?: string;
  motivations?: string[];
  barriers?: string[];
  best_channels?: string[];
}

export interface Research {
  market_summary: string;
  audience_insights?: string[];
  competitor_notes?: string[];
  trends?: string[];
  segments: Segment[];
  sources_note?: string;
  rationale?: string;
}

export interface Messaging {
  positioning: string;
  value_props: string[];
  proof_points?: { claim: string; source: string }[];
  objections?: { objection: string; response: string }[];
  tagline_options?: string[];
  rationale?: string;
}

export interface Strategy {
  insight: string;
  creative_platform: string;
  target_segment: string;
  funnel?: { stage: string; objective: string; kpi: string }[];
  kpi_tree?: string[];
  budget_logic?: { bucket: string; share: number; what: string }[];
  learnings_applied?: string[];
  learnings_rejected?: string[];
  rationale?: string;
}

export interface Artifacts {
  brief?: Brief;
  research?: Research;
  messaging?: Messaging;
  strategy?: Strategy;
  concepts?: {
    concepts: Concept[];
    chosen_index: number;
    choice_reason: string;
    rationale: string;
    critic_notes?: CriticNote[];
  };
  reviews?: { strategy?: StrategyReview[] };
  copy?: Record<string, PlatformCopy>;
  landing_email?: LandingEmail;
  social_calendar?: { posts: SocialPost[]; rationale: string };
  storyboard?: Storyboard;
  storyboard_scrubbed?: string[];
  video_plan?: {
    status: string;
    platform: string;
    duration_s: number;
    formats: string[];
  };
  video?: VideoArtifact;
  partners?: { partners: Partner[]; rationale: string };
  pr_kit?: PrKit;
  asset_review?: {
    notes: { asset: string; approved: boolean; note: string }[];
    revise_platforms: string[];
    rationale: string;
  };
  tracking?: { rows: number; campaign_name: string };
  compliance?: Compliance;
  learnings?: Learnings;
  report?: { md: string; html: string; pdf: string | null; charts: string[] };
  media_plan?: {
    lines: MediaLine[];
    flighting: string;
    rationale: string;
  };
  simulation?: SimSummary & { sensitivity?: SensitivityRow[] };
  analysis?: {
    headline: string;
    what_works: string[];
    risks: string[];
    next_steps: string[];
    rationale: string;
  };
  compliance_ticks?: ComplianceTicks;
  asset_status?: AssetStatus;
  /** Text keys (see PUT /text) that have edit history, so Undo works after a reload. */
  text_can_undo?: string[];
}

export interface MediaLine {
  platform: string;
  placement: string;
  budget_share: number;
  bucket: string;
  reason: string;
  targeting?: string;
  frequency_cap_per_week?: number;
  objective?: string;
}

export interface CriticNote {
  concept_index: number;
  strengths: string[] | string;
  concerns: string[] | string;
  score: number;
}

export interface StrategyReview {
  scores: { criterion: string; score: number; fix: string }[];
  verdict: 'pass' | 'revise';
  summary: string;
  rationale: string;
}

export interface LandingEmail {
  landing_headline: string;
  landing_subhead: string;
  landing_bullets: string[];
  landing_cta: string;
  email_subject: string;
  email_preview: string;
  email_body: string;
  rationale: string;
}

export interface SocialPost {
  day: number;
  platform: string;
  format: string;
  idea: string;
  caption: string;
}

export interface StoryboardScene {
  voiceover: string;
  on_screen_text: string;
  visual: string;
  duration_s: number;
  transition: string;
}

export interface Storyboard {
  platform: string;
  title: string;
  visual_system: string;
  scenes: StoryboardScene[];
  end_card: string;
  image_prompts: string[];
  rationale: string;
}

export interface Partner {
  name: string;
  kind: string;
  tier: string;
  audience: string;
  fit_reason: string;
  fee_range: string;
  vetting: string[];
  outreach_draft: string;
  verified: boolean;
  source_url: string;
  draft_only: boolean;
}

export interface PrKit {
  story_angle: string;
  headline: string;
  press_release: string;
  media_targets: string[];
  talking_points: string[];
  rationale: string;
}

export type CheckStatus = 'pass' | 'warn' | 'block';

export interface ComplianceCheck {
  id: string;
  check: string;
  status: CheckStatus;
  detail: string;
  fix: string;
  where: string;
  platform: string | null;
  needs_human: boolean;
}

export interface ReviewFlag {
  where: string;
  issue: string;
  severity: 'block' | 'warn';
  fix: string;
}

export interface Compliance {
  checks: ComplianceCheck[];
  review?: { flags: ReviewFlag[]; brand_voice_ok: boolean; summary: string; rationale: string };
}

export type ComplianceTicks = Record<string, { ticked: boolean; at?: number; note?: string }>;
export type AssetStatus = Record<string, 'approved' | 'rejected'>;

export type LearningStatus = 'hypothesis' | 'validated' | 'refuted' | 'retired';

/** One applied/rejected learning, as the Retrospective now records it. */
export interface LearningRef {
  ref?: string;
  id?: string;
  statement: string;
  why: string;
  status?: LearningStatus;
}

export interface Learnings {
  applied: unknown[];
  rejected: unknown[];
  hypotheses: { statement: string; source: string; status: string; id?: string | null }[];
  retrieved?: number;
}

export interface LedgerEvidence {
  campaign_id?: string;
  kind: 'sim' | 'real';
  note?: string;
  auto?: boolean;
  metrics?: Record<string, unknown>;
}

export interface LedgerItem {
  id: string;
  statement: string;
  scope: Record<string, string>;
  evidence: LedgerEvidence[];
  source: 'sim' | 'real';
  confidence: number;
  status: LearningStatus;
  created: number;
  updated: number;
}

export interface PlaybookProposal {
  id: string;
  campaign_id: string;
  role: string;
  plain: string;
  rule: string;
  reason: string;
  status: 'pending' | 'approved' | 'rejected';
  diff: string;
  commit: string;
  created: number;
  decided: number | null;
}

export interface LearnedPrior {
  platform: string;
  metric: string;
  campaigns: number;
  benchmark: { p10: number; p90: number };
  learned: { p10: number; p90: number };
}

export interface RealPreview {
  filename: string;
  headers: string[];
  mapping: Record<string, string | null>;
  rows: number;
  preview: string[][];
  missing: string[];
}

export interface CalCheck {
  platform: string;
  metric: string;
  label: string;
  real: number;
  sim: { p10: number; p50: number; p90: number };
  error_pct: number | null;
  in_range: boolean;
  verdict: 'inside' | 'above' | 'below';
}

export interface RealState {
  imported: boolean;
  rows?: number;
  warnings?: string[];
  comparison?: { checks: CalCheck[]; inside: number; total: number; plain: string };
  ranker?: { platform: string; hit: boolean; ads: number }[];
  prior_changes?: {
    platform: string;
    metric: string;
    n: number;
    before: { p10: number; p90: number };
    after: { p10: number; p90: number };
  }[];
  learnings?: LedgerItem[];
  demo_note?: string;
  hypotheses: LedgerItem[];
  is_demo?: boolean;
}

export interface CompareCampaign {
  id: string;
  name: string;
  headline: string;
  budget: { amount: number; currency: string };
  platforms: { platform: string; share: number }[];
  concept: { title: string; idea: string; headline: string };
  insight: string;
  lead_ad: { platform: string; hook: string; headline: string; text: string };
  ads: number;
  kpis: Record<string, Range>;
  critic: number | null;
  team_preset?: string;
  preset?: string;
}

export interface ExperimentStatus {
  id: string;
  total: number;
  done: number;
  finished: boolean;
  by_status: Record<string, number>;
  created: number;
}

export interface TeamStats {
  runs: number;
  minutes: number | null;
  calls: number | null;
  retries: number | null;
  critic: number | null;
  sim_p50: number | null;
  wins: number;
  compared: number;
}

export interface ExperimentReport {
  markdown: string;
  teams: Record<string, TeamStats>;
  recommendation: { verdict: 'keep' | 'switch'; text: string; decisive: number; needed: number };
  runs: number;
  ratings: number;
  pipeline_check_only: boolean;
}

export interface SensitivityRow {
  driver: string;
  label: string;
  low: number;
  high: number;
  base: number;
  swing: number;
}

export type JobStatus = { status: 'queued' | 'running' | 'done' | 'error'; error: string | null };

export type VideoFormat = '9:16' | '1:1' | '16:9';

export interface VideoArtifact {
  status: 'rendered' | 'skipped' | 'blocked' | 'failed';
  platform?: string;
  duration_s?: number;
  videos?: { format: VideoFormat; path: string; thumb: string; width: number; height: number }[];
  captions?: string;
  voiceover?: string | null;
  voice_mode?: 'kokoro' | 'piper' | 'cloud' | 'captions_only_language' | 'captions_only_no_voice';
  language?: string;
  visuals?: string[];
  sketch?: boolean;
  final?: boolean;
  music?: boolean;
  render_seconds?: number;
  error?: string;
}

export interface VideoAddOn {
  installed: boolean;
  size_mb: number;
  licence: string;
  what: string;
  runtime?: boolean;
}

export interface VideoModels {
  voice: VideoAddOn;
  sketch: VideoAddOn;
  piper?: Record<string, VideoAddOn & { key: string }>;
  spent_usd: number;
  spend_limit_usd: number;
}

export interface FinalPlan {
  provider: string;
  prompts: string[];
  scenes: number;
  clips: boolean;
  clip_seconds: number;
  cost_usd: number;
  prices_checked: string;
  spend_limit_usd: number;
  spend_left_usd: number;
  sends: string;
  blocked: string | null;
}
