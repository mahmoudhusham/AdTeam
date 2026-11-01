"""Conjugate prior updates from imported real results (§5).

Everything is stored as *contributions* on top of the shipped benchmark prior, so importing the
same campaign twice replaces its contribution instead of counting it twice, and "reset" is just
deleting the file.

- Rates (CTR, CVR): Beta-Binomial. A campaign's clicks/impressions are one noisy sample of the
  platform-wide rate (ads, audiences and weeks differ), so a campaign counts for at most
  ``MAX_TRIALS`` trials: its successes and failures are scaled by ``weight = min(1, MAX/n)``.
  Bigger campaigns still count for more, up to that cap.
- CPM: lognormal with a fixed spread. The prior mean carries ``K0`` pseudo-observations; each
  campaign adds up to ``MAX_DAYS`` daily log-CPM observations.
"""

from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np
from scipy import stats

from adteam.config import get_settings

MAX_TRIALS = 2000.0  # effective Beta-Binomial trials one campaign can contribute
MAX_DAYS = 14  # effective daily CPM observations one campaign can contribute
K0 = 4.0  # pseudo-observations behind the prior CPM mean
MIN_IMPRESSIONS = 1000
MIN_CLICKS = 30
LEARNED_FILE = "priors_learned.json"


def learned_path(app_data_dir: Path | None = None) -> Path:
    return (app_data_dir or get_settings().app_data_dir) / LEARNED_FILE


def load_learned(app_data_dir: Path | None = None) -> dict:
    p = learned_path(app_data_dir)
    try:
        return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
    except (OSError, json.JSONDecodeError):
        return {}


def save_learned(data: dict, app_data_dir: Path | None = None) -> None:
    p = learned_path(app_data_dir)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(data, indent=2), encoding="utf-8")


def reset_learned(app_data_dir: Path | None = None) -> None:
    p = learned_path(app_data_dir)
    if p.exists():
        p.unlink()


def posterior(dist, contributions: list[dict]):
    """The prior ``dist`` (a benchmark Dist) updated with every contribution."""
    from adteam.sim.priors import Dist

    if not contributions:
        return dist
    if dist.kind == "beta":
        a = dist.a + sum(c["k"] for c in contributions)
        b = dist.b + sum(c["n"] - c["k"] for c in contributions)
        p10, p90 = float(stats.beta.ppf(0.1, a, b)), float(stats.beta.ppf(0.9, a, b))
        return Dist("beta", float(a), float(b), p10, p90)
    m = sum(c["m"] for c in contributions)
    mu = (K0 * dist.a + sum(c["sum_log"] for c in contributions)) / (K0 + m)
    z = float(stats.norm.ppf(0.9))
    return Dist("lognormal", float(mu), dist.b, float(math.exp(mu - dist.b * z)),
                float(math.exp(mu + dist.b * z)))


def apply_learned(platforms: dict, learned: dict) -> None:
    """Replace benchmark distributions in place with their learned posteriors."""
    for plat, metrics in learned.items():
        pp = platforms.get(plat)
        if pp is None:
            continue
        for metric, entry in metrics.items():
            if hasattr(pp, metric):
                setattr(pp, metric, posterior(getattr(pp, metric), entry.get("contributions", [])))


def update_from_real(campaign_id: str, aggregated: dict, product, *, db_path: Path | None = None,
                     app_data_dir: Path | None = None) -> list[dict]:
    """Fold one campaign's real results into the learned priors. Returns what changed.

    ``aggregated`` is :func:`adteam.learning.calibration.aggregate` output. Only call this with
    imported real numbers: it is the one and only writer of the learned priors.
    """
    from adteam.sim.montecarlo import season_vector
    from adteam.sim.priors import load_priors
    from adteam.storage import PriorUpdate, session

    base = load_priors(learned={})  # the benchmark file only
    learned = load_learned(app_data_dir)
    countries = [m.country for m in product.target_markets if m.country]
    region = base.region_blend(countries)
    changes: list[dict] = []
    for plat, row in aggregated.get("platforms", {}).items():
        if plat not in base.platforms:
            continue
        pp = base.platform(plat)
        adj = base.objective(product.objective)
        imp, clicks, conv = row["impressions"], row["clicks"], row["conversions"]
        todo: dict[str, dict] = {}
        if imp >= MIN_IMPRESSIONS and clicks <= imp:
            r = clicks / imp / max(adj["ctr"], 1e-9)  # back to the platform-level base rate
            w = min(1.0, MAX_TRIALS / imp)
            todo["ctr"] = {"n": imp * w, "k": min(r, 1.0) * imp * w, "raw_n": imp}
        if clicks >= MIN_CLICKS and conv <= clicks:
            r = conv / clicks / max(adj["cvr"], 1e-9)
            w = min(1.0, MAX_TRIALS / clicks)
            todo["cvr"] = {"n": clicks * w, "k": min(r, 1.0) * clicks * w, "raw_n": clicks}
        if imp >= MIN_IMPRESSIONS and row["spend"] > 0:
            season = 1.0
            if row.get("start"):
                season = float(np.mean(season_vector(base, row["start"], max(row.get("days", 1), 1),
                                                     countries)))
            norm = max(adj["cpm"] * region * season, 1e-9)
            daily = [x / norm for x in row.get("daily_cpm", []) if x > 0] or [row["spend"] / imp * 1000 / norm]
            m = min(len(daily), MAX_DAYS)
            mean_log = float(np.mean(np.log(daily)))
            todo["cpm"] = {"m": float(m), "sum_log": mean_log * m, "raw_n": imp}
        for metric, c in todo.items():
            entry = learned.setdefault(plat, {}).setdefault(metric, {"contributions": []})
            before = getattr(pp, metric)
            before_post = posterior(before, entry["contributions"])
            entry["contributions"] = [x for x in entry["contributions"] if x["campaign_id"] != campaign_id]
            entry["contributions"].append({"campaign_id": campaign_id, **{k: round(v, 6) for k, v in c.items()}})
            after = posterior(before, entry["contributions"])
            entry["p10"], entry["p90"] = round(after.p10, 6), round(after.p90, 6)
            changes.append({"platform": plat, "metric": metric, "n": c["raw_n"],
                            "before": {"p10": before_post.p10, "p90": before_post.p90},
                            "after": {"p10": after.p10, "p90": after.p90},
                            "benchmark": {"p10": before.p10, "p90": before.p90}})
    save_learned(learned, app_data_dir)
    if db_path is not None:
        with session(db_path) as s:
            for ch in changes:
                s.add(PriorUpdate(campaign_id=campaign_id, platform=ch["platform"], metric=ch["metric"],
                                  n=float(ch["n"]), weight=1.0, before_json=json.dumps(ch["before"]),
                                  after_json=json.dumps(ch["after"])))
            s.commit()
    return changes


def summary(app_data_dir: Path | None = None) -> list[dict]:
    """Learned priors as rows for the GUI: benchmark vs learned range per platform and metric."""
    from adteam.sim.priors import load_priors

    base = load_priors(learned={})
    out = []
    for plat, metrics in load_learned(app_data_dir).items():
        for metric, entry in metrics.items():
            if plat not in base.platforms or not entry.get("contributions"):
                continue
            b = getattr(base.platform(plat), metric)
            after = posterior(b, entry["contributions"])
            out.append({"platform": plat, "metric": metric, "campaigns": len(entry["contributions"]),
                        "benchmark": {"p10": b.p10, "p90": b.p90}, "learned": {"p10": after.p10, "p90": after.p90}})
    return out
