# AdTeam: notes for Claude Code sessions

AdTeam is a local desktop app in which a team of AI agents runs a marketing campaign for
non-engineers. **SPEC.md is the source of truth.** BUILD_LOG.md has the phase checklist and
reports. Claude Code writes 100% of the code; the human only directs and reviews (§15).

## Machine (dev = target)
Windows 11, i5-1035G1 (4C/8T), **7.7 GB RAM**, no GPU. Ollama 0.40 on :11434.
RAM is the tight constraint: one model loaded at a time, `num_ctx` 6–12k, sequential by default.

## Setup
- Python 3.12 via **uv** (`uv sync --all-extras`). Slow network: `$env:UV_HTTP_TIMEOUT='1800'`.
- Node is portable (no admin) in `%LOCALAPPDATA%\AdTeam-dev\node` (v24 LTS). Run node/npm through
  `uv run python scripts/dev_env.py npm ...` so it is on PATH.
- Models: `qwen3.5:4b` (Balanced/Quality), `qwen3.5:2b` (Speed), `nomic-embed-text` (embed).
- Video add-ons (optional, from the Ads tab): Kokoro voice (121 MB) and the sketch model (1.1 GB) in
  `%LOCALAPPDATA%\AdTeam\models`. A running `adteam serve` locks `adteam.exe`, so `uv sync` fails:
  use `uv run --no-sync` / `uv pip install` until it is stopped.

## Common commands
```
uv run pytest -q                                       # fast suite (fake LLM)
uv run pytest -m local                                 # real-model smoke test (needs Ollama)
uv run ruff check .
uv run adteam run examples/glowbrew.yaml --llm fake    # whole pipeline in seconds
uv run adteam run examples/glowbrew.yaml --llm ollama --preset balanced
uv run adteam team --preset full17                     # show role -> agent grouping
uv run adteam import-results <campaign-id> results.csv # real results -> calibration, priors, learnings
uv run adteam experiment --llm fake --repeats 1        # lean11 vs full17 -> reports/team_experiment.md
uv run adteam experiment-report                        # rebuild that report from runs + blind ratings
uv run python desktop/launch.py                        # the app in its own window (dev)
uv run adteam serve --open-browser                     # API + worker, opens the browser
uv run python scripts/build_installer.py               # frontend + PyInstaller onedir + Inno Setup -> dist/AdTeam-Setup.exe
uv run python scripts/installed_smoke.py dist/AdTeam-Setup.exe   # silent install, e2e vs the installed exe, uninstall

# frontend (portable node via scripts/dev_env.py)
uv run python scripts/dev_env.py npm --prefix frontend ci
uv run python scripts/dev_env.py npm --prefix frontend run build   # -> frontend/dist (served by FastAPI)
uv run python scripts/dev_env.py npm --prefix frontend run lint
uv run python scripts/dev_env.py npm --prefix frontend run test -- --run
uv run pytest -m e2e tests/e2e        # Playwright GUI journey + screenshots -> docs/screenshots/
```
Fake-LLM GUI for manual poking: set `ADTEAM_STRATEGIC__PROVIDER=fake`, `ADTEAM_WORKER__PROVIDER=fake`,
`ADTEAM_FAKE_DELAY=0.5`, and a throwaway `ADTEAM_APP_DATA_DIR`, then `uv run adteam serve --open-browser`.

## Architecture (where things are)
- `adteam/config.py`: Settings (env `ADTEAM_*`, nested with `__`, plus `settings.json` in app
  data); presets Speed/Balanced/Quality hold every fan-out knob. App data:
  `%LOCALAPPDATA%\AdTeam`; campaigns: `Documents\AdTeam`.
- `adteam/llm/`: `LLM.generate()` per backend (`LangChainLLM` for ollama / anthropic /
  openai_compatible via `init_chat_model`; `FakeLLM` returns schema-valid canned JSON built from
  the product). `structured_call()` validates with Pydantic, retries twice with the error in the
  prompt, then raises `AgentOutputError` (with `.plain` for the GUI) and saves raw output to
  `<campaign>/_raw/`.
- `adteam/agents/`: `schemas.py` (all outputs, each with `rationale`), `factory.py` (team.yaml +
  playbooks -> `AgentSpec`s; validates every role is covered exactly once), `roles.py` (one handler
  per role: prompt -> LLM -> writer).
