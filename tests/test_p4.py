"""P4 simulator v2: ranker, panel, creators, organic tail, seasonality, optimization, what-if, MLflow."""

import time

import numpy as np
import pytest

from adteam.llm.embed import FakeEmbedder
from adteam.sim import earned, panel, ranker
from adteam.sim.montecarlo import Channel, SimInput, draw_samples, season_vector, simulate
from adteam.sim.optimize import decide, optimize
from adteam.sim.priors import load_priors
from adteam.sim.step import build_input, compute
from adteam.sim.validate import load_tests, plain_words, score_tests


@pytest.fixture(scope="module")
def priors():
    return load_priors()


# --- ranker ---------------------------------------------------------------------


def test_bradley_terry_orders_by_wins_and_stays_bounded():
    wins = np.array([[0, 5, 6], [1, 0, 4], [0, 2, 0]], dtype=float)  # 0 beats 1 beats 2
    theta = ranker.bradley_terry(wins)
    assert theta[0] > theta[1] > theta[2]
    assert abs(theta.mean()) < 1e-6
    m = ranker.multipliers(np.array([50.0, -50.0]))
    assert m.max() == ranker.CTR_MULT_BOUNDS[1] and m.min() == ranker.CTR_MULT_BOUNDS[0]


def test_rank_texts_recovers_a_consistent_judge():
    texts = ["weak", "okay", "strong"]
    strength = {t: i for i, t in enumerate(texts)}

    def judge(a, b):
        return "A" if strength[a] > strength[b] else "B"

    res = ranker.rank_texts(texts, judge, rounds=2, seed=3)
    assert res["order"] == [2, 1, 0]
    assert res["calls"] == 6
    assert res["multipliers"][2] > 1 > res["multipliers"][0]


# --- panel (SSR) ------------------------------------------------------------------


def test_ssr_gives_distributions_and_separates_positive_from_negative():
    emb = FakeEmbedder()
    flat = [a for s in panel.ANCHORS for a in s]
    reactions = ["I love this and would definitely buy it right away.",
                 "I would never buy this, not interested at all."]
    v = emb.embed(reactions + flat)
    p = panel.ssr(v[:2], v[2:].reshape(2, 5, -1))
    assert p.shape == (2, 5) and np.allclose(p.sum(axis=1), 1)
    scale = np.arange(1, 6)
    assert p[0] @ scale > p[1] @ scale


def test_intent_multiplier_is_bounded():
    assert panel.intent_to_cvr_mult(5.0) <= panel.CVR_MULT_BOUNDS[1]
    assert panel.intent_to_cvr_mult(1.0) >= panel.CVR_MULT_BOUNDS[0]
    assert panel.intent_to_cvr_mult(3.0) == pytest.approx(1.0)


def test_panel_never_changes_ctr(glowbrew):
    plan = {"lines": [{"platform": "meta", "budget_share": 1.0, "objective": "launch"}]}
    a = build_input(glowbrew, plan, cvr_mult=1.3)
    assert a.channels[0].ctr_mult == 1.0 and a.channels[0].cvr_mult == 1.3


# --- seasonality, creators, organic ---------------------------------------------------


def test_season_vector_flags_black_friday_and_regions(priors):
    v = season_vector(priors, "2026-11-20", 20, ["US"])
    assert v[0] == 1.3 and v.max() == 1.6 and 1.6 in v[3:12]
    assert season_vector(priors, "2027-02-10", 5, ["US"]).max() == 1.0  # Ramadan is MENA only
    assert season_vector(priors, "2027-02-10", 5, ["SA"]).max() == 1.25
    assert season_vector(priors, "", 5, ["US"]).max() == 1.0


def test_seasonal_cpm_cuts_impressions(priors):
    base = SimInput([Channel("meta", 5000, freq_cap_per_week=50)], days=30)
    s = draw_samples(priors, base)
    flat = simulate(base, s).total("impressions")
    peak = SimInput(base.channels, days=30, season=np.full(30, 1.6))
    assert np.all(simulate(peak, s).total("impressions") < flat)


def test_creators_use_tier_and_fee_parsing():
    assert earned.parse_fee("500-1,500 USD per post (estimate)", "micro") == 1000
    assert earned.parse_fee("", "mid") == earned.TIER_FEE["mid"]
    rng = np.random.default_rng(1)
    out = earned.simulate_creators(
        [{"kind": "creator", "tier": "micro", "fee_range": "500-1,500 USD"},
         {"kind": "media", "tier": "n/a"}], rng, 500)
    assert out["count"] == 1 and out["fees"] == 2000 and out["reach"].min() >= 0
    assert earned.simulate_creators([{"kind": "brand"}], rng, 10) is None


