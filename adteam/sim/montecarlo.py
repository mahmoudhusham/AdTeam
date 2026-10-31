"""Delivery model + Monte Carlo (§4.2 B and G). Pure numpy; no LLM calls.

Per channel and per draw:
  impressions = spend / CPM x 1000 (capped by audience x frequency cap), paced evenly per day
  reach       = N (1 - exp(-impressions / N))   over an addressable audience N
  frequency   = impressions / reach
  CTR decays with frequency: ctr x exp(-fatigue x max(freq - 1, 0))
  clicks = impressions x CTR, conversions = clicks x CVR
Samples are drawn once and reused, so what-if changes re-run in milliseconds.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from adteam.sim.priors import Priors

DRIVERS = {
    "cpm": "Cost of reaching 1,000 people (CPM)",
    "ctr": "Share of people who click (CTR)",
    "cvr": "Share of clickers who buy or sign up (conversion rate)",
    "audience": "How many people the targeting can reach (audience size)",
    "fatigue": "How fast ads wear out when people see them repeatedly (ad fatigue)",
}


@dataclass
class Channel:
    platform: str
    budget: float
    objective: str = "launch"
    freq_cap_per_week: float = 3.0
    ctr_mult: float = 1.0  # creative-quality multiplier (P4); 1.0 in P1
    cvr_mult: float = 1.0  # audience-panel multiplier (P4); 1.0 in P1


@dataclass
class SimInput:
    channels: list[Channel]
    days: int = 30
    price: float | None = None
    country: str = ""
    draws: int = 2000
    seed: int = 7


@dataclass
class Samples:
    """Per channel: arrays of shape (draws,)."""

    cpm: list[np.ndarray]
    ctr: list[np.ndarray]
    cvr: list[np.ndarray]
    audience: list[np.ndarray]
    fatigue: list[np.ndarray]


def draw_samples(priors: Priors, inp: SimInput) -> Samples:
    rng = np.random.default_rng(inp.seed)
    n = inp.draws
    region = priors.region(inp.country)
    s = Samples([], [], [], [], [])
    for ch in inp.channels:
        pp = priors.platform(ch.platform)
        adj = priors.objective(ch.objective)
        s.cpm.append(pp.cpm.sample(rng, n, adj["cpm"] * region))
        s.ctr.append(pp.ctr.sample(rng, n, adj["ctr"]))
        s.cvr.append(pp.cvr.sample(rng, n, adj["cvr"]))
        s.audience.append(priors.audience.sample(rng, n))
        s.fatigue.append(pp.fatigue.sample(rng, n))
    return s


def quantile_samples(priors: Priors, inp: SimInput, q: dict[str, float] | None = None) -> Samples:
    """One deterministic 'draw' with every driver at a quantile (default the median)."""
    q = {d: 0.5 for d in DRIVERS} | (q or {})
    region = priors.region(inp.country)
    s = Samples([], [], [], [], [])
    for ch in inp.channels:
        pp = priors.platform(ch.platform)
        adj = priors.objective(ch.objective)
        s.cpm.append(np.array([pp.cpm.ppf(q["cpm"], adj["cpm"] * region)]))
        s.ctr.append(np.array([pp.ctr.ppf(q["ctr"], adj["ctr"])]))
        s.cvr.append(np.array([pp.cvr.ppf(q["cvr"], adj["cvr"])]))
        s.audience.append(np.array([priors.audience.ppf(q["audience"])]))
        s.fatigue.append(np.array([pp.fatigue.ppf(q["fatigue"])]))
    return s


@dataclass
class ChannelResult:
    platform: str
    spend: np.ndarray
    impressions: np.ndarray
    reach: np.ndarray
    clicks: np.ndarray
    conversions: np.ndarray
    daily_conversions: np.ndarray  # (draws, days)
    daily_clicks: np.ndarray


@dataclass
class SimResult:
    channels: list[ChannelResult]
    days: int
    price: float | None
    meta: dict = field(default_factory=dict)

    def total(self, attr: str) -> np.ndarray:
        return np.sum([getattr(c, attr) for c in self.channels], axis=0)


def simulate(inp: SimInput, samples: Samples) -> SimResult:
    days = max(int(inp.days), 1)
    out: list[ChannelResult] = []
    for i, ch in enumerate(inp.channels):
        cpm = np.maximum(samples.cpm[i], 1e-6)
        n_aud = np.maximum(samples.audience[i], 1.0)
        budget = max(float(ch.budget), 0.0)
        imp_wanted = budget / cpm * 1000.0
        max_imp = n_aud * ch.freq_cap_per_week * days / 7.0
        imp = np.minimum(imp_wanted, max_imp)
        spend = imp * cpm / 1000.0
        daily = np.repeat((imp / days)[:, None], days, axis=1)
        cum = np.cumsum(daily, axis=1)
        reach_cum = n_aud[:, None] * (1.0 - np.exp(-cum / n_aud[:, None]))
        with np.errstate(divide="ignore", invalid="ignore"):
            freq = np.where(reach_cum > 0, cum / reach_cum, 0.0)
        ctr0 = np.clip(samples.ctr[i] * ch.ctr_mult, 0, 1)[:, None]
        ctr_t = ctr0 * np.exp(-samples.fatigue[i][:, None] * np.maximum(freq - 1.0, 0.0))
        clicks_t = daily * ctr_t
        cvr = np.clip(samples.cvr[i] * ch.cvr_mult, 0, 1)[:, None]
        conv_t = clicks_t * cvr
        out.append(
            ChannelResult(
                platform=ch.platform,
                spend=spend,
                impressions=imp,
                reach=reach_cum[:, -1],
                clicks=clicks_t.sum(axis=1),
                conversions=conv_t.sum(axis=1),
                daily_conversions=conv_t,
                daily_clicks=clicks_t,
            )
        )
    return SimResult(out, days, inp.price)


def pct(x: np.ndarray) -> dict[str, float]:
    p10, p50, p90 = np.percentile(x, [10, 50, 90])
    return {"p10": float(p10), "p50": float(p50), "p90": float(p90)}


def _metrics(spend, imp, reach, clicks, conv, price) -> dict[str, dict[str, float]]:
    with np.errstate(divide="ignore", invalid="ignore"):
        freq = np.where(reach > 0, imp / reach, 0.0)
        cpa = np.where(conv > 0, spend / conv, np.nan)
        ctr = np.where(imp > 0, clicks / imp, 0.0)
    m = {
        "spend": pct(spend),
        "impressions": pct(imp),
        "reach": pct(reach),
        "frequency": pct(freq),
        "clicks": pct(clicks),
        "ctr": pct(ctr),
        "conversions": pct(conv),
        "cpa": pct(cpa[~np.isnan(cpa)]) if np.any(~np.isnan(cpa)) else None,
    }
    if price:
        with np.errstate(divide="ignore", invalid="ignore"):
            roas = np.where(spend > 0, conv * price / spend, 0.0)
        m["roas"] = pct(roas)
        m["revenue"] = pct(conv * price)
    return {k: v for k, v in m.items() if v is not None}


def summarize(res: SimResult) -> dict:
    channels = {
        c.platform: _metrics(c.spend, c.impressions, c.reach, c.clicks, c.conversions, res.price)
        for c in res.channels
    }
    total = _metrics(
        res.total("spend"), res.total("impressions"), res.total("reach"),
        res.total("clicks"), res.total("conversions"), res.price,
    )  # fmt: skip
    daily = np.sum([c.daily_conversions for c in res.channels], axis=0)
    daily_cum = np.cumsum(daily, axis=1)
    series = {
        "day": list(range(1, res.days + 1)),
        "conversions": {k: np.percentile(daily, q, axis=0).round(3).tolist()
                        for k, q in (("p10", 10), ("p50", 50), ("p90", 90))},
        "cumulative_conversions": {k: np.percentile(daily_cum, q, axis=0).round(2).tolist()
                                   for k, q in (("p10", 10), ("p50", 50), ("p90", 90))},
    }
    return {"total": total, "channels": channels, "daily": series}


def sensitivity(priors: Priors, inp: SimInput, metric: str = "conversions") -> list[dict]:
    """One-at-a-time: each driver at its P10 and P90 with the rest at the median."""
    base = float(simulate(inp, quantile_samples(priors, inp)).total(metric)[0])
    rows = []
    for d, label in DRIVERS.items():
        lo = float(simulate(inp, quantile_samples(priors, inp, {d: 0.1})).total(metric)[0])
        hi = float(simulate(inp, quantile_samples(priors, inp, {d: 0.9})).total(metric)[0])
        rows.append({"driver": d, "label": label, "low": lo, "high": hi, "base": base,
                     "swing": abs(hi - lo)})
    return sorted(rows, key=lambda r: r["swing"], reverse=True)
