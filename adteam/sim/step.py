"""Simulator graph step: media plan + product -> simulation/results.json."""

from __future__ import annotations

import hashlib
import time
from datetime import date

from adteam import outputs
from adteam.product import Product
from adteam.sim.montecarlo import (
    Channel,
    SimInput,
    draw_samples,
    sensitivity,
    simulate,
    summarize,
)
from adteam.sim.priors import load_priors

DEFAULT_DAYS = 30


def flight_days(product: Product) -> int:
    try:
        d = (date.fromisoformat(product.flight.end) - date.fromisoformat(product.flight.start)).days + 1
        return max(1, min(d, 365))
    except ValueError:
        return DEFAULT_DAYS


def build_input(product: Product, media_plan: dict, draws: int = 2000) -> SimInput:
    budget = product.budget.amount
    chans = [
        Channel(
            platform=line["platform"],
            budget=budget * float(line["budget_share"]),
            objective=line.get("objective", product.objective),
            freq_cap_per_week=float(line.get("frequency_cap_per_week", 3)),
        )
        for line in media_plan.get("lines", [])
    ]
    seed = int(hashlib.sha256(product.name.encode()).hexdigest()[:8], 16)
    country = product.target_markets[0].country if product.target_markets else ""
    return SimInput(
        channels=chans,
        days=flight_days(product),
        price=product.price.amount if product.price and product.price.amount > 0 else None,
        country=country,
        draws=draws,
        seed=seed,
    )


def run_simulation(product: Product, media_plan: dict, draws: int = 2000) -> dict:
    priors = load_priors()
    inp = build_input(product, media_plan, draws)
    t0 = time.perf_counter()
    res = simulate(inp, draw_samples(priors, inp))
    summary = summarize(res)
    sens = sensitivity(priors, inp)
    summary["sensitivity"] = sens
    summary["top_assumptions"] = [
        {"driver": s["driver"], "label": s["label"],
         "low": round(s["low"], 1), "high": round(s["high"], 1)}
        for s in sens[:3]
    ]
    summary["meta"] = {
        "simulated": True,
        "draws": draws,
        "days": inp.days,
        "country": inp.country,
        "price": inp.price,
        "currency": product.budget.currency,
        "seconds": round(time.perf_counter() - t0, 3),
        "model": "sim v1: priors + delivery + Monte Carlo (no creative or audience multipliers yet)",
        "assumptions_fixed": [
            "Reach is added up across platforms (people seen on two platforms count twice).",
            "Budget is spent evenly every day of the flight.",
            "Budget is treated as USD-equivalent for platform costs.",
        ],
    }
    return summary


def simulator_step(ctx, state) -> dict:
    ctx.say("simulator", "working", "Running 2,000 simulated launches of this plan")
    sim = run_simulation(ctx.product, state["artifacts"]["media_plan"], ctx.preset_obj.mc_draws)
    outputs.write_json(ctx.campaign_dir / "simulation" / "results.json", sim)
    return {"simulation": sim}
