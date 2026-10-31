"""Simulator graph step (v2): ranker + audience panel (LLM, once) -> Monte Carlo (numpy, instant).

``compute()`` is pure numpy over the stored multipliers, so the what-if sliders in the GUI can call
it again with a different budget split in well under a second, with no LLM involved.
"""

from __future__ import annotations

import hashlib
import time
from datetime import date

import numpy as np

from adteam import outputs
from adteam.product import Product
from adteam.sim import earned
from adteam.sim.montecarlo import (
    Channel,
    SimInput,
    draw_samples,
    pct,
    season_vector,
    sensitivity,
    simulate,
    summarize,
)
from adteam.sim.optimize import optimize
from adteam.sim.priors import Priors, load_priors
from adteam.sim.validate import load_validation, plain_words

DEFAULT_DAYS = 30


def flight_days(product: Product) -> int:
    try:
        d = (date.fromisoformat(product.flight.end) - date.fromisoformat(product.flight.start)).days + 1
        return max(1, min(d, 365))
    except ValueError:
        return DEFAULT_DAYS


def build_input(
    product: Product,
    media_plan: dict,
    draws: int = 2000,
    *,
    priors: Priors | None = None,
    ranking: dict | None = None,
    cvr_mult: float = 1.0,
    shares: dict[str, float] | None = None,
    budget: float | None = None,
    days: int | None = None,
) -> SimInput:
    """``shares`` / ``budget`` / ``days`` are the what-if overrides."""
    total = float(product.budget.amount if budget is None else budget)
    lines = media_plan.get("lines", [])
    sh = {line["platform"]: float(line["budget_share"]) for line in lines}
    if shares:
        sh.update({k: max(float(v), 0.0) for k, v in shares.items() if k in sh})
        s = sum(sh.values())
        sh = {k: (v / s if s > 0 else 1 / len(sh)) for k, v in sh.items()}
    ranking = ranking or {}
    chans = [
        Channel(
            platform=line["platform"],
            budget=total * sh[line["platform"]],
            objective=line.get("objective", product.objective),
            freq_cap_per_week=float(line.get("frequency_cap_per_week", 3)),
            ctr_mult=float((ranking.get(line["platform"]) or {}).get("ctr_mult", 1.0)),
            cvr_mult=cvr_mult,
        )
        for line in lines
    ]
    seed = int(hashlib.sha256(product.name.encode()).hexdigest()[:8], 16)
    countries = [m.country for m in product.target_markets if m.country]
    n_days = int(days) if days else flight_days(product)
    return SimInput(
        channels=chans,
        days=n_days,
        price=product.price.amount if product.price and product.price.amount > 0 else None,
        country=countries[0] if countries else "",
        countries=countries,
        draws=draws,
        seed=seed,
        start=product.flight.start,
        season=season_vector(priors, product.flight.start, n_days, countries) if priors else None,
    )


def _all_in(paid_conv, paid_spend, creators, organic, price) -> dict:
    conv = paid_conv + (creators["conversions"] if creators else 0) + organic["conversions"]
    spend = paid_spend + (creators["fees"] if creators else 0.0)
    with np.errstate(divide="ignore", invalid="ignore"):
        cpa = np.where(conv > 0, spend / conv, np.nan)
    out = {"conversions": pct(conv), "spend": pct(spend + np.zeros_like(conv)),
           "cpa": pct(cpa[~np.isnan(cpa)]) if np.any(~np.isnan(cpa)) else None}
    if price:
        out["roas"] = pct(np.where(spend > 0, conv * price / np.maximum(spend, 1e-9), 0.0))
    return {k: v for k, v in out.items() if v is not None}


