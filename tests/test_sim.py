"""Simulator property tests (§4.3) and speed (§4.2 G)."""

import time

import numpy as np
import pytest

from adteam.sim.montecarlo import Channel, SimInput, draw_samples, sensitivity, simulate, summarize
from adteam.sim.priors import beta, load_priors, lognormal


@pytest.fixture(scope="module")
def priors():
    return load_priors()


def _inp(budget=5000.0, platform="meta", cap=3.0, days=30, **kw):
    return SimInput([Channel(platform, budget, freq_cap_per_week=cap)], days=days, **kw)


def test_fitted_distributions_hit_their_percentiles():
    d = beta(0.008, 0.02)
    assert d.ppf(0.1) == pytest.approx(0.008, rel=0.03)
    assert d.ppf(0.9) == pytest.approx(0.02, rel=0.03)
    ln = lognormal(5, 18)
    assert ln.ppf(0.1) == pytest.approx(5, rel=1e-6)
    assert ln.ppf(0.9) == pytest.approx(18, rel=1e-6)


def test_zero_budget_means_zero_paid_impressions(priors):
    inp = _inp(0.0)
    r = simulate(inp, draw_samples(priors, inp))
    assert r.total("impressions").max() == 0
    assert r.total("conversions").max() == 0


def test_doubling_budget_gives_less_than_double_reach(priors):
    a, b = _inp(5000, cap=50), _inp(10000, cap=50)
    ra = simulate(a, draw_samples(priors, a)).total("reach")
    rb = simulate(b, draw_samples(priors, b)).total("reach")
    assert np.all(rb >= ra)
    assert np.median(rb) < 2 * np.median(ra)


def test_higher_cpm_means_fewer_impressions(priors):
    inp = _inp(5000, cap=50)
    s = draw_samples(priors, inp)
    low = simulate(inp, s).total("impressions")
    s.cpm[0] = s.cpm[0] * 1.5
    high = simulate(inp, s).total("impressions")
    assert np.all(high < low)


def test_neutral_multipliers_stay_inside_benchmark_ranges(priors):
    inp = _inp(5000, cap=1000)
    s = draw_samples(priors, inp)
    s.fatigue[0][:] = 0.0  # all multipliers neutral
    r = simulate(inp, s)
    c = r.channels[0]
    cpm = c.spend / c.impressions * 1000
    ctr = c.clicks / c.impressions
    p = priors.platform("meta")
    region = priors.region("")
    assert p.cpm.p10 * region * 0.99 <= np.median(cpm) <= p.cpm.p90 * region * 1.01
    assert p.ctr.p10 <= np.median(ctr) <= p.ctr.p90


def test_monte_carlo_is_fast(priors):
    inp = SimInput([Channel(p, 2000) for p in ("meta", "tiktok", "youtube", "linkedin")], days=90)
    s = draw_samples(priors, inp)
    t0 = time.perf_counter()
    summarize(simulate(inp, s))
    sensitivity(priors, inp)
    assert time.perf_counter() - t0 < 1.0


def test_summary_has_ranges_and_series(priors):
    inp = _inp(5000, price=49)
    out = summarize(simulate(inp, draw_samples(priors, inp)))
    t = out["total"]
    assert t["conversions"]["p10"] <= t["conversions"]["p50"] <= t["conversions"]["p90"]
    assert "roas" in t
    assert len(out["daily"]["day"]) == 30


def test_sensitivity_ranks_drivers(priors):
    rows = sensitivity(priors, _inp(5000))
    assert len(rows) == 5
    assert rows[0]["swing"] >= rows[-1]["swing"]
