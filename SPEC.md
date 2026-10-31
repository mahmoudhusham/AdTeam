# Build AdTeam: a local AI marketing team app for non-engineers

**Claude Code builds this entire application, from start to finish.** That covers environment setup, every line of code (backend, frontend, tests, packaging), running and debugging it, checking the GUI visually, writing the documentation and making the commits. The human directs and reviews but never writes code or edits config files by hand. This is an assignment requirement, so keep a clear record (§15).

**What the app does:** a non-technical user describes a product in a friendly desktop app. A team of AI agents then runs the full process a marketing agency would: brief → research → strategy → creative concepts → production (copy, visuals, video) → media, social, influencer/partnership and PR plans → approvals → a simulated launch with mid-campaign optimization → analysis → learnings. The app gets better with each campaign.

Read this whole spec before writing any code, then follow **§15 How Claude Code works on this**.

---

## 0. Environment (design around this)

- **Dev and target machine:** Windows 10/11 x64, Intel Core i5 10th gen, **CPU only, no GPU**. Check RAM, core count and free disk space before choosing defaults.
- **Windows first.** Write all scripts in Python, or PowerShell where unavoidable, and use `pathlib` for paths. Test on Windows. CI runs on Windows and Ubuntu.
- **Ollama** looks to be already installed (there is a `~/.ollama` folder). Check with `ollama --version` and `http://127.0.0.1:11434`.
- **"Runs locally"** means the app, its data and its default models all run on this machine. Cloud APIs are optional add-ins behind settings and a spending cap, and are never required.
- What follows from that:
  - Default LLMs are small quantized models served by Ollama. Current CPU-friendly candidates are `qwen3.5:4b`, `gemma4:e4b` (good at tool calling and structured output) and `phi-4-mini`. Check the exact tags in the Ollama library before pinning. Expect roughly 5–15 tokens per second.
  - Every fan-out (concepts, copy variants, personas, Monte Carlo draws, revision rounds) is a setting with CPU-friendly defaults, grouped into Speed / Balanced / Quality presets.
  - Performance target: a Phase-1 run takes **30 minutes or less on local models**, and **5 minutes or less on an API model**.
  - **No local diffusion image or video generation.** Local video is built programmatically (§7). Generative image and video is an optional cloud tier with a spending cap.
- Python 3.11+ and Node LTS (frontend build only; end users never need Node). Check each dependency's current version before pinning (`pip index versions <pkg>`, `npm view <pkg> version`, official docs). Don't rely on remembered versions or APIs.

---

## 1. Input

The GUI's New Campaign wizard (§9) collects this. Internally it is stored as `product.yaml`, which the developer CLI also accepts. Put two samples in `examples/`: a DTC consumer product and a B2B SaaS tool.

```yaml
name: ""
one_liner: ""
description: ""
category: ""
price: {amount: 0, currency: USD}        # optional, enables ROAS
target_markets: [{country: "", cities: []}]
languages: [en]
objective: launch            # awareness | consideration | conversion | launch
budget: {amount: 0, currency: USD}
flight: {start: "", end: ""}
brand_voice: ""
must_say: []
must_not_say: []
competitors: []              # optional
landing_url: ""              # optional
assets: {logo: "", product_images: [], product_videos: []}   # optional
constraints: []              # regulatory notes, platforms to avoid, etc.
```

If fields are missing, the Account Director asks follow-up questions in the GUI. On autopilot it fills them with assumptions that are **clearly labeled as assumptions** in the brief.

---

## 2. The team: 17 roles, run by 11 agents (configurable)

### 2.1 Roles
The roles mirror how real marketing organizations work. Agencies split into Accounts, Planning, Creative, Production and Media; in-house teams add product marketing, social, PR/comms, analytics and marketing ops; two reviewers stop work from shipping unchecked. Each role has a **playbook** in `playbooks/<role>.md`: plain markdown, editable, versioned in git. The final report always contains every role's deliverable.

`account_director, researcher, product_marketing, strategist, creative_director, copywriter, art_director, video_producer, media_planner, social_media, partnerships, pr, marketing_ops, compliance, critic, analyst, retrospective`

### 2.2 Agents (default preset `lean11`)
An **agent** is one LangGraph node that makes LLM calls. Its system prompt combines the playbooks of every role it covers. Some roles have no judgment work and run as **plain code**.

