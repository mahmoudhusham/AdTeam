"""Validation harness (§4.3): backtest the creative ranker on real headline A/B tests.

Data: the Upworthy Research Archive (real headline experiments with measured impressions and clicks).
Pass its packages CSV (columns: clickability_test_id, headline, impressions, clicks). We rank each
test's headlines with the same pairwise-LLM ranker the simulator uses and compare with the real
click order: Kendall tau and top-1 accuracy, against a random-guess baseline.

Results go to ``reports/validation.md`` and ``reports/validation.json``; every campaign quotes
the score in plain words.
"""

from __future__ import annotations

import json
import random
from collections import defaultdict
from datetime import date
from pathlib import Path

import numpy as np
from scipy import stats

from adteam.config import project_root
from adteam.sim.ranker import judge_pair, rank_texts

MIN_IMPRESSIONS = 1000  # per headline, so a click rate is measurable
MAX_HEADLINES = 4  # keeps the pair count (and CPU time) small


def reports_dir() -> Path:
    return project_root() / "reports"


def load_tests(csv_path: Path, n_tests: int, seed: int = 0) -> list[dict]:
    """Sample ``n_tests`` tests with 2..4 headlines, each measured on >= 1,000 impressions."""
    import csv

    groups: dict[str, list[dict]] = defaultdict(list)
    with open(csv_path, encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            try:
                imp, clk = float(row["impressions"]), float(row["clicks"])
            except (KeyError, ValueError):
                continue
            if imp >= MIN_IMPRESSIONS and row.get("headline"):
                groups[row["clickability_test_id"]].append(
                    {"headline": row["headline"].strip(), "ctr": clk / imp, "impressions": imp})
    tests = []
    for tid, rows in groups.items():
        uniq = {r["headline"]: r for r in rows}  # the archive repeats headlines across packages
        rows = list(uniq.values())
        if 2 <= len(rows) <= MAX_HEADLINES and len({r["ctr"] for r in rows}) > 1:
            tests.append({"id": tid, "headlines": [r["headline"] for r in rows],
                          "ctr": [r["ctr"] for r in rows]})
    tests.sort(key=lambda t: t["id"])
    random.Random(seed).shuffle(tests)
    return tests[:n_tests]


def score_tests(tests: list[dict], judge, *, rounds: int = 1, seed: int = 0, on_test=None) -> dict:
    taus, hits, rand_hits = [], [], []
    for i, t in enumerate(tests):
        res = rank_texts(t["headlines"], judge, rounds=rounds, seed=seed + i)
        s = np.array(res["scores"])
        tau = stats.kendalltau(s, t["ctr"]).statistic
        taus.append(0.0 if np.isnan(tau) else float(tau))
        hits.append(int(np.argmax(s) == int(np.argmax(t["ctr"]))))
        rand_hits.append(1.0 / len(t["headlines"]))
        if on_test:
            on_test(i + 1, len(tests))
    n = max(len(tests), 1)
    top1 = float(np.mean(hits)) if hits else 0.0
    # Rough 95% interval on top-1 (normal approximation), so the report doesn't oversell small n.
    half = 1.96 * np.sqrt(max(top1 * (1 - top1), 1e-9) / n)
    return {
        "n_tests": len(tests),
        "kendall_tau": round(float(np.mean(taus)), 4) if taus else 0.0,
        "top1_accuracy": round(top1, 4),
        "top1_ci95": [round(max(top1 - half, 0), 4), round(min(top1 + half, 1), 4)],
        "random_top1": round(float(np.mean(rand_hits)), 4) if rand_hits else 0.0,
        "random_tau": 0.0,
    }


def plain_words(v: dict) -> str:
    if not v or not v.get("n_tests"):
        return ("The ad ranker has not been tested on real headline experiments yet, so treat "
                "its picks as a rough guide.")
    return (f"When tested on {v['n_tests']} real headline experiments, our ranking picked the winner "
            f"{v['top1_accuracy']:.0%} of the time; random guessing would pick it "
            f"{v['random_top1']:.0%} of the time.")


def write_report(result: dict, meta: dict) -> Path:
    out = reports_dir()
    out.mkdir(parents=True, exist_ok=True)
    data = {**result, **meta, "plain": plain_words(result)}
    (out / "validation.json").write_text(json.dumps(data, indent=2), encoding="utf-8")
    lo, hi = result["top1_ci95"]
    md = f"""# Creative ranker validation

*Generated {meta.get('date', date.today().isoformat())}. Backtest of the pairwise-LLM ranker used by the simulator (SPEC §4.2 C, §4.3).*

**In plain words:** {plain_words(result)}

| Measure | Ranker | Random guessing |
|---|---|---|
| Top-1 accuracy (picks the real winner) | {result['top1_accuracy']:.1%} (95% range {lo:.0%}-{hi:.0%}) | {result['random_top1']:.1%} |
| Kendall tau (agreement with the real click order, -1..1) | {result['kendall_tau']:.3f} | 0 |

- **Data:** {meta.get('dataset', 'Upworthy Research Archive')}, {result['n_tests']} sampled tests with 2-{MAX_HEADLINES} headlines and at least {MIN_IMPRESSIONS:,} impressions each. Real click rate = clicks / impressions.
- **Model:** {meta.get('model', '?')} ({meta.get('judge_rounds', 1)} judgement(s) per pair, random order)
- **Method:** each pair is judged with a plain question ("which gets more clicks from a general audience?"), no personas; wins become Bradley-Terry scores.

## How to read this
- The ranker only compares **headlines/copy**; it says nothing about images, offers or targeting.
- A small test count means a wide range. Treat an accuracy close to random as "no skill shown".
- The simulator keeps the ranker's effect on click rate **bounded** (x0.7 to x1.4), so a weak ranker cannot dominate a result.
- Reproduce: `uv run adteam validate-ranker --csv <packages.csv> --n {result['n_tests']} --preset {meta.get('preset', 'balanced')}`
"""
    (out / "validation.md").write_text(md, encoding="utf-8")
    return out / "validation.md"


def load_validation() -> dict | None:
    p = reports_dir() / "validation.json"
    try:
        return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None
    except (OSError, ValueError):
        return None


def run_validation(csv_path: Path, llm, *, n_tests: int, rounds: int, meta: dict, on_test=None) -> dict:
    tests = load_tests(csv_path, n_tests)
    if not tests:
        raise ValueError("No usable tests found in that file (need clickability_test_id, headline, "
                         "impressions, clicks columns).")
    result = score_tests(tests, lambda a, b: judge_pair(llm, "feed", a, b, agent="validate"),
                         rounds=rounds, on_test=on_test)
    write_report(result, {"date": date.today().isoformat(), "judge_rounds": rounds, **meta})
    return result
