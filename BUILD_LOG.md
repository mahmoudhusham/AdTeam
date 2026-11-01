# AdTeam build log

Built entirely by Claude Code (Opus 5.5) following SPEC.md §15. The human approved the P0–P2
plan once (2026-10-31) and answered three setup questions; everything else is recorded here.

## Phase checklist
- [x] P0 Foundations (2026-10-31)
- [x] P1 Ugly end-to-end (text, CLI) (2026-10-31)
- [x] P2 App shell + GUI v1 (2026-10-31) → **demo stop: waiting for the human**
- [x] P3 Full team (2026-10-31)
- [~] P4 Simulator v2 (2026-11-01): built and tested; **open: `reports/validation.md` needs the Upworthy dataset (download not yet approved)**
- [~] P5 Learning loop + team experiment (2026-11-01): built and tested; **open: the real-model lean11 vs full17 run (hours of CPU) and human blind ratings** (see "How to change the default team" in the P5 report)
- [x] P6 Video (2026-11-01): local pipeline, voice, sketch tier, fal adapter; **open: fal not tried against the real service (no key)**
- [x] P7 Ship it (2026-11-01): installer, Settings, Help, notifications, first-run wizard; installed-app suite green → **final demo stop: waiting for the human**

## Decisions
| Date | Decision | Why |
|---|---|---|
| 2026-10-31 | Node v24.22.0 LTS, portable zip in `%LOCALAPPDATA%\AdTeam-dev\node`, SHA256 checked against nodejs.org SHASUMS256 | Human chose "no admin". Picked the newest LTS release at least two weeks old. |
| 2026-10-31 | Default models `qwen3.5:4b` (Balanced/Quality) and `qwen3.5:2b` (Speed); embeddings `nomic-embed-text` | Human's choice. The machine has 7.7 GB RAM, so `gemma4:e4b` (~9.5 GB) is too big. |
| 2026-10-31 | Local git only, no remote; CI workflow written but not yet run | Human's choice. `gh` is not installed and no credentials were given. |
| 2026-10-31 | `requires-python >=3.12` (spec says 3.11+) | numpy 2.5 needs Python 3.12 or newer. 3.12 is installed. |
| 2026-10-31 | Structured output: Ollama `format=<JSON schema>` plus a compact schema outline in the prompt, validated by Pydantic with 2 retries | The same retry and validation path works for every provider. The outline is cheaper for small models than the full JSON schema. |
| 2026-10-31 | `reasoning=False` for Ollama | Thinking mode multiplies output tokens, and the CPU target can't absorb that. |
| 2026-10-31 | Priors stored as P10/P90 and fitted to lognormal (CPM) or Beta (rates) | Easy to source and audit. Every prior has `verified: false` until it has been checked against the primary source. |

