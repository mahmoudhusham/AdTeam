"""Mid-flight optimization (§4.2 H).

On a mid-flight day the Analyst sees the *interim* simulated results (the median of the first days,
never the future of each draw) and moves part of the remaining budget from the most expensive
channel to the cheapest, and rotates creative to the ranked best. The rest of the flight is then
simulated on the same random draws, so with vs. without differ only by the decision.
"""

from __future__ import annotations

from dataclasses import replace

import numpy as np

from adteam.sim.montecarlo import Samples, SimInput, SimResult, pct, simulate

SHIFT = 0.25  # share of the worst channel's remaining budget that moves
MIN_SPREAD = 0.15  # only act when the best channel is at least 15% cheaper per sale


def interim(res: SimResult, day: int) -> list[dict]:
    rows = []
    for c in res.channels:
        spend = float(np.median(c.daily_spend[:, :day].sum(axis=1)))
        conv = float(np.median(c.daily_conversions[:, :day].sum(axis=1)))
        rows.append({"platform": c.platform, "spend": spend, "conversions": conv,
                     "cpa": spend / conv if conv > 0 else None})
    return rows


def decide(inp: SimInput, rows: list[dict], day: int, gains: dict[str, float]) -> dict:
    """Pure decision rule over the interim numbers: what to move, what to rotate."""
    days = max(inp.days, 1)
    frac_left = (days - day) / days
    cpas = [r for r in rows if r["cpa"] is not None and r["spend"] > 0]
    move = None
    if len(cpas) >= 2:
        best = min(cpas, key=lambda r: r["cpa"])
        worst = max(cpas, key=lambda r: r["cpa"])
        if worst["cpa"] > best["cpa"] * (1 + MIN_SPREAD):
            ch = next(c for c in inp.channels if c.platform == worst["platform"])
            amount = ch.budget * frac_left * SHIFT
            move = {"from": worst["platform"], "to": best["platform"], "amount": round(amount, 2)}
    rotate = [p for p, g in gains.items() if g > 1.03]
    return {"day": day, "move": move, "rotate": rotate}


def apply(inp: SimInput, decision: dict, gains: dict[str, float]) -> SimInput:
    days = max(inp.days, 1)
    day = decision["day"]
    chans = []
    for ch in inp.channels:
        daily = np.full(days, ch.budget / days)
        mv = decision["move"]
        if mv and day < days:
            delta = mv["amount"] / (days - day)
            if ch.platform == mv["from"]:
                daily[day:] -= delta
            elif ch.platform == mv["to"]:
                daily[day:] += delta
        ctr = np.ones(days)
        if ch.platform in decision["rotate"]:
            ctr[day:] = gains.get(ch.platform, 1.0)
        chans.append(replace(ch, daily_budget=daily, daily_ctr_mult=ctr))
    return replace(inp, channels=chans)


def optimize(inp: SimInput, samples: Samples, gains: dict[str, float], day: int | None = None) -> dict:
    """Returns the decision, interim view, and both outcomes on the same draws."""
    days = max(inp.days, 1)
    day = int(day) if day else max(days // 2, 1)
    base = simulate(inp, samples)
    if days < 4 or day >= days:
        return {"applied": False, "reason": "The flight is too short to change anything mid-way."}
    rows = interim(base, day)
    decision = decide(inp, rows, day, gains)
    if not decision["move"] and not decision["rotate"]:
        return {"applied": False, "day": day, "interim": rows,
                "reason": "The channels look about equally efficient, so the plan stays as it is."}
    opt = simulate(apply(inp, decision, gains), samples)
    b, o = base.total("conversions"), opt.total("conversions")
    bs, os_ = base.total("spend"), opt.total("spend")
    with np.errstate(divide="ignore", invalid="ignore"):
        cpa_b = np.where(b > 0, bs / b, np.nan)
        cpa_o = np.where(o > 0, os_ / o, np.nan)
    return {
        "applied": True,
        "day": day,
        "interim": rows,
        "decision": decision,
        "without": {"conversions": pct(b), "cpa": pct(cpa_b[~np.isnan(cpa_b)]) if np.any(~np.isnan(cpa_b)) else None},
        "with": {"conversions": pct(o), "cpa": pct(cpa_o[~np.isnan(cpa_o)]) if np.any(~np.isnan(cpa_o)) else None},
        "uplift": pct(o - b),
        "uplift_pct": pct(np.where(b > 0, o / np.where(b > 0, b, 1) - 1, 0.0)),
        "better_in": float(np.mean(o >= b)),
    }
