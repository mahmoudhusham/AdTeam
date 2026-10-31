"""Earned reach: the influencer module (§4.2 E) and organic / PR / virality (§4.2 F).

Both are wide priors (verified: false). They are reported next to the paid results, never mixed
into the paid CPA, and the all-in view says plainly that it includes creator fees.
"""

from __future__ import annotations

import re

import numpy as np

from adteam.sim.priors import beta, lognormal

# Followers per tier (P10-P90). Rough planning ranges, not sourced.
TIER_FOLLOWERS = {
    "nano": (1_000, 10_000), "micro": (10_000, 100_000), "mid": (100_000, 500_000),
    "macro": (500_000, 1_000_000), "mega": (1_000_000, 5_000_000), "n/a": (10_000, 100_000),
}
# Engagement-rate ranges by tier (spec: nano ~4-15%, micro ~2-10%, mid ~3-7%).
TIER_ENGAGEMENT = {
    "nano": (0.04, 0.15), "micro": (0.02, 0.10), "mid": (0.03, 0.07),
    "macro": (0.01, 0.05), "mega": (0.005, 0.03), "n/a": (0.01, 0.08),
}
TIER_FEE = {"nano": 150, "micro": 600, "mid": 3000, "macro": 8000, "mega": 25000, "n/a": 500}
# Share of followers that are fake or inactive: one 2026 study of 100K accounts found ~37% on average.
FAKE_SHARE = (0.15, 0.55)
POST_REACH_RATE = (0.05, 0.30)  # share of the real followers who see one post
CODE_RATE = (0.0005, 0.006)  # share of people reached who buy with the creator's tracked code
POSTS_PER_CREATOR = 2


def parse_fee(text: str, tier: str) -> float:
    """Mid-point of the first numbers in e.g. '500-1,500 USD per post (estimate)'; else a tier default."""
    nums = [float(n.replace(",", "")) for n in re.findall(r"\d[\d,]*(?:\.\d+)?", text or "")]
    nums = [n for n in nums if n > 0]
    if len(nums) >= 2:
        return (nums[0] + nums[1]) / 2
    if len(nums) == 1:
        return nums[0]
    return float(TIER_FEE.get(tier, 500))


def simulate_creators(partners: list[dict], rng: np.random.Generator, n: int,
                      posts: int = POSTS_PER_CREATOR) -> dict | None:
    """Per draw: followers x (1 - fake share) x reach rate x posts -> reached; conversions via code rate."""
    creators = [p for p in partners if p.get("kind") == "creator"]
    if not creators:
        return None
    reach = np.zeros(n)
    conv = np.zeros(n)
    eng = np.zeros(n)
    fees = 0.0
    for c in creators:
        tier = c.get("tier", "n/a")
        followers = lognormal(*TIER_FOLLOWERS.get(tier, TIER_FOLLOWERS["n/a"])).sample(rng, n)
        real = followers * (1.0 - beta(*FAKE_SHARE).sample(rng, n))
        r = real * beta(*POST_REACH_RATE).sample(rng, n) * posts
        reach += r
        eng += r * beta(*TIER_ENGAGEMENT.get(tier, TIER_ENGAGEMENT["n/a"])).sample(rng, n)
        conv += r * beta(*CODE_RATE).sample(rng, n)
        fees += parse_fee(c.get("fee_range", ""), tier) * posts
    return {"reach": reach, "engagements": eng, "conversions": conv, "fees": fees, "count": len(creators)}


def pr_strength(pr_kit: dict | None, creative_mult: float) -> float:
    """0.6-1.4: a clear angle, enough outlets and talking points, and strong creative raise it."""
    base = 0.7
    if pr_kit:
        base += 0.15 * bool(pr_kit.get("story_angle")) + 0.1 * (len(pr_kit.get("media_targets") or []) >= 3)
        base += 0.05 * (len(pr_kit.get("talking_points") or []) >= 3)
    return float(np.clip(base * creative_mult, 0.6, 1.4))


def simulate_organic(rng: np.random.Generator, n: int, strength: float) -> dict:
    """Heavy-tailed earned reach with a small chance of a breakout (Pareto tail). Never deterministic."""
    base = lognormal(5_000, 120_000).sample(rng, n) * strength
    breakout = rng.random(n) < 0.03 * strength
    tail = 1.0 + 4.0 * (rng.pareto(1.4, n))  # >= 1, heavy-tailed
    reach = np.minimum(base * np.where(breakout, tail * 5.0, 1.0), 50_000_000.0)
    conv = reach * beta(0.0002, 0.003).sample(rng, n)
    return {"reach": reach, "conversions": conv, "breakout_chance": 0.03 * strength}