| 2026-10-31 | P3: `max_review_rounds` is 1 on Speed and Balanced, 2 on Quality (spec default is 2) | Every extra round costs 1–3 calls of 70–160 s on this CPU. With 2 rounds, the Speed run can't stay under 30 min. Quality keeps the spec default. |
| 2026-10-31 | P3: Balanced = qwen3.5:4b for the strategic tier (Account Director, Strategist, Creative Director, Critic, Analyst) + qwen3.5:2b for workers | The tiers already existed (§2.2). An all-4B team needs about 65 min per full P3 run here; mixed is about 43 min. Speed (all 2B) measured 29.6 min. |
| 2026-10-31 | P3: machines under 12 GB RAM get Speed as the recommended preset | It's the only preset that meets the 30-min target on an 8 GB / 4-core laptop with the full team. |
| 2026-10-31 | P3: Compliance "fix" loops Compliance → Copywriter revise → Compliance (the spec draws COMP→CDR) | That saves one CD review call per loop. The CD's own review loop still runs before Compliance. |
| 2026-10-31 | P3: PDF via headless Microsoft Edge `--print-to-pdf` (Chrome/Chromium fallback) | It ships with Windows 10/11, works offline and needs no extra install. WeasyPrint was avoided as §9.2.6 asks. |
| 2026-10-31 | P3: compliance finding ids are content hashes; checks re-run after every edit, new version and export | A human tick covers exactly what was reviewed, and a banned word typed in later can't reach an export. |
| 2026-10-31 | P3: the Retrospective role makes no LLM call yet (it writes `learnings_applied.md` and hypotheses from the Analyst's output) | The learnings ledger and retrieval are P5. Until then, in full17 the "Retrospective Lead" acts like a code step. |
| 2026-10-31 | From P4: lean mode. Spec/UI review subagents run only at the P7 demo stop; few subagents; sampled screenshots; one session per phase | The user asked to cut credit use (approved after P3). Automated tests (pytest, E2E with the no-horizontal-scroll check) still run every phase. This deviates from §15.3's per-phase review. |
| 2026-11-01 | P4: MLflow via `mlflow-skinny` + `alembic` with a SQLite store (`<appdata>/mlflow.db`); fake-LLM runs and the demo skip logging | MLflow 3 disables the file store; first-use DB setup takes ~30 s, too slow for the demo. No tracker UI in skinny; `mlflow ui` needs the full package (P7). |
| 2026-11-01 | P4: ranker uses the strategic-tier model, panel the worker tier; ranker multiplier is the geometric mean of the variants (plan rotates all evenly), the best-ranked variant is the upside used by mid-flight optimization | Keeps the bounded x0.7-1.4 effect honest. |
| 2026-11-01 | P4: creators and organic reach are reported beside, not inside, paid totals; `all_in` adds them with creator fees | Free reach must not flatter paid CPA. |
| 2026-11-01 | P4: total reach now de-duplicates across platforms; multi-country CPM is the equal-weight blend | Fixes two P1/P0 known issues. |
| 2026-11-01 | P5: priors update as per-campaign *contributions* on the benchmark prior (`priors_learned.json`); a campaign counts for at most 2,000 Beta trials / 14 daily CPM observations (CPM: 4 pseudo-observations behind the prior mean, spread fixed) | One campaign is a noisy sample of a platform-wide rate; re-importing replaces, never double-counts; reset = delete the file. |
| 2026-11-01 | P5: fake-LLM runs and demo don't write to the ledger/proposals (`ADTEAM_LEARN_FROM_FAKE=1` for tests); experiment runs use `learn=False` | The demo must not pollute a user's ledger; experiment runs must not learn from each other. |
| 2026-11-01 | P5: the experiment's default only changes on a recommendation (>=6 decisive blind ratings, >=65% wins, Critic not >0.2 worse, not >1.5x slower); team.yaml is never edited automatically | Spec: change only if data supports it. |
| 2026-11-01 | P5: hypotheses can be marked held up/didn't only after real results are imported for that campaign | Only real results may validate or refute. |
| 2026-11-01 | P6: two image tiers (user-approved deviation from §0/§7 "no local diffusion"): private local **Sketch** tier (LCM Dreamshaper v7 int8 via `openvino-genai`, 1.1 GB, off by default, stamped "SKETCH - NOT FINAL", Ollama unloaded first) + cloud **Final** tier (fal) | The user doesn't want early ideas to leave the machine. Licence: CreativeML OpenRAIL-M (commercial use OK with its use restrictions). Measured 190-230 s per 512x768 image on this laptop (CPU was capped at ~1 GHz at the time), so it stays opt-in, per render, with the time shown. Its 1.2 GB safety-checker was not downloaded; the §8 prompt gate (`video/guard.py`) runs before every image instead. |
| 2026-11-01 | P6: Kokoro `kokoro-v1.0.int8.onnx` (92 MB) + voices (28 MB), Apache-2.0, as an optional add-on download | int8 is a third of the fp32 size and fast on CPU (~1.8x real time here). espeak-ng comes from the `espeakng-loader` wheel, so no system install. No Kokoro voice for Arabic: captions only, as §7 allows. Piper fallback and cloud TTS are TODO(P7). |
| 2026-11-01 | P6: frames drawn in Pillow, fed to MoviePy as a frame function (not MoviePy `TextClip`/`resize` effects); captions also written as `.vtt` | Much faster on CPU: three 1080p formats with voice render in ~57 s. The `.vtt` gives the GUI player a captions track for accessibility. |
| 2026-11-01 | P6: timeline never cuts the voice; if the voice runs past 30 s it is re-synthesised up to 1.3x faster; slack is trimmed before that | Captions stay synced and the ad lands in 15-30 s. |
| 2026-11-01 | P6: RTL captions via `arabic-reshaper` + `python-bidi` | Pillow's Windows wheels ship without libraqm (checked: `features.check('raqm')` is False). |
| 2026-11-01 | P6: fal prompts only (never the user's photos); cost from `cloud_media` prices in settings; plan and run both check `max_spend_usd` against `<appdata>/spend.json`; run refuses if the price rose since the confirmation | §7 / §9.1 "no surprises". Model ids and prices (flux/schnell $0.003 per image, Kling v3 pro i2v $0.11/s) are config, not code. Not tried against real fal (no key). |
| 2026-11-01 | P6: fake-team runs (demo, tests) render one 720p 9:16 video; the test suites use `ADTEAM_VIDEO__QUALITY=preview` | Keeps the demo fast (~15 s of rendering) and the test suites quick. |
| 2026-11-01 | P7: the default team is one setting, `team_preset` (lean11 / full17 / custom) in `<appdata>/settings.json`, chosen in Settings -> Team; new campaigns copy it; `custom_team` holds the custom grouping; `team.yaml` only defines the presets | The overnight lean11-vs-full17 result must be a one-click (or one-line) change, with no code edit. Running campaigns keep the team stored on them. |
| 2026-11-01 | P7: cloud keys stored DPAPI-encrypted (per Windows user) in `<appdata>/secrets.json`, put into the process environment for the providers; never returned by the API; left out of backups | No new dependency (ctypes), not plain text on disk, and a backup can't leak keys. |
| 2026-11-01 | P7: paid cloud LLM runs: the start endpoint estimates the cost (calls per tier x ~2,500 in / 700 out tokens x prices in `cloud_prices`), answers 402 with the amount, and the wizard asks; the estimate is recorded in the spend ledger. Not an in-graph interrupt | Same "no surprises" result with far less graph risk the day before the deadline. Prices in config are marked unverified. |
| 2026-11-01 | P7: Piper fallback runs Piper's VITS ONNX voices directly with onnxruntime + espeak-ng (from espeakng-loader), not the `piper-tts` package; voices are per-language add-ons (`piper-<lang>`, 20-63 MB) | `piper-tts` (piper1-gpl) is GPL-3.0 and adds a second espeak; the voices' own licences are per voice (shown). Verified with the 20 MB `de_DE-eva_k-x_low` voice (4.3 s clip in 5.6 s). Arabic (63 MB) not downloaded (over the 50 MB ask-first line); the GUI offers it. |
| 2026-11-01 | P7: optional cloud voice = OpenAI-compatible `/audio/speech`, used only when no local voice fits, switched on in Settings behind a cost confirmation and the spending cap | §7 "optional cloud TTS adapter" without a new SDK. Untested against a real service (no key). |
| 2026-11-01 | P7: "Open experiment tracker" opens an in-app page reading the local MLflow store; the full MLflow UI starts only if the full `mlflow` package is installed (developers) | The full package (Flask, pandas, pyarrow, scikit-learn...) is well over 50 MB and would bloat the installer. |
| 2026-11-01 | P7: notifications via `desktop-notifier` 6.2 (maintained, WinRT toasts); closing the window keeps a running campaign alive in the background; a second launch opens a window onto the running copy (`instance.json`); the worker exits when its parent dies | §9.1 "you can close this window". The orphan-worker fix also explains the stray `python` processes seen in earlier sessions. |
| 2026-11-01 | P7: installer = PyInstaller 6.22 onedir + Inno Setup 6.7.3, **per-user** (`PrivilegesRequired=lowest`, `{localappdata}\Programs\AdTeam`) | Installs silently with no admin prompt, which the acceptance test needs. Inno Setup 6.7.3 (May 2026, >2 weeks old, signed by Pyrsys B.V.) installed per-user in `%LOCALAPPDATA%\AdTeam-dev\InnoSetup6`; 7.x is newer but its 7.1.1 is 4 days old. |
| 2026-11-01 | P6: photo upload lives in the video panel ("Add your photos"); the wizard's drag-and-drop is still P7 | The video's first visual source is the user's own photos (§7), so the upload had to exist now. |

## Phase reports

### P0 Foundations — 2026-10-31
**Built:** uv project (Python 3.12) with pinned dependencies, plus pydantic-settings config with Speed/Balanced/Quality presets. Every fan-out knob lives in a preset.
- **LLM layer:** a provider abstraction (ollama / anthropic / openai_compatible through `init_chat_model`, plus the deterministic `fake`). `structured_call` validates every output, retries twice with the error in the prompt, then fails loudly and saves the raw reply.
- **Team:** Pydantic schemas for every output (each has a rationale) and 17 playbooks (written by a subagent, 365–448 words each). `team.yaml` defines lean11 and full17, and the agent factory checks that every role is covered exactly once.
- **Graph:** generated from a role-keyed `PIPELINE`, so nothing is hard-wired. Human checkpoints are interrupts, and a SQLite checkpointer handles resume.
- **Interfaces:** CLI `adteam run|team|serve`, SQLModel storage, two example products, CI workflow, pre-commit, and the `spec-reviewer` / `ui-tester` subagents.

The simulator v1 and `report.md` were written at the same time, so the P0 acceptance run already exercises the whole P1 chain on the fake LLM.

**Acceptance:** `uv run adteam run examples/glowbrew.yaml --llm fake --out out` wrote a full campaign folder in 4 s (9 LLM calls). `uv run pytest`: 38 passed. `ruff check`: clean.

**Deviations:** Python ≥3.12 (numpy 2.5 requires it). The P2 backend modules (`adteam/api`) are also in this commit because they were written while waiting for slow downloads; they are covered by `tests/test_api.py`.

**Known issues:** CI has not run (no remote yet). The priors are unverified vendor-blog ranges.

**Time:** about 1.5 h, mostly waiting on a ~2 MB/s network (models plus packages).

### P0 review follow-up — 2026-10-31
The spec-reviewer subagent ran as a general-purpose agent following `.claude/agents/spec-reviewer.md`, because project agents only register in a new session. Verdict: PASS WITH GAPS, nothing blocking. Gaps fixed:
- The media plan only covers platforms that have ads written for them.
- The fake team follows must-say and the per-platform format.
- `settings.json` merges below environment variables, key by key, using a pydantic-settings source.
- Paid providers are refused while the spending cap is 0 (`SpendCapError`). TODO(P3): spend approval card.
- The `custom` team starts from lean11.
- CLI runs keep their checkpoint inside the campaign folder, and `--llm` is validated.
- When concept rounds run out, a plain-language event says so, and the interrupt payload carries `rounds_left`.
- `edit_copy` on a draft returns 409.

Deferred to P4: one region multiplier per campaign (Shiftly targets GB and US). Noted as intended for now: full17 agents whose roles start in P3 load but don't run.

### P1 Ugly end-to-end (text, CLI) — 2026-10-31
**Built:** real prompts for Account Director → Planner (research, messaging) → Strategist → Creative Director → Copywriter (2 platforms) → Media Planner → simulator v1 (priors + delivery + Monte Carlo) → Analyst → `report.md`. Earlier work reaches each prompt as compact digests.

Priors are sourced 2026 vendor ranges in `data/benchmarks.yaml`, all `verified: false`. The §4.3 property tests pass, and Monte Carlo plus sensitivity runs in well under 1 s.

**Benchmarks on this machine** (i5-1035G1, 7.7 GB, CPU only):

| Model | Prefill | Generation |
|---|---|---|
| qwen3.5:4b | 30 tok/s | 6.6 tok/s |
| qwen3.5:2b | 46 tok/s | 12 tok/s |

| Run | Time | Calls | Output tokens | Retries |
|---|---|---|---|---|
| Balanced (4B), GlowBrew, first try | 33.6 min | 9 | 7,610 | 0 |
| **Balanced (4B), GlowBrew, tuned** | **26.3 min** ✅ | 10 | 6,996 | 1 |
| **Speed (2B), Shiftly** | **10.8 min** ✅ | 9 | 4,265 | 0 |

The first try missed the 30-minute target, and the E2E tests were sharing the CPU during it. Tuning to get under it: a brevity rule in every agent's system prompt, `num_predict=1400`, and Balanced copy variants cut from 3 to 2. The 2B model's first Speed attempt failed after 3 tries because it wrote budget shares as 70/20/10. Schemas now accept percentages as fractions (test added). Measured seconds per call (4B 157 s, 2B 72 s) are saved to `settings.json` after each real run and drive the GUI's time estimate.

**Quality notes:** the 4B copy is good and on-brief, with must-say lines used naturally. The 2B Analyst wrote a slogan as its headline, so the headline is now computed from the simulation and never left to the model. Small models still add unsourced claims (e.g. "$6+ per cup", "strict labor laws"); P3 Compliance and Critic deal with this. When frequency caps stop the budget from being spent, `report.md` now says so.

**Acceptance:** runs on local Ollama within the CPU target. `report.md` shows P10/P50/P90, the SIMULATED badge and the top-3 assumptions. `pytest`: 44 passed. `pytest -m local`: 1 passed (2B, 84 s).

**Known issues:**
- Reach is summed across platforms, which double-counts people (stated in the report).
- One region per campaign.
- The GUI Overview doesn't yet show the unspent-budget warning.

**Time:** about 2 h, mostly benchmark wall-clock.

### P2 App shell + GUI v1 — work-in-progress note (superseded by the report below)
**Built:**
- FastAPI app (token plus Host/Origin checks, SSE, decisions, copy edit and undo, demo)
- Worker process
- React GUI: setup, home, wizard, team at work, decision cards, Overview and Ads tabs, glossary
- `desktop/launch.py`

**Verified before the last round of fixes:**
- `pytest`: 47 passed
- Playwright E2E: 5 passed
- frontend lint clean, 22 unit tests pass, build OK
- Screenshots in `docs/screenshots/` were reviewed by me, by the spec-reviewer (PASS WITH GAPS) and by the ui-tester

The review fixes are done on the backend side: answering a decision after a pause now resumes the run, `queue_ahead` is added, a draft's file route returns 404, auth is robust to non-ASCII tokens, and new API tests cover these.

**Left to do before the P2 demo:**
1. The frontend polish list sent to the frontend subagent was interrupted part-way: toasts, close-window note, queue note, draft cleanup, placeholders, language and date formats, day counting, brief textareas, Term wrapping, concept-card labels, KPI grid, unspent-budget callout, platform names, amber contrast, i18n errors. Check which items landed with `git diff` and finish the rest.
2. Re-run `uv run pytest -m e2e tests/e2e`. The E2E test now also exercises "another round" and waits for `setup-models-ok`. `shot()` unsticks the header and waits for toasts to clear.
3. Re-review the screenshots, write the full P2 report here, commit, then **stop for the hands-on demo**.

### P2 App shell + GUI v1 — 2026-10-31
**Built:**
- **Backend:** FastAPI on 127.0.0.1 with a random port and a per-launch token. A pure-ASGI middleware checks Host, Origin and the token, plus a query-param token for EventSource.
  - SSE progress with Last-Event-ID replay.
  - Every other P2 endpoint: campaign CRUD with autosave, start/pause/cancel/resume, decisions, artifacts, copy edit with undo history, "Help me write this", the demo campaign, Ollama status/start/pull (progress streamed), hardware check, run-time estimate, settings.
- **Worker:** a separate spawn process. It runs one job at a time from the SQLite queue and requeues stale jobs on start, so runs resume from the LangGraph checkpoint after a crash. Events and "Needs you" decisions are written to SQLite.
- **Frontend:** React 19, Vite 8, Tailwind 4, hand-written shadcn-style components on Radix, TanStack Query, React Router 7 and i18next, with every string in `en.json`. The frontend subagent built it against a fixed API contract.
  - Screens: first-run setup, Home, 5-step wizard with autosave, Team at work (org chart, live feed, live text per agent, progress, pause/cancel/resume), decision cards (brief editing, concept picker with "another round"), workspace with Overview and Ads, and the Glossary.
  - Later tabs and pages show friendly "coming in a later version" states.
- **Desktop:** `desktop/launch.py` opens a pywebview (WebView2) window and falls back to the browser.

**Reviews:**
- **Spec review (subagent):** PASS WITH GAPS. It found one real bug: pausing during a decision and then answering it left the campaign stuck forever. Fixed; answering now requeues the job, and an API test covers it.
- **UI tester (subagent):** keyboard reach, focus rings, 200% zoom and error pages all OK. It listed 15 visual issues. All were fixed:
  - toasts: 4 s, cleared on route change, bottom corner
  - honest close-window note (no notifications until P7)
  - queue position shown
  - unnamed drafts hidden, plus "Delete draft"
  - no duplicate engine light
  - no focus ring on programmatically focused headings
  - neutral "e.g." placeholders
  - language names and local dates on Review
  - consistent 30-day default flight
  - brief textareas
  - four new glossary terms (hook, CTA, benchmark, ad fatigue)
  - Critic placeholder removed; "Why the Creative Director picks it" label
  - real buttons for another round, Approve and Reject
  - KPI grid without gaps
  - unspent-budget warning on Overview
  - platform display names
  - "Video idea" preview for video ads
  - darker amber (AA)
  - API errors moved to i18n
- **My own review:** I added "Joins later" for agents whose roles start in later phases, a "Thanks…" event when a decision is answered, the "Speed setting" wording, and no time-left estimate while waiting on the user.

**Acceptance:** a campaign can be started, followed and reviewed entirely in the GUI.
- `uv run pytest`: 47 passed.
- `uv run pytest -m e2e tests/e2e`: **5 passed**. This covers setup with a mocked Ollama, the wizard, the live view, the brief and concept decisions including another round, Overview, Ads edit/save/undo, every tab, and screenshots at 1366×768 and 1920×1080 in light and dark, asserting no horizontal scroll.
- Frontend: lint clean, 22 Vitest tests, build OK.

**Deviations (all planned stubs, §15.7):**
- Photo upload, Approve/Reject, "Make another version", Critic notes, and the Plan/Partners/PR/Results/Compliance/Learnings/Export tabs, Help and Settings arrive in P3–P5.
- Setup's "Get the free AI engine" opens the download page. The installer download and launch, voice check and cloud keys are P7.
- Windows notifications are P7.

**Known issues:**
- The dev launcher's worker is a daemon, so closing the window stops a run until the next launch (it resumes then).
- E2E doesn't yet cover the pause/cancel buttons or the error card through the GUI; the API tests cover the logic.
- The JS bundle is 573 kB, not yet code-split.

**Time:** about 3 h, including two subagent review rounds.

### P3 Full team — 2026-10-31
**Built:**
- **Process:** all 17 roles in the process, run by 11 agents (lean11) or 17 (full17). The graph is generated from a role-keyed `PIPELINE` with `Parallel` fan-out, which runs one branch after another when `parallel: false`.
- **Review gates:** Critic on strategy, Critic on concepts, CD on assets, Compliance, plus an out-of-line Copywriter revise step. Every gate is bounded by `max_review_rounds`.
- **New schemas and roles:** Critic, landing/email, social calendar, storyboard and image prompts, video render plan (code in lean11, an edit decision list from an LLM in full17), partners (archetypes or UNVERIFIED names, drafts only, disclosure enforced), PR kit, CD asset review, tracking plan (code in lean11, LLM spec in full17), compliance (code checks plus an LLM review), retrospective.
- **Report:** `report.md`, a self-contained `report.html` (every role's deliverable and rationale, SIMULATED badges), matplotlib charts, and `report.pdf` printed by headless Edge.
- **API:**
  - compliance ticks, with ids as content hashes
  - deterministic checks re-run after every edit, new version and export
  - asset approve/reject, text edits with undo history
  - "Make another version" as a worker job
  - ZIP/PDF export, blocked until every flagged item is ticked
  - a SQLite add-column migration
- **GUI** (frontend subagent plus my fixes): new "Brief & strategy" tab, Critic's notes on concept cards, Ads (approve/reject, another version, storyboard, landing/email editing, per-asset downloads), Plan (timeline, budget donut, social calendar, tracking downloads), Partners, PR, Results (fan chart, channel ranges, sensitivity in words), Compliance (ticks and notes), Learnings, Export.

**Local benchmark** (idle machine, Speed preset, qwen3.5:2b): **29.6 min**, 25 calls, 0 retries. All three review loops fired (Critic revise, CD revise, Compliance revise). An all-4B Balanced run would take about 65 min, which led to the tier and preset decisions above.

**Reviews:**
- **Spec review: FAIL**, with three blocking gaps, all fixed:
  - §11 artifacts not visible in the GUI → the "Brief & strategy" tab plus tracking downloads.
  - Edits and new versions skipped compliance → checks re-run, export blocked on new findings, regression test added.
  - A small model wrote "Verified:" for unverified partners → scrubbed, and partner text now goes through the claim checks.
  - Also fixed: a concept review gate, computed compliance counts, progress wording, a fake unsourced claim so the tick flow is tested, and screenshot coverage.
- **UI tester:** keyboard, focus, 200% zoom and the Critic's notes were fine. Fixed: undo after reload, primary-button focus ring, the ad action row, legend wrapping, and the fake PR wording.

**Acceptance:** every §11 artifact is produced and visible in the GUI, except video (P6).
- `pytest`: **82 passed**. The guardrail tests cover a named celebrity scrubbed and blocked, a celebrity requested in the input, `must_not_say`, made-up numbers and quotes, disclosure, unverified partners, regulated categories, timecodes and stable finding ids.
- E2E: **5 passed**. The journey now covers both decisions with "another round", every tab, approve, new version, compliance ticks and the ZIP and PDF downloads.
- Frontend: lint clean, 28 Vitest tests, build OK.

**Known issues:**
- Critic criterion names show as raw keys ("insight_truth").
- A Balanced run hasn't been timed with the new mixed tiers (estimated about 43 min, plus model swaps).
- Closing the dev window stops a run (it resumes on the next launch).
- What-if sliders are P4; video is P6.

**Credit note:** P3 used three subagent runs (frontend about 840K tokens across rounds, two reviewers about 300K). The user asked about lowering credit use; see the proposal in the session. It's not applied until they agree.

### P4 Simulator v2 - 2026-11-01
**Built:**
- **Simulator:** seasonality (CPM by flight date and region), per-day pacing, cross-platform reach de-duplication, multi-country CPM blend.
- **Creative ranker** (`sim/ranker.py`): plain pairwise LLM comparisons in random order, Bradley-Terry scores, CTR multiplier bounded x0.7-1.4.
- **Audience panel** (`sim/panel.py`): personas from the research segments write free-text reactions; Semantic Similarity Rating (embeddings vs. anchor statements, softmax) gives a 1-5 intent distribution; it changes CVR only (bounded x0.7-1.3) and surfaces objections. New `llm/embed.py` (Ollama or a hashed fake).
- **Earned reach** (`sim/earned.py`): creator module (tier followers x (1 - fake share) x reach rate, tracked-code conversions, fees parsed from the partner card) and a heavy-tailed organic/PR draw with a breakout chance.
- **Mid-flight optimization** (`sim/optimize.py`): the decision uses only the interim medians; budget moves from the costliest to the cheapest channel, creative rotates to the best-ranked ad; with vs. without on the same draws.
- **Validation harness** (`sim/validate.py`, `adteam validate-ranker --csv ...`): Kendall tau and top-1 against random on Upworthy tests, written to `reports/validation.md/json`; every campaign quotes the score in plain words (or says it hasn't been tested).
- **MLflow** (`experiments.py`): each real run logs params, P10/P50/P90 metrics and the report.
- **GUI:** Results tab gets what-if sliders (budget, days, channel split; `POST /api/campaigns/{id}/whatif`, numpy only, nothing saved), the mid-flight comparison, creators and press, and the ranking and panel block with the validation sentence. Report and Analyst prompt include the same facts.

**Acceptance:** `pytest`: 104 passed (21 new in `tests/test_p4.py`, plus an API what-if test). E2E: 5 passed (now moves a what-if slider). Frontend: lint clean, 30 Vitest, build OK. What-if recompute is well under 1 s. A campaign appears in MLflow (tested).

**Not done / known issues:**
- `reports/validation.md` does not exist yet: it needs the Upworthy Research Archive packages CSV (OSF `osf.io/jd64p`, download needs the user's OK) and a long local-model run.
- Real-model timing with ranker and panel is not measured; the Speed preset (29.6 min before) will go over 30 min by a few minutes.
- No "Open experiment tracker" button yet (needs the full mlflow package; P7).
- Priors are still unverified vendor ranges.
- An `adteam serve` process was already running and locks `adteam.exe`, so `uv sync` fails; mlflow-skinny and alembic were installed with `uv pip` and declared in `pyproject.toml`. Use `uv run --no-sync` until that process is stopped.

### P5 Learning loop + team experiment - 2026-11-01
**Built:**
- **Ledger** (`learning/ledger.py`): SQLite table + `learnings.jsonl`; sim-sourced learnings can only be hypotheses, validated/refuted need real evidence (enforced in code, tested). Embedding retrieval behind a `VectorStore`.
- **Retrieval:** top-5 learnings go into the Strategist and Creative Director prompts, which cite applied/rejected with reasons; stored per run and shown in the Learnings tab, report and `learnings_applied.md`.
- **Real results:** CSV/XLSX import with column auto-detect and mapping screen, template download, calibration (sim P10-P90 vs real per platform: CTR, buy rate, CPM, CPA, ROAS), ranker hit check, measured learnings, Beta-Binomial/lognormal prior updates (`learning/bayes.py`), prior history table. CLI `adteam import-results`.
- **Playbooks:** Analyst may propose up to 2 edits; Learnings page shows plain sentence + diff; approve edits `playbooks/*.md` and commits it to git.
- **Experiment:** `adteam experiment` / GUI (Compare > Team experiment) run lean11 vs full17; `reports/team_experiment.md` with time, calls, tokens, retries, Critic score, sim P50 sanity check, blind wins and a recommendation rule.
- **GUI:** Real results tab, Learnings library (filter, edit, retire, priors, proposals), Compare (side by side, blind A/B with reveal after choosing, experiment), live learnings count on Home.

**Acceptance:** `pytest`: 125 passed (21 new in `tests/test_p5.py`: anti-circularity, second campaign cites applied+rejected, import updates priors and calibrates, re-import idempotent, Excel, playbook git commit, blind labels hidden, recommendation rule). E2E: new `tests/e2e/test_learning.py` (import, calibration, library, compare, experiment, blind) passes; the screenshot/no-horizontal-scroll check passes with the new screens. Frontend: lint clean, 34 Vitest, build OK.

**Not done / known issues:**
- `reports/team_experiment.md` currently comes from the **fake** LLM (labelled "pipeline check only"). The real run (2 products x 2 teams x 2 repeats, Speed, roughly 4-5 h of CPU) has not been run, and no human blind ratings exist yet. Run `uv run adteam experiment --llm ollama --preset speed --repeats 2`, then rate pairs in Compare and run `adteam experiment-report`.
- Settings page is still a placeholder; the experiment wizard lives on Compare, and "Open experiment tracker" is P7. (Done in P7.)

**How to change the default team after the overnight run** (P7):
1. Run `uv run adteam experiment --llm ollama --preset speed --repeats 2`, rate the pairs in Compare -> Blind A/B, then `uv run adteam experiment-report`. Read the recommendation in `reports/team_experiment.md`.
2. If it recommends full17: in the app, **Settings -> Team -> "Full team (17 agents)"** (one click). Or add one line to `%LOCALAPPDATA%\AdTeam\settings.json`: `"team_preset": "full17"`. Or set `ADTEAM_TEAM_PRESET=full17`.
3. To change the shipped default for everyone, change one line in `adteam/config.py`: `team_preset: TeamPresetName = "lean11"` -> `"full17"`; the GUI, `adteam run` and `adteam team` all follow it (`team.yaml`'s `preset:` line is only a fallback for direct `load_team()` calls). Campaigns already started keep their team.
- Playbook proposals depend on the small model filling an optional field; none may appear on real runs.
- The e2e `test_full_journey` failed twice under heavy memory load (setup redirect timed out) and passed on a quiet machine.

### P6 Video - 2026-11-01
**Built:**
- **`adteam/video/`** (§7 tier 0):
  - `render.py`: storyboard -> per-scene voiceover -> visuals (user photos -> cloud finals -> private sketches -> Pillow motion graphics) -> 9:16 / 1:1 / 16:9 H.264 (CRF 23, veryfast) + JPG thumbnails + `.vtt` + `video.json`.
  - `assemble.py`: timeline that follows the storyboard and the full17 Video Producer's EDL (pace, transitions), never cuts the voice and lands in 15-30 s. Also Ken Burns pan/zoom, cut/fade/slide/zoom transitions, captions burned in per voice chunk, a logo/CTA end card, and an optional music bed from `<appdata>/music` ducked under speech.
  - `tts.py`: Kokoro int8 voice. `frames.py`: Pillow layers, brand palette from the brief, RTL shaping.
- **Sketch tier** (user-approved deviation, see Decisions): `sketch.py` with openvino-genai. It is off by default, every image is stamped, and the LLM is unloaded first.
- **Tier 1:** `adapters/fal.py` (plan with exact prompts and cost, then run; re-checks the spending cap and the confirmed price) and `spend.py` (spend ledger). Tier 2: `adapters/comfyui.py` stub (`NotImplementedError`).
- **Guardrail:** `guard.py` blocks real or famous people before any picture is made, locally or in the cloud. A storyboard naming a celebrity ends as video status "blocked" with no file written.
- **Pipeline:** the `video_producer` step renders (code in lean11; in full17 the LLM EDL drives it). A video failure never sinks the campaign. Re-renders and cloud finals are worker jobs (`video`, `video_final`).
- **API** (`api/video_api.py`): add-on status and resumable downloads (SSE), voice sample, make again (optionally with sketches), final-plan / final (409 while the cap is $0 or no key), photo upload.
- **GUI:** a Video panel in Ads & content.
  - Player with a format switch and a captions track.
  - Downloads (each format, captions, voiceover).
  - "Add your photos", "Use private sketches", "Make the video again".
  - Add-on downloads with progress, plus a voice sample player.
  - "Make final version (cloud)" card showing exactly what is sent, the cost and the remaining limit.
- The report shows the video line; the ZIP skips unstamped sketch copies.

**Acceptance (on this CPU):** the demo campaign rendered a **15.0 s vertical 1080x1920 video with a Kokoro voiceover (AAC) and synced burned-in captions** (all three formats in 57 s; a 720p demo render takes 15 s). It plays in the GUI Ads tab (checked in the browser: duration 15 s, 1080 wide, captions track loaded). The sketch path was also run end to end: 3 private sketches plus 3 formats took 730 s.

**Tests:**
- `pytest`: **139 passed**, 14 new in `tests/test_p6.py`. They cover: timeline 15-30 s and voice never cut, EDL followed, captions-only render in 3 formats, voice-synced scenes, Arabic captions-only and RTL shaping, photos first, celebrity blocked, sketch guard before the model, the sketch stamp, fal refused at a $0 cap and run against a mocked fal, spend ledger, resumable downloads, full17 pipeline + report, and the video API end to end.
- E2E: **8 passed**, including the new `tests/e2e/test_video.py` (plays, switch to 16:9, add photo -> re-render uses it, final card blocked at $0). Screenshots `40_video_player`, `41_video_final_card`.
- ruff clean; frontend lint clean, 34 Vitest, build OK.

**Not done / known issues:**
- fal never called for real (no `FAL_KEY`; model ids and prices are config, last checked 2026-09). The key field belongs to Settings (P7); today it's the `FAL_KEY` environment variable.
- Piper fallback and cloud TTS: TODO(P7). Arabic, Japanese, Chinese and other languages without a Kokoro voice get captions only.
- Sketch speed: 3-4 min per image on this laptop while the CPU sat at ~1 GHz (power or thermal cap; another process, `find.exe /`, was using a core). Fine for opt-in, not for every run.
- No storyboard editing in the GUI yet; "Make the video again" re-renders the same storyboard.
- The motion-graphic look is plain (gradient + shapes + bold type); the user's photos or sketches make it far better.
- The new video panel was checked only in light mode at 1366 (lean mode); the full screenshot set ran without overflow failures.

**Time:** about 2.5 h, mostly CPU-bound sketch benchmarks and test runs.

### P7 Ship it for non-engineers - 2026-11-01
**Built:**
- **Settings page** (§9.2.10): Speed; **Team** (lean11 / full17 / custom, who-does-what per agent, a custom grouping editor validated server-side, "Compare the teams" -> experiment); AI engine per tier (local Ollama / Anthropic / OpenAI-compatible, model, service address); spending limit (raising it asks, with the amount); cloud keys (DPAPI-encrypted, never shown again); video (quality, shapes, voice, sketches, paid cloud voice behind a cost dialog); notifications; folders; **backup and restore** (one ZIP: databases via SQLite online backup, settings, learnings, learned priors, spend ledger, optionally campaign folders; restore re-points campaign folders); model updates (re-pull); **Open experiment tracker** (in-app MLflow run list); **Copy diagnostic info** (keys/tokens/home path redacted).
- **Default team = one setting** (`team_preset` in `settings.json`), used by every new campaign, the CLI and `/api/team`; a custom team is frozen into the campaign folder on first use. How to switch after the overnight run: P5 report above.
- **First-run wizard**: "Install the free AI engine" (asks with the size, downloads the official `OllamaSetup.exe` with progress, checks its Authenticode signature is Ollama's, opens it), a Voice step (add-on + sample player), a Cloud extras step ("Leave blank to stay free and offline"). Demo campaign as before.
- **Help** (§9.2.11): guided tour (7 steps), FAQ (10), "What is a simulation and how much should I trust it?" (the "How sure is this?" links go there), and `docs/USER_GUIDE.md` rendered in the app with screenshots (`docs/guide/`).
- **Notifications + background**: Windows toasts when a run is ready, needs you, or stops; closing the window keeps a run going; second launch reuses the running copy; worker exits with its parent.
- **TODO(P7) stubs done**: Piper fallback voice (+ per-language voice add-ons, offered in the video panel), optional cloud voice adapter, paid-model cost confirmation (402 + wizard dialog; resumes don't re-charge; experiments refuse paid engines).
- **Wizard photo drop** (deferred from P6), lazy-loaded secondary pages, toasts de-duplicated.
- **Packaging**: `desktop/adteam.spec` (PyInstaller onedir, windowless), `desktop/installer.iss` (per-user, Start-menu + optional desktop shortcut, uninstaller, campaigns kept), `scripts/build_installer.py`, `scripts/installed_smoke.py`; CI gets an installer job; optional `Dockerfile` + `docker-compose.yml`.

**Reviews (demo stop, lean mode: one run each):**
- **spec-reviewer: PASS WITH GAPS.** Fixed: the windowless exe crashed at start (it really did, though not for the predicted reason: `scipy.stats` fails to import from PyInstaller's archive on Python 3.12.0 -> scipy collected as plain `.py`; stdout/stderr also redirected to `logs/console.log` when absent); resume/retry of a paid run got stuck on 402 and double-counted; experiments could run on a paid engine; a custom team could change under a paused campaign; the background app quit while a decision was waiting; downloaded Ollama installer not signature-checked. Not fixed (logged below): playbook edits in the installed app, SmartScreen screenshot, "Make another version" on a paid engine has no cost card.
- **ui-tester:** layout, overflow and contrast fine in light/dark at both sizes. Fixed: tracker numbers now "likely X (could be Y-Z)" with currency and friendly team/speed names; tour step numbers; custom-team dialog row layout; "MLflow" jargon; stacked duplicate toasts; checklist wording. Weak-evidence checklist rows noted below.

**Acceptance:** `scripts/build_installer.py` builds `dist/AdTeam-Setup.exe` (190 MB; PyInstaller + Inno Setup about 8 min here). `scripts/installed_smoke.py` installed it **silently in 44 s** (`/VERYSILENT /CURRENTUSER`, no admin prompt), then ran the **full Playwright suite against the installed `AdTeam.exe`: 11 passed** in 7.4 min (first-run wizard with mocked Ollama incl. the new voice and cloud-extras steps, new campaign, both decisions, demo campaign, every workspace tab, exports, real-results import, compare/blind A/B, team experiment, video, Settings incl. team switch, backup/restore, diagnostics, tracker, Help tour/guide, wizard photo drop, every screen at 1366x768 and 1920x1080 light/dark with no horizontal scroll), then uninstalled silently. The no-terminal checklist (38 rows) has a GUI path for every task.

**Tests:** `pytest`: 155 passed (16 new in `tests/test_p7.py`). E2E: 11 passed in dev and 11 passed against the installed app after the review fixes. ruff clean; frontend lint clean, 34 Vitest, build OK.

**Cuts and known issues (logged, nothing from the P7 acceptance list cut):**
- No SmartScreen screenshot in the guide: a locally built installer has no Mark-of-the-Web, so SmartScreen never appears here; the guide describes the two clicks in words.
- Real Ollama installer download/launch not run on this machine (Ollama is already installed); covered by a local mock test plus the signature check.
- Piper verified with the 20 MB German voice only; Arabic (63 MB) not downloaded (ask-first rule). Cloud voice and fal still untested against real services (no keys).
- Installed app: approved playbook edits are written into the install folder (no git there) and are lost on upgrade/uninstall and skipped by backups. TODO: user copy of playbooks in app data.
- "Make another version" on a paid engine relies on the cap check only (no cost card).
- Docker Compose written but not run (no Docker here); image tags unverified.
- Checklist rows 8, 12, 13, 31, 35, 37 rely partly on manual or API-only evidence; the installed-app run uses the silent install, not the SmartScreen click-through.
- Installer is unsigned (spec: "for now").
- JS main chunk still ~860 kB (secondary pages split out).
- About a dozen idle `python.exe` processes from earlier sessions (started 06:56-08:32, before this one) are still running; they look like orphaned workers from the old code (fixed now) and were left alone because this session didn't start them.

**Time:** about 5 h, including four installer builds (~8 min each) and the installed-app run.
- The real-model lean11 vs full17 experiment was **not** run (the user runs it overnight).

### P7 hotfix: installed app hung at the video producer - 2026-11-01
Found by the human's first real campaign in the installed app. The screen stayed on "video producer"; the worker had died.
- **Cause (proven):** PyInstaller took `msvcp140.dll` 14.16 and `vcruntime140.dll` from a Java 8 install on PATH (LibericaJDK), and onnxruntime (Kokoro voice) crashes in that old runtime. Same build, voice self-check: old DLL exits `0xC0000005`, new DLL makes real speech. Only the installed app was affected. The installed-app test missed it because its fake team has no voice.
- **Fix 1:** `desktop/adteam.spec` always ships the VC runtime from System32; `build_installer.py` refuses a bundled `msvcp140` older than 14.40.
- **Fix 2:** `server.watch_worker` notices a dead worker and restarts it. The job resumes from its checkpoint once; a second crash of the job shows an error with Retry (`worker.note_worker_crash`). After 5 restarts it gives up and fails waiting jobs too, so nothing spins forever.
- **New check:** `AdTeam.exe --self-check result.json` loads the native libraries and makes real speech; `installed_smoke.py` runs it before the GUI suite. Without a voice add-on (CI) it only loads the libraries.
- **Results:** pytest 161 passed, e2e 11/11 in dev, 11/11 against the installed app, ruff clean. Frontend not touched, so its lint/test/build were not rerun.
- **Not verified:** the sketch model in the fixed build. Its check failed allocating memory during inference (about 900 MB free), a normal Python error that falls back to motion graphics. No full real-model campaign has been rerun in the installed app yet.
- **Known side effect:** `installed_smoke.py` shares the app's AppId, so its uninstall removes the Start-menu shortcut and uninstall entry of a real install on the same PC. Reinstalling restores them.