| Agent | Roles covered | Main artifacts | Tier |
|---|---|---|---|
| **Account Director** (orchestrator) | account_director | `brief.md` (objective, audience, KPIs, constraints, deliverables, budget, timeline); assembles the final package | strategic |
| **Planner** | researcher + product_marketing | `research.md`, `segments.json`, `messaging.md` (positioning, value props, proof points, objections) | worker |
| **Strategist** | strategist | `strategy.md`: one sharp insight → creative platform, funnel objectives, KPI tree, 70/20/10 budget logic (proven / emerging / experimental) | strategic |
| **Creative Director** | creative_director | `concepts.md` (N territories → one chosen, with reasons); approves every asset | strategic |
| **Copywriter** | copywriter + social_media | `creative/copy/*.json` (hooks, headlines, ad copy per platform, video scripts, CTAs, landing/email copy, test variants), `social_calendar.csv` | worker |
| **Art Director** | art_director | visual system, shot lists, `creative/storyboards/*.json`, image prompts | worker |
| **Media Planner** | media_planner | `media_plan.csv/.md`: platforms and placements with reasons, budget split, flighting, frequency caps, targeting, test matrix | worker |
| **Partnerships & PR** | partnerships + pr | `partners.csv` (creators, celebrities, partner brands, agencies by tier, fit reasons, vetting checklist, fee ranges), `outreach/*.md` drafts that are never sent, `pr_kit.md` | worker |
| **Critic** (red team) | critic | critiques of strategy and concepts: is the insight real, is the idea distinctive, would it stop a scroll? | strategic |
| **Compliance** | compliance | `compliance_report.md`: deterministic rule checks (code) followed by an LLM review, covering everything in §8 | worker |
| **Analyst** | analyst + retrospective | `analysis.md`, mid-flight reallocation decisions, `learnings.jsonl` entries, proposed playbook edits | strategic |

**Code modules (no LLM):** `marketing_ops` (UTM and naming conventions, `tracking_plan.csv`, results-import template), `video_producer` (render pipeline, §7), the simulator (§4) and calibration (§5).

Tiers map to provider + model in settings, so a user can run everything locally, everything on an API, or a mix. `strategic` is for the five decision-making agents, `worker` for the rest plus the persona panel, and `embed` for embeddings.

### 2.3 `team.yaml`: the team layout is configuration
```yaml
preset: lean11          # lean11 | full17 | custom
```
- `full17`: one agent per role. `marketing_ops` becomes an LLM agent that writes the tracking plan, and `video_producer` becomes an LLM agent that writes an edit decision list (pacing, transitions, music cue) for the same renderer to follow.
- `custom`: the user groups roles into agents in Settings → Team.
- The graph is generated from `team.yaml`. No agent wiring is hard-coded.

### 2.4 Team experiment (lean11 vs full17)
`adteam experiment --teams lean11,full17 --products examples/*.yaml --repeats 2`, also available in the GUI (§9). It logs to MLflow and reports, for each team:
- wall-clock time, LLM calls, tokens, schema-validation retries;
- the Critic's rubric score per deliverable;
- **blind human preference**: the GUI shows the two campaigns side by side with team labels hidden, and the user picks one;
- simulator P50 KPIs, labeled as a sanity check rather than a quality measure.

The outcome is written to `reports/team_experiment.md` with a recommendation. The default changes only if the data supports it.

---

## 3. Process (LangGraph graph)

The process follows the eight stages professional teams use: brief, strategy, concept, production, channel/media planning, approvals and trafficking, launch, and in-market optimization. Here, launch and optimization happen inside the simulator.

```mermaid
flowchart LR
  P[GUI wizard / product.yaml] --> AD[Account Director: brief]
  AD -->|you approve| PL[Planner: research + messaging]
  PL --> S[Strategist]
  L[(Learnings)] -.retrieve.-> S
  S --> C1{Critic}
  C1 -->|revise| S
  C1 --> CD[Creative Director: concepts]
  L -.retrieve.-> CD
  CD --> C2{Critic + CD shortlist}
  C2 -->|you pick| FAN((parallel))
  FAN --> CW[Copywriter + social] --> ART[Art Director] --> VID[[Video renderer: code]]
  FAN --> MP[Media Planner]
  FAN --> PPR[Partnerships and PR]
  VID & MP & PPR --> CDR[CD asset review]
  CDR --> OPS[[Tracking plan: code]]
  OPS --> COMP{Compliance: rules + agent}
  COMP -->|fix| CDR
  COMP --> SIM[[Simulator: code]]
  SIM --> AN[Analyst + retrospective]
  AN --> L
  REAL[Real results upload] --> CAL[[Calibration: code]] --> PRI[(Priors)] --> SIM
```

Rules:
- **Review loops** (Critic on strategy; Critic + CD on concepts; CD on all assets; Compliance gate before simulation) have a configurable maximum (default 2 rounds) and must always end.
- **Fan-out** after concept selection runs branches in parallel. Setting `parallel: false` runs them one after another, which is better on CPU and is the default for the Speed preset.
- **Human checkpoints** use LangGraph interrupts and appear in the GUI as "Needs you" decision cards: after the brief, after the concept shortlist, and before any paid API spend. Autopilot skips them, except the spend check, which needs a cap above zero.
- A **SQLite checkpointer** lets a crashed or closed run resume where it stopped.
- Every agent output is validated with Pydantic. On failure, retry with the validation error included in the prompt (up to 2 times), then fail loudly with the raw output saved and a plain-language error in the GUI.
- Every agent writes a one-paragraph rationale that appears in the report.
- Every agent emits **progress events** (`agent`, `status`, `plain_language_message`, `partial_text`) for the GUI's live view.

