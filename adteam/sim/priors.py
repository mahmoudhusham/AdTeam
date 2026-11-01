"""Benchmark priors (§4.2 A): each metric is a distribution fitted to its P10/P90.

Costs are lognormal; rates are Beta. Beta parameters are found numerically so the
fitted distribution has (very nearly) the stated 10th and 90th percentiles.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

import numpy as np
import yaml
from scipy import optimize, stats

from adteam.config import project_root

Z90 = stats.norm.ppf(0.9)
RATE_METRICS = ("ctr", "cvr", "view_rate", "engagement_rate")


@dataclass(frozen=True)
class Dist:
    kind: str  # "lognormal" | "beta"
    a: float  # lognormal: mu    | beta: alpha
    b: float  # lognormal: sigma | beta: beta
    p10: float
    p90: float

    def sample(self, rng: np.random.Generator, n: int, scale: float = 1.0) -> np.ndarray:
        if self.kind == "lognormal":
            return rng.lognormal(self.a, self.b, n) * scale
        x = rng.beta(self.a, self.b, n) * scale
        return np.clip(x, 0.0, 1.0)

    def ppf(self, q: float, scale: float = 1.0) -> float:
        if self.kind == "lognormal":
            return float(np.exp(self.a + self.b * stats.norm.ppf(q)) * scale)
        return float(min(1.0, stats.beta.ppf(q, self.a, self.b) * scale))

    @property
    def median(self) -> float:
        return self.ppf(0.5)


def lognormal(p10: float, p90: float) -> Dist:
    lo, hi = np.log(p10), np.log(p90)
    return Dist("lognormal", (lo + hi) / 2, max((hi - lo) / (2 * Z90), 1e-6), p10, p90)


@lru_cache(maxsize=512)
def beta(p10: float, p90: float) -> Dist:
    if p90 <= 0:
        return Dist("beta", 1.0, 1e6, p10, p90)  # effectively zero
    p10 = max(p10, p90 * 1e-3)
    m0 = (p10 + p90) / 2
    v0 = ((p90 - p10) / (2 * Z90)) ** 2

    def loss(x):
        a, b = np.exp(x)
        return (stats.beta.ppf(0.1, a, b) - p10) ** 2 / p10**2 + (
            stats.beta.ppf(0.9, a, b) - p90
        ) ** 2 / p90**2

    k = max(m0 * (1 - m0) / v0 - 1, 2.0)  # method-of-moments start
    res = optimize.minimize(loss, np.log([m0 * k, (1 - m0) * k]), method="Nelder-Mead",
                            options={"xatol": 1e-6, "fatol": 1e-10, "maxiter": 2000})
    a, b = np.exp(res.x)
    return Dist("beta", float(a), float(b), p10, p90)


def fatigue(p10: float, p90: float) -> Dist:
    return lognormal(max(p10, 1e-4), max(p90, 2e-4))


@dataclass
class PlatformPriors:
    platform: str
    cpm: Dist
    ctr: Dist
    cvr: Dist
    view_rate: Dist
    engagement_rate: Dist
    fatigue: Dist
    sources: list[dict]


@dataclass
class Priors:
    platforms: dict[str, PlatformPriors]
    objective_adjust: dict[str, dict[str, float]]
    region_cpm: dict[str, float]
    audience: Dist
    seasonality: list[dict]
    raw: dict
    learned: dict = field(default_factory=dict)  # contributions from imported real results

    def platform(self, name: str) -> PlatformPriors:
        return self.platforms.get(name) or self.platforms["meta"]

    def objective(self, obj: str) -> dict[str, float]:
        return {"cpm": 1.0, "ctr": 1.0, "cvr": 1.0, **self.objective_adjust.get(obj, {})}

    def region_key(self, country: str) -> str:
        key = (country or "").strip().upper()
        aliases = {"UNITED STATES": "US", "USA": "US", "UNITED KINGDOM": "GB", "SAUDI ARABIA": "SA",
                   "UNITED ARAB EMIRATES": "AE", "UAE": "AE", "EGYPT": "EG", "GERMANY": "DE",
                   "FRANCE": "FR", "CANADA": "CA", "AUSTRALIA": "AU", "INDIA": "IN", "BRAZIL": "BR"}
        return aliases.get(key, key)

    def region(self, country: str) -> float:
        key = self.region_key(country)
        return float(self.region_cpm.get(key, self.region_cpm.get("default", 1.0)))

    def region_blend(self, countries: list[str]) -> float:
        """One CPM multiplier for a campaign that targets several countries (equal weights)."""
        cs = [c for c in countries if c] or [""]
        return float(np.mean([self.region(c) for c in cs]))


def benchmarks_path() -> Path:
    return project_root() / "data" / "benchmarks.yaml"


def load_priors(path: Path | None = None, *, learned: dict | None = None) -> Priors:
    """Benchmarks, plus (for the default file only) updates learned from imported real results.

    Simulations never write to the learned file (§5 anti-circularity); see ``learning/bayes.py``.
    """
    raw = yaml.safe_load((path or benchmarks_path()).read_text(encoding="utf-8"))
    if learned is None and path is None:
        from adteam.learning.bayes import load_learned

        learned = load_learned()
    learned = learned or {}
    plats = {}
    for name, p in raw["platforms"].items():
        plats[name] = PlatformPriors(
            platform=name,
            cpm=lognormal(p["cpm"]["p10"], p["cpm"]["p90"]),
            fatigue=fatigue(p["fatigue"]["p10"], p["fatigue"]["p90"]),
            sources=p.get("sources", []),
            **{m: beta(float(p[m]["p10"]), float(p[m]["p90"])) for m in RATE_METRICS},
        )
    if learned:
        from adteam.learning.bayes import apply_learned

        apply_learned(plats, learned)
    aud = raw["addressable_audience"]
    return Priors(
        platforms=plats,
        objective_adjust=raw.get("objective_adjust", {}),
        region_cpm=raw.get("region_cpm", {}),
        audience=lognormal(aud["p10"], aud["p90"]),
        seasonality=raw.get("seasonality", []),
        raw=raw,
        learned=learned,
    )