- `adteam/graph.py`: `PIPELINE` is a list of `Step`s keyed by **role** (+ optional task, e.g.
  `critic:strategy`) and `Parallel` blocks; `build_graph` maps roles to the team's agents,
  merging consecutive steps of one agent into one node unless a loop jumps to them. Code roles
  (team.yaml `code_roles`) run `roles.CODE_HANDLERS`. Review gates (`gate_back=`) loop at most
  `max_review_rounds`; `LOOP_STEPS` (copywriter revise) run only when a gate sends work there.
  `Parallel` fans out when `preset.parallel`, else runs branches one after another.
  Checkpoints (`approve_brief`, `pick_concept`) are LangGraph `interrupt()`s, skipped on autopilot.
- `adteam/compliance/rules.py`: deterministic §8 checks (must-not-say, real people in visuals,
  unsourced numbers/quotes, superlatives, disclosure, unverified partners, regulated
  categories, must-say). Non-pass items need a human tick (GUI) before export.
- `adteam/ops/tracking.py`: UTM/naming + tracking_plan.csv + results import template.
- `adteam/report/build.py`: report.md/html, matplotlib charts, PDF via headless Edge
  (`--print-to-pdf`, absolute paths, temp profile; Chrome/Chromium fallback).
- `adteam/api/workspace.py`: compliance ticks, asset approve/reject, text edits with undo,
  "make another version" (a `variant` Job run by the worker), ZIP/PDF export.
- `adteam/campaign.py`: `run_campaign()` starts / resumes (Command(resume=...)) / continues after
  a crash, using the SQLite checkpointer at `<appdata>/checkpoints.db`.
- `adteam/sim/`: `priors.py` (P10/P90 -> lognormal/Beta), `montecarlo.py` (vectorised delivery
  model, summaries, one-at-a-time sensitivity), `step.py` (graph step), `summary.py` (plain words).
- `adteam/learning/` (P5): `ledger.py` (Learning table + `learnings.jsonl` mirror + `VectorStore`
  retrieval; **the anti-circularity rule is enforced here**: sim -> hypothesis only, validated/refuted
  need real evidence), `service.py` (retrieval at campaign start into `_state/learnings_retrieved.json`,
  `record_campaign` in the Retrospective, `run_import`), `calibration.py` (CSV/XLSX read, column
  auto-detect, sim-vs-real checks, ranker check, measured learnings), `bayes.py` (Beta-Binomial /
  lognormal updates stored as per-campaign *contributions* in `<appdata>/priors_learned.json`;
  `load_priors()` overlays them; only `update_from_real` writes it), `playbooks.py` (Analyst proposals ->
  approve -> edit `playbooks/*.md` + git commit). `adteam/experiment.py`: team experiment (runs are
  normal autopilot campaigns with `experiment_id`, hidden from Home, `learn=False`) + report.
  API in `adteam/api/learning_api.py`. Fake-LLM runs don't write to the ledger unless
  `ADTEAM_LEARN_FROM_FAKE=1` (tests/e2e), so the demo can't pollute a user's ledger.
- `adteam/video/` (P6, §7): `render.py` (`render_campaign` never raises; visual priority user photos ->
  cloud finals -> private sketches -> Pillow motion graphics), `assemble.py` (timeline that never cuts
  the voice and lands in 15-30 s, Ken Burns, transitions, burned-in captions + `.vtt`, music ducking
  from `<appdata>/music`, MoviePy + imageio-ffmpeg H.264 export, thumbnails), `frames.py` (Pillow
  layers; RTL via arabic-reshaper + python-bidi since Pillow has no raqm here), `tts.py` (Kokoro int8
  via kokoro-onnx, per scene; no voice for e.g. Arabic -> captions only), `sketch.py` (private local
  LCM Dreamshaper v7 via openvino-genai, off by default, stamped "SKETCH - NOT FINAL", unloads Ollama
  first), `models.py` (add-on downloads into `<appdata>/models`), `guard.py` (no real people, last gate
  before any picture), `spend.py` (`<appdata>/spend.json` vs `max_spend_usd`), `adapters/fal.py`
  (plan = exactly what is sent + cost; run re-checks the cap), `adapters/comfyui.py` (stub).
  Runs in the `video_producer` step; re-renders and cloud finals are `video` / `video_final` Jobs
  (`api/video_api.py`). Fake-team runs render one 720p 9:16 video; tests use `ADTEAM_VIDEO__QUALITY=preview`.