---

## 4. Simulator: the part that has to be honest

### 4.1 Principle
Simulated numbers are **estimates under stated assumptions, not forecasts**. Every KPI is shown as P10 / P50 / P90, and in the GUI as "likely X (could be Y–Z)". Every screen and export carries a visible **SIMULATED** badge, and every report lists the three assumptions that move the result most.

### 4.2 Layers

**A. Priors (`data/benchmarks.yaml`).** For each platform × objective × (optional) industry × region, store CPM, CTR, CVR, video view rate, engagement rate and fatigue rate as **distributions** (lognormal for costs, Beta for rates), each with `source_url`, `retrieved`, `verified` and `notes`. Add seasonality multipliers (Q4 / Black Friday CPM spikes, Ramadan, etc.).
Public 2026 benchmark sources disagree a lot, so store wide ranges rather than single values. Starting hints to verify and source properly (search for current reports and record URL + date):
- Meta CPM: one H1-2026 dataset reports a median around $13.5, while other reports are much lower (~$5–6). Meta CTR is roughly 0.9%–1.5% depending on objective.
- TikTok CPM roughly $5–6; TikTok CTR roughly 0.6%–1.1%.
- YouTube CPM around $4 in one 2026 report; LinkedIn far higher (~$33–65).
- Influencer engagement rates by tier vary widely between sources (nano ~4–15%, micro ~2–10%, mid ~3–7%).
- Fake or inactive followers: one 2026 study of 100K accounts estimated ~37% on average, higher in the 100K–500K tier.

**B. Delivery model.** Impressions = budget / CPM × 1000, paced daily across the flight. Reach saturates (e.g. `reach = N · (1 − exp(−impressions / N))` over an addressable audience N) and drives frequency. Creative fatigue makes CTR decay as frequency rises.

**C. Creative-quality multiplier.** Rank creative variants by **asking the LLM directly, without persona role-play**: pairwise comparisons ("which gets more clicks from a general audience on <platform>?") → Bradley–Terry scores → a bounded CTR multiplier (default 0.7–1.4, configurable).
Why: a 2026 sim-to-real study on Upworthy headline A/B tests found that a plain LLM ranker predicted the real CTR order clearly better than a persona panel, and that persona conditioning made predictions worse.

**D. Audience panel (purchase intent and qualitative feedback).** N synthetic personas built from `segments.json`. Each writes a **free-text** reaction to the chosen creative. Convert each reaction to a 1–5 intent distribution with **Semantic Similarity Rating (SSR)**: embed the reaction, compare it with embedded anchor statements for each point on the scale, and take a softmax over the similarities. Never ask the model for a number directly, because LLM Likert answers bunch up in the middle. Intent adjusts CVR through a bounded multiplier and surfaces objections and quotes for the Analyst. The panel affects **CVR and qualitative insight only, never CTR**.

**E. Influencer module.** For each shortlisted creator: followers × (1 − fake-follower share) × per-post reach rate × tier engagement rate. Conversions come from a tracked-code rate. The fake-follower share is a wide prior.

**F. Organic / PR / virality.** A heavy-tailed draw (lognormal or Pareto) for earned reach with a small chance of a breakout, weakly linked to creative score and the strength of the PR angle. Never deterministic.

**G. Monte Carlo.** LLM calls happen once. Monte Carlo only resamples numbers, vectorized in numpy (default 2,000 draws), and must be fast enough to recompute in **under 1 second** for the GUI's what-if sliders. Outputs per channel and in total: impressions, reach, frequency, clicks, conversions, CPA, ROAS (if a price is given) and a daily time series. One-at-a-time sensitivity analysis produces a tornado chart.

**H. In-market optimization.** On a configurable mid-flight day, the Analyst sees interim simulated results and reallocates budget and creative rotation; the rest of the flight is then simulated. The report compares results with and without the optimization.

### 4.3 Validation harness (prove what the simulator can and can't do)
- Backtest the creative ranker on the public **Upworthy Research Archive** (real headline A/B tests with measured clicks). Report Kendall τ and top-1 accuracy against a random baseline in `reports/validation.md`, and show the result in plain words in every campaign ("When tested on real headline experiments, our ranking picked the winner X% of the time; random guessing would pick it Y% of the time").
- Property tests: zero budget → zero paid impressions; doubling budget → less than double the reach; higher CPM → fewer impressions; with all multipliers at 1, outputs fall inside the benchmark ranges.
- A calibration report whenever real results are imported (§5).

