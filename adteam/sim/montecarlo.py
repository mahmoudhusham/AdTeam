"""Delivery model + Monte Carlo (§4.2 B and G). Pure numpy; no LLM calls.

Per channel and per draw:
  impressions = spend / CPM x 1000 (capped by audience x frequency cap), paced per day;
                CPM follows the seasonality curve of the flight dates
  reach       = N (1 - exp(-impressions / N))   over an addressable audience N
  frequency   = impressions / reach
  CTR decays with frequency: ctr x exp(-fatigue x max(freq - 1, 0))
  clicks = impressions x CTR, conversions = clicks x CVR
Samples are drawn once and reused, so what-if changes re-run in milliseconds.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta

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
    ctr_mult: float = 1.0  # creative-quality multiplier from the ranker (bounded)
    cvr_mult: float = 1.0  # audience-panel multiplier (bounded)
    daily_budget: np.ndarray | None = None  # (days,) overrides the even pacing (mid-flight optimization)
    daily_ctr_mult: np.ndarray | None = None  # (days,) extra CTR multiplier (creative rotation)


@dataclass
class SimInput:
    channels: list[Channel]
    days: int = 30
    price: float | None = None
    country: str = ""
    countries: list[str] = field(default_factory=list)  # all target markets (CPM is blended)
    draws: int = 2000
    seed: int = 7
    start: str = ""  # flight start, ISO date; drives seasonality
    season: np.ndarray | None = None  # (days,) CPM multiplier per flight day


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
    region = priors.region_blend(inp.countries or [inp.country])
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
    region = priors.region_blend(inp.countries or [inp.country])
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
    daily_spend: np.ndarray
    audience: np.ndarray  # addressable audience per draw (for the cross-platform reach overlap)


@dataclass
class SimResult:
    channels: list[ChannelResult]
    days: int
    price: float | None
    meta: dict = field(default_factory=dict)

    def total(self, attr: str) -> np.ndarray:
        if attr == "reach":
            return self.total_reach()
        return np.sum([getattr(c, attr) for c in self.channels], axis=0)

    def total_reach(self) -> np.ndarray:
        """Unique people reached across platforms, assuming platform audiences overlap at random
        inside the biggest addressable audience (so two platforms never double-count everyone)."""
        n_all = np.max([c.audience for c in self.channels], axis=0)
        miss = np.prod([1.0 - np.clip(c.reach / n_all, 0.0, 1.0) for c in self.channels], axis=0)
        return n_all * (1.0 - miss)


def season_vector(priors: Priors, start: str, days: int, countries: list[str]) -> np.ndarray:
    """CPM multiplier for each flight day (the biggest matching seasonal event wins)."""
    out = np.ones(days)
    try:
        d0 = date.fromisoformat(start)
    except ValueError:
        return out
    keys = {priors.region_key(c) for c in countries if c}
    for ev in priors.seasonality:
        if ev.get("regions") and not keys & set(ev["regions"]):
            continue
        for i in range(days):
            day = d0 + timedelta(days=i)
            a, b = str(ev["start"]), str(ev["end"])
            hit = a <= day.isoformat() <= b if len(a) > 5 else a <= day.strftime("%m-%d") <= b
            if hit:
                out[i] = max(out[i], float(ev["cpm"]))
    return out


def simulate(inp: SimInput, samples: Samples) -> SimResult:
    days = max(int(inp.days), 1)
    season = np.ones(days) if inp.season is None else np.asarray(inp.season, dtype=float)[:days]
    out: list[ChannelResult] = []
    for i, ch in enumerate(inp.channels):
        cpm_d = np.maximum(samples.cpm[i], 1e-6)[:, None] * season[None, :]
        n_aud = np.maximum(samples.audience[i], 1.0)
        budget_d = (np.full(days, max(float(ch.budget), 0.0) / days) if ch.daily_budget is None
                    else np.maximum(np.asarray(ch.daily_budget, dtype=float), 0.0))
        wanted = budget_d[None, :] / cpm_d * 1000.0
        max_imp = n_aud * ch.freq_cap_per_week * days / 7.0
        total = wanted.sum(axis=1)
        with np.errstate(divide="ignore", invalid="ignore"):
            scale = np.where(total > max_imp, max_imp / np.where(total > 0, total, 1.0), 1.0)
        daily = wanted * scale[:, None]
        imp = daily.sum(axis=1)
        daily_spend = daily * cpm_d / 1000.0
        cum = np.cumsum(daily, axis=1)
        reach_cum = n_aud[:, None] * (1.0 - np.exp(-cum / n_aud[:, None]))
        with np.errstate(divide="ignore", invalid="ignore"):
            freq = np.where(reach_cum > 0, cum / reach_cum, 0.0)
        ctr0 = np.clip(samples.ctr[i] * ch.ctr_mult, 0, 1)[:, None]
        if ch.daily_ctr_mult is not None:
            ctr0 = ctr0 * np.asarray(ch.daily_ctr_mult, dtype=float)[None, :days]
        ctr_t = np.clip(ctr0, 0, 1) * np.exp(-samples.fatigue[i][:, None] * np.maximum(freq - 1.0, 0.0))
        clicks_t = daily * ctr_t
        cvr = np.clip(samples.cvr[i] * ch.cvr_mult, 0, 1)[:, None]
        conv_t = clicks_t * cvr
        out.append(
            ChannelResult(
                platform=ch.platform,
                spend=daily_spend.sum(axis=1),
                impressions=imp,
                reach=reach_cum[:, -1],
                clicks=clicks_t.sum(axis=1),
                conversions=conv_t.sum(axis=1),
                daily_conversions=conv_t,
                daily_clicks=clicks_t,
                daily_spend=daily_spend,
                audience=n_aud,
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
        cpm = np.where(imp > 0, spend / imp * 1000.0, np.nan)
        cvr = np.where(clicks > 0, conv / clicks, np.nan)
    m = {
        "spend": pct(spend),
        "impressions": pct(imp),
        "reach": pct(reach),
        "frequency": pct(freq),
        "clicks": pct(clicks),
        "ctr": pct(ctr),
        "cpm": pct(cpm[~np.isnan(cpm)]) if np.any(~np.isnan(cpm)) else None,
        "cvr": pct(cvr[~np.isnan(cvr)]) if np.any(~np.isnan(cvr)) else None,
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
