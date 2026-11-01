"""Team experiment (§2.4): lean11 vs full17, with blind human preference.

Runs are ordinary autopilot campaigns tagged with an ``experiment_id`` (hidden from Home), so the
worker, the GUI and the blind A/B screen all treat them like any other campaign. This module
plans the runs, collects the numbers and writes ``reports/team_experiment.md``.
"""

from __future__ import annotations

import json
import time
import uuid
from itertools import combinations
from pathlib import Path

from scipy import stats
from sqlmodel import select

from adteam.campaign import load_artifacts
from adteam.config import get_settings, project_root
from adteam.product import Product, load_product
from adteam.storage import Campaign, Job, Rating, session

DEFAULT_TEAMS = ("lean11", "full17")
MIN_RATINGS = 6  # decisive blind ratings needed before a recommendation can change the default
WIN_SHARE = 0.65  # share of decisive ratings a team must win
MAX_CRITIC_DROP = 0.2  # ...without a worse Critic score by more than this
MAX_TIME_RATIO = 1.5  # ...and without taking more than this much longer


def reports_dir() -> Path:
    return project_root() / "reports"


def example_products() -> list[Path]:
    return sorted((project_root() / "examples").glob("*.yaml"))


def queue_runs(db_path: Path, campaigns_dir: Path, teams: list[str], products: list[Path], repeats: int,
               preset: str, backend: str | None = None, experiment_id: str | None = None) -> str:
    """Create one queued campaign + job per (product, team, repeat). Returns the experiment id."""
    from adteam.campaign import new_campaign_dir

    eid = experiment_id or uuid.uuid4().hex[:8]
    with session(db_path) as s:
        for path in products:
            product = load_product(path)
            for rep in range(1, repeats + 1):
                for team in teams:
                    folder = new_campaign_dir(campaigns_dir, product)
                    c = Campaign(name=f"{product.name} (experiment run {rep})", product_json=product.model_dump_json(),
                                 folder=str(folder), status="queued", mode="autopilot", preset=preset,
                                 team_preset=team, backend=backend, experiment_id=eid)
                    s.add(c)
                    s.add(Job(campaign_id=c.id, thread_id=uuid.uuid4().hex))
        s.commit()
    return eid


def critic_scores(arts: dict) -> dict:
    """Mean Critic rubric score (1-5) per deliverable: the last strategy review and the chosen concept."""
    strat = (arts.get("reviews") or {}).get("strategy") or []
    s_scores = [x["score"] for x in (strat[-1]["scores"] if strat else [])]
    cs = arts.get("concepts") or {}
    notes = cs.get("critic_notes") or []
    idx = int(cs.get("chosen_index", 0))
    c_scores = [n["score"] for n in notes if n.get("concept_index") == idx]
    mean = lambda xs: round(sum(xs) / len(xs), 2) if xs else None  # noqa: E731
    both = s_scores + c_scores
    return {"strategy": mean(s_scores), "concept": mean(c_scores), "overall": mean(both)}