---

## 5. Learning loop

- **Campaign record:** the brief, the decisions (platform mix, concept territory, hook types, formats, tone, offer, influencer tiers, team preset), the simulated results, and real results if imported.
- **MLflow** (local backend under the app data folder): log every campaign and experiment as a run. Params are the decisions and config; metrics are the P10/P50/P90 KPIs; artifacts are the report and assets. Advanced users open it from Settings → "Open experiment tracker".
- **Learnings ledger** (`learnings.jsonl` + a SQLite table): `{id, statement, scope (category/region/platform/objective), evidence (campaign ids + metrics), source: sim|real, confidence, status: hypothesis|validated|refuted, created}`.
- **Anti-circularity rule (critical):** simulation outputs **never** update the simulator's priors and **never** produce `validated` learnings. If the system learned only from its own simulator, it would just learn to game itself. Lessons drawn from simulations stay as `hypothesis` items that feed the experimental 20/10 slice of future plans. Only imported real results can validate or refute learnings and update priors.
- **Real-results import:** from the GUI (drag and drop) or `adteam import-results`, using the template generated by `marketing_ops`. Its columns match typical ads-manager exports: date, platform, campaign, ad set, ad, spend, impressions, clicks, conversions, revenue. Then compute sim-vs-real error per metric (the calibration report) and update priors with conjugate Bayesian updates (Beta–Binomial for CTR/CVR, lognormal for CPM), weighted by sample size.
- **Retrieval:** at the start of each campaign, retrieve the top-k learnings by embedding similarity on category + audience + objective. The Strategist and Creative Director must say which learnings they applied, which they rejected, and why. This is stored with the run.
- **Playbook evolution:** the Analyst may propose edits to `playbooks/*.md`. The GUI shows them in plain language, applies them only on approval, and commits them to git.
- **Exploration:** keep at least 10% of variants and budget for experiments, so the system doesn't settle on its own early guesses.

---

## 6. Storage and memory

- SQLite through SQLModel for campaigns, runs, jobs, agent outputs, learnings, partners, priors history and experiment ratings.
- Embeddings through Ollama (`nomic-embed-text` or the current equivalent). Start with numpy cosine similarity over vectors stored in SQLite, behind a `VectorStore` interface so it can be swapped for sqlite-vec or Chroma later.
- App data lives in `%LOCALAPPDATA%\AdTeam` (database, MLflow, models config, logs). Campaign folders and exports go to `Documents\AdTeam` so non-engineers can find them. Every path can be changed in Settings.

---

## 7. Video pipeline

**Tier 0: local, CPU, default**
1. Copywriter script → Art Director storyboard JSON: scenes with a voiceover line, on-screen text, visual description, duration and transition.
2. **Voiceover: Kokoro-82M**, which runs well on CPU. Prefer an ONNX build (e.g. `kokoro-onnx`) for easy Windows packaging, and verify that phonemization works on Windows **without a separate system install**. Synthesize each scene separately so timings are exact. Fall back to Piper. If the target language isn't supported by local TTS, render captions only or use the optional cloud TTS adapter.
3. Visuals per scene, in priority order: the user's own product photos and clips → (tier 1) generated stills → locally rendered motion-graphic frames made with Pillow (bold type, brand palette, product cutout, simple shapes).
4. Assembly with MoviePy and the FFmpeg binary bundled by `imageio-ffmpeg`, so **no system FFmpeg install** is needed. Ken Burns pan/zoom, transitions, burned-in captions synced per scene (with correct right-to-left rendering for Arabic), a logo end card with a CTA, and an optional royalty-free music bed from a local folder, ducked under the voiceover.
5. Export 9:16 (1080×1920) for TikTok/Reels/Shorts, plus 1:1 and 16:9. H.264, CRF ~23, `-preset veryfast`. Export a thumbnail for each video.

**Tier 1: cloud, optional, off by default.** A provider adapter, starting with fal.ai (`FAL_KEY`), for generated product-scene stills and image-to-video / text-to-video clips per scene (e.g. Wan 2.x or Kling models). Before any call, estimate the cost from per-second prices stored in config (Kling v3 pro image-to-video was listed at about $0.11/s on fal in Sept 2026; keep prices in config, not in code), show the cost in money on a confirmation card, and refuse if it would exceed `max_spend_usd` (default 0).

**Tier 2: future.** Leave a `ComfyUIAdapter` interface stub for when a local GPU is available.

---

## 8. Guardrails (non-negotiable; enforced by Compliance and by tests)