def test_organic_tail_is_heavy_and_never_deterministic():
    rng = np.random.default_rng(5)
    o = earned.simulate_organic(rng, 5000, 1.0)
    assert o["reach"].std() > 0
    assert np.percentile(o["reach"], 99) > 5 * np.median(o["reach"])
    strong = earned.simulate_organic(np.random.default_rng(5), 5000, 1.4)
    assert strong["reach"].mean() > o["reach"].mean()
    assert 0.6 <= earned.pr_strength(None, 0.1) <= 1.4


# --- optimization -----------------------------------------------------------------------


def _two_channel(priors):
    inp = SimInput([Channel("meta", 3000, freq_cap_per_week=50), Channel("linkedin", 3000, freq_cap_per_week=50)],
                   days=30, draws=1000, seed=3)
    return inp, draw_samples(priors, inp)


def test_decision_moves_budget_from_worst_to_best_and_only_with_a_real_gap(priors):
    inp, _ = _two_channel(priors)
    rows = [{"platform": "meta", "spend": 100, "conversions": 10, "cpa": 10.0},
            {"platform": "linkedin", "spend": 100, "conversions": 2, "cpa": 50.0}]
    d = decide(inp, rows, 15, {})
    assert d["move"]["from"] == "linkedin" and d["move"]["to"] == "meta"
    assert d["move"]["amount"] == pytest.approx(3000 * 0.5 * 0.25)
    rows[1]["cpa"] = 10.5
    assert decide(inp, rows, 15, {})["move"] is None


def test_optimization_keeps_total_spend_and_compares_on_same_draws(priors):
    inp, s = _two_channel(priors)
    out = optimize(inp, s, {"meta": 1.1})
    assert out["applied"]
    assert out["without"]["conversions"]["p50"] > 0 and out["with"]["conversions"]["p50"] > 0
    assert 0 <= out["better_in"] <= 1
    # moving money must not create money
    from adteam.sim.optimize import apply

    moved = simulate(apply(inp, out["decision"], {"meta": 1.1}), s)
    assert moved.total("spend").max() <= 6000 * 1.0001


def test_short_flight_skips_optimization(priors):
    inp = SimInput([Channel("meta", 100)], days=3)
    assert optimize(inp, draw_samples(priors, inp), {})["applied"] is False


def test_cross_platform_reach_is_not_double_counted(priors):
    inp, s = _two_channel(priors)
    r = simulate(inp, s)
    assert np.all(r.total("reach") <= sum(c.reach for c in r.channels) + 1e-6)
    assert np.all(r.total("reach") >= np.maximum(r.channels[0].reach, r.channels[1].reach) - 1e-6)


# --- compute / what-if / speed ----------------------------------------------------------------


@pytest.fixture
def plan():
    return {"lines": [
        {"platform": "meta", "budget_share": 0.5, "objective": "conversion", "frequency_cap_per_week": 3},
        {"platform": "tiktok", "budget_share": 0.3, "objective": "launch", "frequency_cap_per_week": 3},
        {"platform": "youtube", "budget_share": 0.2, "objective": "awareness", "frequency_cap_per_week": 3}]}


def test_compute_has_every_v2_block(glowbrew, plan):
    partners = [{"kind": "creator", "tier": "micro", "fee_range": "500-1,000 USD"}]
    out = compute(glowbrew, plan, partners=partners, pr_kit={"story_angle": "x", "media_targets": list("abc")})
    for k in ("total", "channels", "daily", "sensitivity", "optimization", "earned", "all_in", "creative", "meta"):
        assert k in out
    assert out["meta"]["version"] == 2 and out["earned"]["creators"]["count"] == 1
    assert out["all_in"]["conversions"]["p50"] >= out["total"]["conversions"]["p50"]
    assert out["creative"]["validation"]["plain"]


def test_whatif_budget_shift_is_instant_and_changes_results(glowbrew, plan):
    base = compute(glowbrew, plan)
    t0 = time.perf_counter()
    alt = compute(glowbrew, plan, shares={"meta": 0.9, "tiktok": 0.05, "youtube": 0.05}, budget=20000, days=45)
    assert time.perf_counter() - t0 < 1.0
    assert alt["meta"]["days"] == 45 and alt["meta"]["budget"] == 20000
    assert sum(alt["meta"]["shares"].values()) == pytest.approx(1.0, abs=1e-3)
    assert alt["total"]["spend"]["p50"] > base["total"]["spend"]["p50"]