def compute(
    product: Product,
    media_plan: dict,
    *,
    draws: int = 2000,
    ranking: dict | None = None,
    panel: dict | None = None,
    partners: list[dict] | None = None,
    pr_kit: dict | None = None,
    opt_day: int | None = None,
    **overrides,
) -> dict:
    priors = load_priors()
    cvr_mult = float((panel or {}).get("cvr_mult", 1.0))
    inp = build_input(product, media_plan, draws, priors=priors, ranking=ranking,
                      cvr_mult=cvr_mult, **overrides)
    t0 = time.perf_counter()
    samples = draw_samples(priors, inp)
    res = simulate(inp, samples)
    summary = summarize(res)
    sens = sensitivity(priors, inp)
    summary["sensitivity"] = sens
    summary["top_assumptions"] = [
        {"driver": s["driver"], "label": s["label"], "low": round(s["low"], 1), "high": round(s["high"], 1)}
        for s in sens[:3]
    ]

    gains = {p: float(r.get("best_gain", 1.0)) for p, r in (ranking or {}).items()}
    summary["optimization"] = optimize(inp, samples, gains, opt_day)

    rng = np.random.default_rng(inp.seed + 1)
    creators = earned.simulate_creators(partners or [], rng, inp.draws)
    creative_mult = float(np.mean([c.ctr_mult for c in inp.channels])) if inp.channels else 1.0
    strength = earned.pr_strength(pr_kit, creative_mult)
    organic = earned.simulate_organic(rng, inp.draws, strength)
    summary["earned"] = {
        "creators": ({"count": creators["count"], "fees": round(creators["fees"], 2),
                      "reach": pct(creators["reach"]), "conversions": pct(creators["conversions"])}
                     if creators else None),
        "organic": {"reach": pct(organic["reach"]), "conversions": pct(organic["conversions"]),
                    "breakout_chance": round(organic["breakout_chance"], 4), "strength": round(strength, 3),
                    "p99_reach": float(np.percentile(organic["reach"], 99))},
    }
    summary["all_in"] = _all_in(res.total("conversions"), res.total("spend"), creators, organic, inp.price)

    peak = float(np.max(inp.season)) if inp.season is not None and len(inp.season) else 1.0
    val = load_validation()
    summary["creative"] = {
        "ranking": {p: {k: v for k, v in r.items() if k != "texts"} | {"texts": r.get("texts", [])}
                    for p, r in (ranking or {}).items()},
        "panel": panel,
        "validation": {**{k: val[k] for k in ("n_tests", "top1_accuracy", "random_top1", "kendall_tau", "model")
                          if k in val}, "plain": plain_words(val)} if val else {"plain": plain_words(None)},
    }
    summary["meta"] = {
        "simulated": True,
        "version": 2,
        "draws": draws,
        "days": inp.days,
        "country": inp.country,
        "countries": inp.countries,
        "price": inp.price,
        "currency": product.budget.currency,
        "seconds": round(time.perf_counter() - t0, 3),
        "season_peak": round(peak, 2),
        "model": "sim v2: priors + seasonality + delivery + ad ranker + audience panel + creators + "
                 "organic tail + mid-flight optimization + Monte Carlo",
        "shares": {c.platform: round(c.budget / max(sum(x.budget for x in inp.channels), 1e-9), 4)
                   for c in inp.channels},
        "budget": round(sum(c.budget for c in inp.channels), 2),
        "assumptions_fixed": [
            "People seen on two platforms are counted once, assuming the platforms' audiences overlap at random.",
            "Budget is spent evenly every day of the flight, before any mid-flight change.",
            "Budget is treated as USD-equivalent for platform costs.",
            "Creator and press results are shown next to the paid results, never inside paid cost per sale.",
        ],
    }
    return summary


def _top_creative(copy: dict, ranking: dict, media_plan: dict) -> tuple[str, str] | None:
    """(platform, text) of the best-ranked ad on the biggest-budget platform that has copy."""
    plats = sorted((line for line in media_plan.get("lines", []) if copy.get(line["platform"])),
                   key=lambda line: -float(line["budget_share"]))
    if not plats:
        return None
    plat = plats[0]["platform"]
    variants = copy[plat].get("variants") or []
    if not variants:
        return None
    order = (ranking.get(plat) or {}).get("order") or list(range(len(variants)))
    v = variants[order[0]] if order and order[0] < len(variants) else variants[0]
    return plat, f"({plat.replace('_', ' ')}) {v.get('headline', '')}. {v.get('primary_text', '')} [{v.get('cta', '')}]"


def simulator_step(ctx, state) -> dict:
    from adteam.llm.embed import make_embedder
    from adteam.sim import panel as panel_mod
    from adteam.sim import ranker

    a = state["artifacts"]
    media_plan = a["media_plan"]
    copy = a.get("copy") or {}
    seed = int(hashlib.sha256(ctx.product.name.encode()).hexdigest()[:8], 16)

    ranking: dict = {}
    notes: list[str] = []
    ctx.say("simulator", "working", "Ranking the ads against each other (the AI compares them in pairs)")
    try:
        ranking = ranker.rank_campaign(ctx, copy, seed=seed)
    except Exception as e:  # noqa: BLE001 - a flaky small model must not sink the whole campaign
        notes.append(f"The ad ranking was skipped ({type(e).__name__}); all ads count as equal.")
        ctx.say("simulator", "working", notes[-1])

    panel = None
    top = _top_creative(copy, ranking, media_plan)
    if top:
        ctx.say("simulator", "working", "Asking a small simulated audience how they react to the lead ad")
        try:
            segs = (a.get("research") or {}).get("segments", [])
            panel = panel_mod.run_panel(ctx, segs, top[1], make_embedder(ctx.settings, ctx.backend))
        except Exception as e:  # noqa: BLE001
            notes.append(f"The audience panel was skipped ({type(e).__name__}); purchase intent counts as neutral.")
            ctx.say("simulator", "working", notes[-1])

    ctx.say("simulator", "working", f"Running {ctx.preset_obj.mc_draws:,} simulated launches of this plan")
    sim = compute(
        ctx.product, media_plan, draws=ctx.preset_obj.mc_draws, ranking=ranking, panel=panel,
        partners=(a.get("partners") or {}).get("partners"), pr_kit=a.get("pr_kit"),
    )
    sim["meta"]["notes"] = notes
    outputs.write_json(ctx.campaign_dir / "simulation" / "results.json", sim)
    return {"simulation": sim}


def run_simulation(product: Product, media_plan: dict, draws: int = 2000) -> dict:
    """Numbers only (no LLM): used by tests and quick checks."""
    return compute(product, media_plan, draws=draws)