- **Never generate images, video or voice that depict or imitate a real, identifiable person**, celebrities and influencers included. They are outreach targets only. The GUI uses generic illustrated avatars for agents, never real people.
- **Never send anything.** Outreach emails and DMs are drafts with a Copy button.
- **Never fabricate** testimonials, reviews, quotes, endorsements, statistics or awards. Proof points come from the product input or are marked `[NEEDS SOURCE]`.
- **Ad previews use generic phone frames** labeled with the platform's name. Don't recreate platforms' real interfaces or logos.
- Facts about influencers, celebrities and agencies (follower counts, fees, management contacts): if web search is configured, store the source URL and date and mark them `verified`. Otherwise present **archetypes** ("mid-tier Arabic-language fitness creator, 100K–500K, Riyadh") or names marked `UNVERIFIED: check before outreach`. Use only official business or management channels, and never scrape personal contact details.
- Influencer briefs include the required paid-partnership disclosure.
- Regulated categories (health, supplements, finance, alcohol, kids, gambling) → claims are flagged for a human to tick off in the GUI.
- `must_not_say` is enforced and brand voice is checked.
- Every simulated number is labeled as simulated.

---

## 9. GUI: built for non-engineers

### 9.1 Who it's for and non-negotiables
The users are marketers, founders and students who have **never opened a terminal**. Test every screen against that person.
- **No terminal, Python, YAML, Docker or config files** to install or use it. Double-clicking `AdTeam-Setup.exe` → Start-menu and desktop shortcuts → the app opens in its own window.
- **Everything is doable in the GUI.** The CLI exists only for developers and CI.
- **Plain language everywhere.** Each marketing term (CPM, CTR, CPA, ROAS, frequency, reach, flight) gets a hover explanation and an entry in a Glossary page. No stack traces in the UI.
- **Honest numbers:** "Likely 1,200 sales (could be 700–1,900)" with the SIMULATED badge and a "How sure is this?" link.
- **Long jobs are normal.** Runs continue in the background, the user can close the window, and a Windows notification fires when a run finishes or needs a decision. Runs resume after a crash or restart. Only one campaign runs at a time on CPU; others queue with an estimated start time.
- **No surprises:** anything that costs money or can't be undone opens a confirmation showing the cost in money.
- **Autosave** all inputs and edits, with undo for edits.
- **Every error says what to do** and has a fix button ("The AI engine isn't running → Start it").
- **Accessibility:** full keyboard navigation, WCAG AA contrast, visible focus states, usable at 100–200% zoom, and light/dark themes that follow Windows.
- **Language:** the UI is in English with all strings in i18n files, ready for Arabic later. Arabic and other RTL content must display right-to-left correctly in previews, editors and video captions.