def test_more_budget_means_more_conversions(glowbrew, plan):
    lo = compute(glowbrew, plan, budget=1000)["total"]["conversions"]["p50"]
    hi = compute(glowbrew, plan, budget=6000)["total"]["conversions"]["p50"]
    assert hi > lo


def test_ranking_and_panel_multipliers_flow_into_the_sim(glowbrew, plan):
    base = compute(glowbrew, plan)["total"]["conversions"]["p50"]
    better = compute(glowbrew, plan, ranking={"meta": {"ctr_mult": 1.3, "best_gain": 1.1}},
                     panel={"cvr_mult": 1.2})["total"]["conversions"]["p50"]
    assert better > base


def _run(ctx):
    import uuid

    from adteam.campaign import open_checkpointer, run_campaign

    return run_campaign(ctx, uuid.uuid4().hex, open_checkpointer(ctx.campaign_dir / "cp.db"))


# --- simulator step end to end (fake LLM) ----------------------------------------------------------


def test_pipeline_runs_ranker_and_panel_with_the_fake_llm(glowbrew, make_ctx):
    import json

    ctx = make_ctx(glowbrew)
    _run(ctx)

    sim = json.loads((ctx.campaign_dir / "simulation" / "results.json").read_text(encoding="utf-8"))
    rk = sim["creative"]["ranking"]
    assert rk and all(len(r["multipliers"]) >= 1 for r in rk.values())
    pn = sim["creative"]["panel"]
    assert pn and len(pn["personas"]) == ctx.preset_obj.personas
    assert all(abs(sum(p["intent_dist"]) - 1) < 1e-3 for p in pn["personas"])
    assert 0.7 <= pn["cvr_mult"] <= 1.3 and "not real customers" in pn["note"]
    assert (ctx.campaign_dir / "report.md").exists()


# --- validation harness ----------------------------------------------------------------------------


def _csv(tmp_path, rows):
    p = tmp_path / "up.csv"
    lines = ["clickability_test_id,headline,impressions,clicks"] + [",".join(map(str, r)) for r in rows]
    p.write_text("\n".join(lines), encoding="utf-8")
    return p


def test_load_tests_filters_and_scores(tmp_path):
    rows = []
    for t in range(6):
        rows += [(f"t{t}", "low ctr", 5000, 50), (f"t{t}", "high ctr", 5000, 150), (f"t{t}", "mid ctr", 5000, 100)]
    rows += [("tiny", "a", 10, 1), ("tiny", "b", 10, 2), ("solo", "only", 9000, 9)]
    tests = load_tests(_csv(tmp_path, rows), 10)
    assert len(tests) == 6 and all(len(t["headlines"]) == 3 for t in tests)

    def oracle(a, b):  # a perfect judge
        rank = {"low ctr": 0, "mid ctr": 1, "high ctr": 2}
        return "A" if rank[a] > rank[b] else "B"

    res = score_tests(tests, oracle)
    assert res["top1_accuracy"] == 1.0 and res["kendall_tau"] == pytest.approx(1.0)
    assert res["random_top1"] == pytest.approx(1 / 3, abs=1e-3)
    assert "picked the winner 100%" in plain_words(res)


def test_plain_words_without_a_validation_run():
    assert "not been tested" in plain_words(None)


# --- MLflow --------------------------------------------------------------------------------------------


def test_campaign_is_logged_to_mlflow(glowbrew, make_ctx, tmp_path):
    pytest.importorskip("mlflow")
    from mlflow.tracking import MlflowClient

    from adteam.experiments import EXPERIMENT, log_campaign, tracking_uri

    ctx = make_ctx(glowbrew)
    out = _run(ctx)  # fake runs skip MLflow on their own; log explicitly here
    app = tmp_path / "appdata"
    app.mkdir(exist_ok=True)
    rid = log_campaign(app, ctx.campaign_dir, glowbrew, out.artifacts, preset="speed", team="lean11",
                       mode="autopilot", llm_name="fake")
    client = MlflowClient(tracking_uri=tracking_uri(app))
    runs = client.search_runs([client.get_experiment_by_name(EXPERIMENT).experiment_id])
    assert [r.info.run_id for r in runs] == [rid]
    r = runs[0]
    assert r.data.params["product"] == glowbrew.name and r.data.tags["simulated"] == "true"
    assert "total_conversions_p50" in r.data.metrics