- `adteam/report/markdown.py`: report.md. `adteam/outputs.py`: every §11 file writer.
- `adteam/storage/`: SQLModel tables Campaign, Job, Event, Decision (WAL mode).
- `adteam/api/`: `server.py` (FastAPI on 127.0.0.1:random port; `auth.py` pure-ASGI middleware
  checks the per-launch token + Host + Origin; SSE progress at `/api/campaigns/{id}/events`),
  `worker.py` (separate spawn process; one job at a time from the SQLite queue; events and
  "Needs you" decisions written to SQLite; stale 'running' jobs requeued on start = crash resume).
  Artifacts for the GUI are snapshotted to `<campaign>/_state/artifacts.json` after every step.
- `frontend/`: React 19 + Vite 8 + Tailwind 4 + Radix (shadcn-style, hand-written in
  `components/ui`) + TanStack Query + React Router 7 + i18next (all strings in
  `src/locales/en.json`). Token arrives as `?token=` once and lives in sessionStorage.
  Pages: `pages/Setup`, `Home`, `wizard/`, `campaign/` (TeamAtWork, DecisionCard, Workspace tabs).
- `desktop/launch.py`: the app entry (dev and `AdTeam.exe`): pywebview window (WebView2) with browser
  fallback; single instance via `<appdata>/instance.json`; closing the window keeps a running campaign
  going in the background (quits when idle); `--serve-only --port --token` for the smoke test. The
  worker exits by itself when its parent process dies.
- P7: `api/settings_api.py` (full Settings incl. **team default** `team_preset` / `custom_team` in
  `settings.json`, tiers, video, folders, cloud keys, paid-run cost, backup/restore, diagnostics,
  tracker, Ollama installer download, in-app user guide), `secrets.py` (DPAPI-encrypted keys ->
  env), `maintenance.py` (backup ZIP, restore, diagnostics, rotating log in `<appdata>/logs`),
  `tracker.py` (MLflow runs for the in-app tracker), `notify.py` (desktop-notifier toasts; off in
  tests via `ADTEAM_NOTIFICATIONS=false`), `video/tts.py` Piper fallback (VITS ONNX via onnxruntime,
  voices are add-ons `piper-<lang>`), `video/adapters/cloud_tts.py` (paid, behind the cap).
  `agents.factory.team_for(settings, preset)` is the one way to get a campaign's team.
- Packaging: `desktop/adteam.spec` (PyInstaller onedir; data in `_internal` = `project_root()`),
  `desktop/installer.iss` (per-user, no admin, silent with `/VERYSILENT /CURRENTUSER`). Inno Setup 6.7.3
  lives per-user in `%LOCALAPPDATA%\AdTeam-dev\InnoSetup6`. `docs/guide/` = the screenshots the user
  guide shows (bundled). `Dockerfile` + `docker-compose.yml`: optional dev setup, untested here.
  The spec forces the VC runtime from System32 (PATH had a 2018 copy that crashed onnxruntime);
  `AdTeam.exe --self-check result.json` tests real voice in the bundle. `installed_smoke.py`'s
  uninstall removes a real install's Start-menu shortcut: reinstall afterwards.
- `server.watch_worker` restarts a dead worker; `worker.note_worker_crash` resumes a job once, then errors.

## Conventions
- Prompts are short and imperative; earlier work is passed as compact digests (`roles.d_*`), not
  full text, because small CPU models are slow at reading long prompts.
- Simulated numbers always say SIMULATED and are shown as "likely X (could be Y–Z)".
- Simulation output must never update priors or create `validated` learnings (§5).
- Out-of-phase features: stub with `NotImplementedError` + `TODO(Pn)`.
- Commits: made by Claude Code with the `Co-Authored-By: Claude` trailer. Local git only (no
  remote yet).

## Decisions log
See BUILD_LOG.md -> "Decisions".