### 9.2 Screens
1. **First-run setup wizard**
   - Welcome screen, then a hardware check that recommends the Speed / Balanced / Quality preset.
   - AI engine: detect Ollama. If it's missing, offer "Install the free AI engine", which downloads the official installer after the user agrees and launches it. If it's installed but stopped, start it.
   - Model download with a progress bar, size and time estimate (stream progress from Ollama's pull API). Voice check that plays a sample voiceover.
   - Optional cloud keys. Each field explains what it unlocks and what it costs, and says "Leave blank to stay free and offline."
   - **Demo campaign:** a pre-generated sample campaign that opens instantly, so users can explore without waiting for a full run.
2. **Home:** a large "New campaign" button; campaign cards (product image, status, date, headline result); "Continue where you left off"; an AI engine status light; the number of learnings so far.
3. **New campaign wizard** (5 steps with a progress indicator; drafts autosave)
   1. *Product:* name, one-liner, description (with a "Help me write this" button that drafts it from rough notes), category, price, drag-and-drop photos/logo/video, website link.
   2. *Audience and market:* country and city picker, languages, an optional free-text answer to "Who buys this?".
   3. *Goal and budget:* goal cards with icons and plain explanations (Get known / Get considered / Get sales / Launch), budget box plus slider and currency, date-range picker. "I'm not sure" picks sensible defaults and says so.
   4. *Brand and rules:* brand voice (pick adjectives or paste examples), must-say / must-avoid chips, competitors, constraints, and a regulated-category checkbox.
   5. *Review and start:* summary card; mode ("Check with me at key moments", the default, or "Run on autopilot"); speed preset; **estimated run time on this computer**; Start.
   - If information is missing, the Account Director asks follow-up questions in a side chat panel.
4. **Team at work (live run view):** the 11 agents as an org chart with generic avatars and states (waiting / working / reviewing / done / needs you); an activity feed in plain language ("The Copywriter is writing 6 TikTok hooks"); an expandable live text stream for each agent; an overall progress bar with time remaining; Pause / Cancel; and the note "You can close this window. We'll notify you."
5. **"Needs you" decision cards:**
   - Brief approval with inline editing.
   - Concept picker: 2–3 concept cards, each with the idea, a description of the key visual, a sample headline, the Critic's notes and the CD's recommendation. Pick one or ask for another round.
   - Spend approval, showing the cost in money.
6. **Campaign workspace (tabs)**
   - *Overview:* a one-page summary covering the idea, where it runs, the budget, the likely results range, the top 3 assumptions and risks, and next steps.
   - *Ads and content:* a gallery grouped by platform, each ad in a generic phone-frame preview; inline copy editing; "Make another version"; approve/reject per asset; a video player with captions; per-asset download.
   - *Plan:* the media plan as a timeline, a budget split chart and the social calendar. Dragging budget shares between channels re-simulates **instantly** (Monte Carlo only, no LLM).
   - *Partners:* creator/partner cards showing archetype or name, tier, audience, fit reason, estimated fee range, a verified / UNVERIFIED badge with the source link, the vetting checklist, and the outreach draft with a Copy button.
   - *PR:* the story angle and press release, with Copy and Export.
   - *Results (simulated):* KPI tiles showing ranges; a fan chart of daily results; a channel comparison; "What moves the result most" (sensitivity, explained in words); with vs. without mid-campaign optimization; what-if sliders for budget, flight length and channel mix; and the ranker's validation score in plain words.
   - *Compliance:* a checklist of passes and flags; flagged items need a human tick before export.
   - *Learnings:* what the team applied or rejected and why, plus new hypotheses.
   - *Export:* "Download campaign pack" (ZIP: PDF report, assets, CSVs), "Export report as PDF", "Copy all ad copy". PDF export must work offline on a clean Windows install with **no extra system dependencies**. Pick an approach and justify it (e.g. headless Microsoft Edge print-to-PDF, which ships with Windows 10/11, or a pure-Python renderer). Avoid WeasyPrint on Windows.
7. **Add real results:** drag and drop a CSV or Excel file; a downloadable template; a column-mapping screen with auto-detection; a preview. Then a "How close was the simulation?" side-by-side chart with a plain summary, and the learnings that were validated or refuted.
8. **Compare campaigns:** two or more campaigns side by side, plus **blind A/B mode** ("Which campaign would you run?" with labels hidden) that stores ratings for the team experiment.
9. **Learnings library:** a filterable list with status badges (hypothesis / validated / refuted); edit or retire entries; proposed playbook changes shown in plain language ("The Copywriter will open fitness ads with a question") with approve/reject, and the technical diff behind "Details".
10. **Settings:** AI engine per tier (local / cloud), Speed / Balanced / Quality presets, spending cap, video quality and formats, data folders, backup and restore, model updates, **Team** (preset lean11 / full17 / custom, showing which roles each agent covers, plus a wizard to run the team experiment and view its results), "Open experiment tracker" (MLflow), and "Copy diagnostic info" for support.
11. **Help:** a guided tour of the first campaign, the Glossary, an FAQ, and a page titled "What is a simulation and how much should I trust it?".

### 9.3 Architecture
- **Backend:** FastAPI on `127.0.0.1` only, on a random free port, protected by a **per-launch auth token** injected into the app window and checked together with the Origin/Host headers, so other websites on the machine can't call it.
- **Job runner:** a background worker process runs the LangGraph pipeline, with a job queue in SQLite. Progress events reach the UI over **Server-Sent Events**. LangGraph interrupts become "Needs you" cards; answering one POSTs a resume.
- **Frontend:** React + TypeScript + Vite, Tailwind CSS, shadcn/ui (accessible Radix-based components), TanStack Query, React Router, Recharts, i18next. It is built to static files that FastAPI serves.
- **Desktop shell:** pywebview (6.x; check the latest) opens a native window using Windows' built-in WebView2. If WebView2 is missing, fall back to the default browser. Native Windows notifications come from a maintained library (check which one).
- **Packaging:** PyInstaller (onedir) plus an Inno Setup script → `AdTeam-Setup.exe` with Start-menu/desktop shortcuts and an uninstaller. Ollama is **not** bundled; the first-run wizard handles it. The installer will be unsigned for now, so the user guide explains the Windows SmartScreen prompt with a screenshot.

### 9.4 Look and feel
Calm and professional, like an agency's campaign deck: one accent color, consistent spacing, real sample content (never lorem ipsum), useful empty states, skeleton loaders while waiting, and friendly microcopy. It should feel like a product, not an admin panel.

---

## 10. Stack

- **Orchestration:** LangGraph (the 1.2.x line as of Oct 2026; confirm the latest) and LangChain chat-model integrations (`init_chat_model`) for Ollama, Anthropic and OpenAI-compatible providers. Structured output through Pydantic v2.
- **LLM provider abstraction** with four backends: `ollama`, `anthropic`, `openai_compatible`, and `fake` (deterministic, schema-valid canned outputs for tests and CI).
- **Optional web-search tool** (pluggable, off by default) for the Planner and Partnerships & PR.
- **Simulation:** numpy and scipy. **Report charts:** matplotlib for PDF/PNG; Recharts in the GUI.
- **Tracking:** MLflow (local backend).
- **Video:** moviepy, imageio-ffmpeg, Pillow, Kokoro (ONNX).
- **App:** FastAPI, SSE, React/Vite/TypeScript, Tailwind, shadcn/ui, pywebview, PyInstaller, Inno Setup.
- **Tooling:** uv, ruff, pytest, Playwright (Python) for GUI end-to-end tests, ESLint + Prettier + Vitest for the frontend, pre-commit, pydantic-settings, GitHub Actions (Windows + Ubuntu, with the fake LLM), and an optional Docker Compose setup for developers (backend, Ollama, MLflow).

---

## 11. Outputs: `Documents\AdTeam\<campaign>\`

```
brief.md  research.md  segments.json  messaging.md  strategy.md  concepts.md
creative/copy/*.json   creative/storyboards/*.json   creative/video/*.mp4   creative/images/*
media_plan.csv  media_plan.md  social_calendar.csv
partners.csv  outreach/*.md  pr_kit.md  tracking_plan.csv  compliance_report.md
simulation/results.json  simulation/*.png
analysis.md  learnings_applied.md  report.html  report.pdf
```

---

## 12. Repo layout (suggested)

```
adteam/
  agents/        # agent node factory: builds agents from team.yaml + playbooks; schemas
  graph.py       # LangGraph assembly from team.yaml, checkpoints, interrupts, progress events
  llm/           # provider abstraction incl. fake
  sim/           # priors, delivery, ranker, ssr_panel, influencer, organic, montecarlo, validation
  learning/      # ledger, retrieval, calibration, bayes, playbook_proposals
  ops/           # tracking plan, UTMs, import templates (code module)
  video/         # storyboard, tts, frames, assemble, adapters/{fal,comfyui}
  experiment/    # team experiment runner + report
  storage/       # sqlmodel models, vector store
  report/        # html + pdf report builder
  api/           # FastAPI app, auth token, SSE, job runner
  cli.py
frontend/        # React app
desktop/         # pywebview launcher, PyInstaller spec, Inno Setup script, icons
playbooks/       # one markdown file per role (17)
team.yaml
data/benchmarks.yaml
examples/
tests/           # unit, integration, e2e (Playwright)
docs/            # USER_GUIDE.md, screenshots/
.claude/agents/  # Claude Code subagents used to build this (§15)
CLAUDE.md  BUILD_LOG.md
```

---

## 13. Testing and quality

- The **fake LLM** lets the whole pipeline, and the whole GUI, run end-to-end in CI in seconds with no models.
- **Unit tests:** simulator properties (§4.3), SSR mapping, Bradley–Terry ranking, Monte Carlo speed (<1 s), UTM generation, results import, Bayesian updates, the anti-circularity rule, building a graph from `team.yaml` for both presets, and guardrail checks (e.g. a request to put a named celebrity in a video must be blocked).
- **Golden-run snapshot test** on an example product with the fake LLM.
- **GUI end-to-end (Playwright):** the first-run wizard (with Ollama mocked), creating a campaign, answering each decision card, opening every workspace tab, editing copy, exporting the ZIP and PDF, importing results, comparing campaigns with blind A/B, and switching the team preset.
- **Visual QA:** screenshot every screen at 1366×768 and 1920×1080, in light and dark mode, into `docs/screenshots/`. Claude Code **looks at every screenshot** and fixes layout, overflow, contrast and RTL problems.
- **No-terminal checklist:** `docs/no_terminal_checklist.md` lists every user task and the GUI path that does it. Each one must pass.
- **Installed-app smoke test:** silently install `AdTeam-Setup.exe` on the dev machine, launch the installed app, and run the Playwright smoke suite against it.
- One real-model smoke test against local Ollama, marked `@pytest.mark.local`.

---

## 14. Build phases: start ugly, then improve

| Phase | Scope | Acceptance |
|---|---|---|
| **P0 Foundations** | git repo, uv, Node, config, LLM abstraction (incl. fake), schemas, 17 playbooks, `team.yaml` with both presets and an agent factory, CLI `adteam run`, `CLAUDE.md`, `BUILD_LOG.md`, CI skeleton, `.claude/agents/` subagents (§15). | `adteam run examples/<x>.yaml --llm fake` creates a campaign folder; tests pass on Windows. |
| **P1 Ugly end-to-end (text, CLI)** | Account Director → Planner → Strategist → CD (1 concept) → Copywriter (2 platforms) → Media Planner → Simulator v1 (priors + delivery + Monte Carlo, no LLM multipliers) → Analyst → `report.md`. | Runs on local Ollama within the CPU target; the report shows P10/P50/P90 and the SIMULATED badge. |
| **P2 App shell + GUI v1** | FastAPI with auth token, job runner, SSE; React app with Home, the New Campaign wizard, the live Team at work view, decision cards, and the Overview + Ads tabs; first-run check (detect Ollama, pull the model with progress); a dev launcher that opens the app window. | A campaign can be started, followed and reviewed **entirely from the GUI**; Playwright E2E passes with the fake LLM. **→ Stop for a hands-on demo with the human.** |
| **P3 Full team** | All 11 agents, review loops, Compliance (rules + agent), fan-out, checkpointer and resume, every artifact in §11; all workspace tabs with editing and "Make another version"; ZIP and PDF export. | Every §11 artifact is produced and visible in the GUI except video; guardrail tests pass. |
| **P4 Simulator v2** | Creative ranker, SSR panel, influencer module, organic/PR tail, seasonality, mid-flight optimization, sensitivity, Upworthy validation harness, MLflow logging; the Results tab with ranges, fan chart and instant what-if sliders. | `reports/validation.md` exists with τ and top-1; sliders update in <1 s; campaigns appear in MLflow. |
| **P5 Learning loop + team experiment** | Ledger, retrieval into Strategist/CD, the Add Real Results screen, calibration view, Bayesian prior updates, Learnings library with playbook proposals, the Compare screen with blind A/B; run the lean11 vs full17 experiment on both examples. | A second campaign in the same category cites applied and rejected learnings; importing a CSV updates priors and shows calibration; `reports/team_experiment.md` exists with a recommendation. |
| **P6 Video** | Tier 0 local pipeline for the chosen concept; tier 1 fal adapter behind the spending cap; video in the Ads tab. | At least one 15–30 s vertical video with voiceover and synced captions is rendered on CPU and plays in the GUI. |
| **P7 Ship it for non-engineers** | pywebview window, notifications, the complete first-run wizard (install/start Ollama, model download, demo campaign), Help/Glossary/tour, a design and accessibility pass, PyInstaller + Inno Setup installer, installed-app smoke test, `docs/USER_GUIDE.md` with screenshots (also shown in-app), optional Docker Compose for developers, final GitHub Actions. | `AdTeam-Setup.exe` installs silently on this machine; the installed app completes the first-run wizard and the demo campaign; the full Playwright suite passes against the installed app; the no-terminal checklist is 100% green. **→ Stop for the final demo.** |

---

## 15. How Claude Code works on this

1. **Claude Code does 100% of the engineering:** installing project dependencies, writing all code, tests and docs, running and debugging, packaging, and committing. The human never writes code or edits files by hand. When something truly needs a human (an admin-rights installer prompt, an API key, a judgment call), give a one-sentence instruction that says exactly what to click.
2. **Start in plan mode.** Read this spec. Check the machine (OS, RAM, cores, disk, Python, Node, git, Ollama). List **only** the questions that block P0–P2, and propose the plan for P0–P2. Wait for approval this one time.
3. **Then build phase by phase on your own.** At the end of each phase:
   - run that phase's acceptance check and the full test suite;
   - review the GUI screenshots;
   - commit;
   - append a phase report to `BUILD_LOG.md` (what was built, test results, screenshots, known issues, time taken, deviations from the spec and why);
   - continue to the next phase.

   **Stop and ask only for:**
   - installing system-level software or anything that needs admin rights;
   - anything that spends money or needs credentials;
   - a contradiction in this spec, or a decision that's hard to reverse;
   - the two demo checkpoints, after P2 and after P7.
4. **Use Claude Code subagents** (defined in `.claude/agents/`) where work is independent or needs a fresh pair of eyes:
   - `spec-reviewer`: read-only. At the end of each phase it checks the diff and screenshots against this spec and the phase's acceptance criteria, and reports gaps. It must not be the same context that wrote the code.
   - `ui-tester`: runs the Playwright suite, captures and reviews screenshots, and checks the no-terminal checklist.
   - Use parallel subagents for independent frontend and backend work inside a phase when it clearly splits.
5. **Work must survive across sessions.** Keep `CLAUDE.md` (how to set up and run, conventions, architecture decisions) and `BUILD_LOG.md` (a phase checklist plus reports) current, so a fresh session can pick up from the files alone.
6. **Provenance for the assignment:** every commit is made by Claude Code with its co-author trailer; `BUILD_LOG.md` records the decisions made during the build; nothing is pasted in by the human.
7. **Something ugly that works beats something perfect that doesn't.** Stub out-of-phase features with `NotImplementedError` + TODO rather than half-building them.
8. Don't add agents, frameworks or cloud dependencies beyond this spec without asking. When unsure about a current library API, model tag or version, check the docs or package index instead of guessing.
