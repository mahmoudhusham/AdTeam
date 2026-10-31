# AdTeam build log

Built entirely by Claude Code (Opus 5.5) following SPEC.md §15. The human approved the P0–P2
plan once (2026-10-31) and answered three setup questions; everything else is recorded here.

## Phase checklist
- [x] P0 Foundations (2026-10-31)
- [x] P1 Ugly end-to-end (text, CLI) (2026-10-31)
- [x] P2 App shell + GUI v1 (2026-10-31) → **demo stop: waiting for the human**
- [ ] P3 Full team
- [ ] P4 Simulator v2
- [ ] P5 Learning loop + team experiment
- [ ] P6 Video
- [ ] P7 Ship it → **final demo stop**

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