def collect(db_path: Path, experiment_id: str | None = None) -> list[dict]:
    """One row per finished experiment run with its measured numbers."""
    with session(db_path) as s:
        q = select(Campaign).where(Campaign.experiment_id != "")
        if experiment_id:
            q = q.where(Campaign.experiment_id == experiment_id)
        camps = s.exec(q).all()
    rows = []
    for c in camps:
        if c.status != "done" or not c.folder:
            continue
        folder = Path(c.folder)
        try:
            run = json.loads((folder / "run.json").read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            run = {}
        arts = load_artifacts(folder)
        conv = ((arts.get("simulation") or {}).get("total") or {}).get("conversions") or {}
        usage = run.get("usage") or {}
        rows.append({
            "campaign_id": c.id, "experiment_id": c.experiment_id, "product": Product.model_validate(c.product).name,
            "team": c.team_preset, "seconds": run.get("seconds"), "calls": usage.get("calls"),
            "output_tokens": usage.get("output_tokens"), "retries": usage.get("retries"),
            "critic": critic_scores(arts), "sim_conversions_p50": conv.get("p50"),
            "backend": run.get("llm_backend") or c.backend or "settings", "preset": c.preset,
        })
    return rows


def ratings(db_path: Path, experiment_id: str | None = None) -> list[Rating]:
    with session(db_path) as s:
        q = select(Rating)
        if experiment_id:
            q = q.where(Rating.experiment_id == experiment_id)
        return list(s.exec(q).all())


def _mean(xs: list) -> float | None:
    xs = [x for x in xs if x is not None]
    return sum(xs) / len(xs) if xs else None


def team_stats(rows: list[dict], rts: list[Rating]) -> dict[str, dict]:
    team_of = {r["campaign_id"]: r["team"] for r in rows}
    out: dict[str, dict] = {}
    for team in sorted({r["team"] for r in rows}):
        rs = [r for r in rows if r["team"] == team]
        wins = sum(1 for x in rts if team_of.get(x.chosen) == team)
        seen = sum(1 for x in rts if team in (team_of.get(x.left_id), team_of.get(x.right_id)))
        out[team] = {
            "runs": len(rs), "minutes": (_mean([r["seconds"] for r in rs]) or 0) / 60 or None,
            "calls": _mean([r["calls"] for r in rs]), "tokens": _mean([r["output_tokens"] for r in rs]),
            "retries": _mean([r["retries"] for r in rs]),
            "critic_strategy": _mean([r["critic"]["strategy"] for r in rs]),
            "critic_concept": _mean([r["critic"]["concept"] for r in rs]),
            "critic": _mean([r["critic"]["overall"] for r in rs]),
            "sim_p50": _mean([r["sim_conversions_p50"] for r in rs]),
            "wins": wins, "compared": seen,
        }
    return out


def recommend(stats_: dict[str, dict], rts: list[Rating], rows: list[dict], backend_note: str = "") -> dict:
    """Keep the default (lean11) unless the data clearly supports full17."""
    decisive = [x for x in rts if x.chosen != "tie"]
    team_of = {r["campaign_id"]: r["team"] for r in rows}
    wins = {t: sum(1 for x in decisive if team_of.get(x.chosen) == t) for t in stats_}
    n = sum(wins.values())
    base = {"decisive": n, "wins": wins, "needed": MIN_RATINGS}
    if backend_note:
        return {**base, "verdict": "keep", "text": f"Keep lean11 as the default. {backend_note}"}
    if len(stats_) < 2 or "lean11" not in stats_ or "full17" not in stats_:
        return {**base, "verdict": "keep", "text": "Keep lean11 as the default: both teams need finished runs first."}
    if n < MIN_RATINGS:
        return {**base, "verdict": "keep",
                "text": (f"Keep lean11 as the default for now. Only {n} of the {MIN_RATINGS} blind ratings needed "
                         "have been made, so the data can't yet support a change. Rate more pairs on the Compare page.")}
    f_share = wins["full17"] / n
    p = float(stats.binomtest(wins["full17"], n, 0.5).pvalue)
    lean, full = stats_["lean11"], stats_["full17"]
    critic_ok = (full["critic"] or 0) >= (lean["critic"] or 0) - MAX_CRITIC_DROP
    time_ok = not (lean["minutes"] and full["minutes"]) or full["minutes"] <= lean["minutes"] * MAX_TIME_RATIO
    base["p_value"] = p
    if f_share >= WIN_SHARE and critic_ok and time_ok:
        return {**base, "verdict": "switch",
                "text": (f"Switch the default to full17. People chose it in {f_share:.0%} of {n} blind ratings "
                         f"(p = {p:.2f}), its Critic scores are not worse and it is not much slower.")}
    if f_share >= WIN_SHARE:
        why = []
        if not critic_ok:
            why.append("its Critic scores are lower")
        if not time_ok:
            why.append(f"it takes more than {MAX_TIME_RATIO:g}x as long")
        return {**base, "verdict": "keep",
                "text": f"Keep lean11. full17 won {f_share:.0%} of ratings but {' and '.join(why)}."}
    if f_share <= 1 - WIN_SHARE:
        return {**base, "verdict": "keep",
                "text": f"Keep lean11. People preferred it in {1 - f_share:.0%} of {n} blind ratings (p = {p:.2f})."}
    return {**base, "verdict": "keep",
            "text": (f"Keep lean11: no clear winner (full17 won {f_share:.0%} of {n} ratings, p = {p:.2f}), "
                     "and lean11 is cheaper to run.")}


def _f(x, fmt="{:.1f}", dash="n/a") -> str:
    return fmt.format(x) if x is not None else dash


def build_report(db_path: Path, experiment_id: str | None = None) -> tuple[str, dict]:
    rows = collect(db_path, experiment_id)
    rts = ratings(db_path, experiment_id)
    st = team_stats(rows, rts)
    backends = sorted({r["backend"] for r in rows})
    note = ("These runs used the built-in test AI (fake), which is not a real model, so they only prove the "
            "pipeline works and say nothing about team quality." if backends == ["fake"] else "")
    rec = recommend(st, rts, rows, note)
    lines = ["# Team experiment: lean11 vs full17", "",
             f"_Generated {time.strftime('%Y-%m-%d %H:%M')}. Runs: {len(rows)}; blind ratings: {len(rts)}; "
             f"backend: {', '.join(backends) or 'none yet'}; speed preset: "
             f"{', '.join(sorted({r['preset'] for r in rows})) or 'n/a'}._", ""]
    if note:
        lines += [f"> **Pipeline check only.** {note}", ""]
    lines += ["## Recommendation", "", f"**{rec['text']}**", "",
              f"The default changes only if there are at least {MIN_RATINGS} decisive blind ratings, one team wins "
              f"at least {WIN_SHARE:.0%} of them, and it is not worse on Critic score (by more than "
              f"{MAX_CRITIC_DROP}) or more than {MAX_TIME_RATIO:g}x slower.", "",
              "## Results by team", "",
              "| Team | Runs | Minutes per run | LLM calls | Output tokens | Retries | Critic (1-5) | Blind wins |",
              "|---|---|---|---|---|---|---|---|"]
    for t, x in st.items():
        lines.append(f"| {t} | {x['runs']} | {_f(x['minutes'])} | {_f(x['calls'], '{:.0f}')} | "
                     f"{_f(x['tokens'], '{:,.0f}')} | {_f(x['retries'], '{:.1f}')} | {_f(x['critic'], '{:.2f}')} "
                     f"| {x['wins']} of {x['compared']} |")
    lines += ["", "Critic score: mean rubric score for the strategy and the chosen concept "
              "(insight, distinctiveness, scroll-stopping, brand fit, feasibility).", "",
              "## Critic score by deliverable", "", "| Team | Strategy | Chosen concept |", "|---|---|---|"]
    for t, x in st.items():
        lines.append(f"| {t} | {_f(x['critic_strategy'], '{:.2f}')} | {_f(x['critic_concept'], '{:.2f}')} |")
    lines += ["", "## Simulator sanity check", "",
              "Simulated customers (P50). This checks the pipeline produces sensible numbers; it is **not** a "
              "measure of how good a team's work is.", "", "| Team | Simulated customers (P50, mean of runs) |", "|---|---|"]
    for t, x in st.items():
        lines.append(f"| {t} | {_f(x['sim_p50'], '{:,.0f}')} |")
    lines += ["", "## Blind human preference", ""]
    if rts:
        team_of = {r["campaign_id"]: r["team"] for r in rows}
        for a, b in combinations(sorted(st), 2):
            wa = sum(1 for x in rts if team_of.get(x.chosen) == a)
            wb = sum(1 for x in rts if team_of.get(x.chosen) == b)
            ties = sum(1 for x in rts if x.chosen == "tie")
            lines.append(f"- {a}: {wa}, {b}: {wb}, no preference: {ties}.")
    else:
        lines.append("No blind ratings yet. Open Compare in the app and choose the campaign you would run.")
    lines += ["", "## Runs", "", "| Product | Team | Minutes | Calls | Retries | Critic | Simulated customers (P50) |",
              "|---|---|---|---|---|---|---|"]
    for r in sorted(rows, key=lambda r: (r["product"], r["team"])):
        lines.append(f"| {r['product']} | {r['team']} | {_f((r['seconds'] or 0) / 60 or None)} | {r['calls']} | "
                     f"{r['retries']} | {_f(r['critic']['overall'], '{:.2f}')} | {_f(r['sim_conversions_p50'], '{:,.0f}')} |")
    return "\n".join(lines) + "\n", {"teams": st, "recommendation": rec, "runs": len(rows), "ratings": len(rts),
                                     "pipeline_check_only": bool(note)}


def write_report(db_path: Path | None = None, experiment_id: str | None = None) -> tuple[Path, dict]:
    md, data = build_report(db_path or get_settings().db_path, experiment_id)
    out = reports_dir()
    out.mkdir(parents=True, exist_ok=True)
    (out / "team_experiment.md").write_text(md, encoding="utf-8")
    (out / "team_experiment.json").write_text(json.dumps(data, indent=2, default=str), encoding="utf-8")
    return out / "team_experiment.md", data


def status(db_path: Path, experiment_id: str) -> dict:
    with session(db_path) as s:
        camps = s.exec(select(Campaign).where(Campaign.experiment_id == experiment_id)).all()
    by = {}
    for c in camps:
        by[c.status] = by.get(c.status, 0) + 1
    return {"id": experiment_id, "total": len(camps), "done": by.get("done", 0), "by_status": by,
            "created": min((c.created for c in camps), default=0),
            "finished": bool(camps) and all(c.status in ("done", "error", "cancelled") for c in camps)}
