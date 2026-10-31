# AdTeam build log

Built entirely by Claude Code (Opus 5.5) following SPEC.md §15. The human approved the P0–P2
plan once (2026-10-31) and answered three setup questions; everything else is recorded here.

## Phase checklist
- [x] P0 Foundations (2026-10-31)
- [ ] P1 Ugly end-to-end (text, CLI)
- [ ] P2 App shell + GUI v1 → **demo stop**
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
