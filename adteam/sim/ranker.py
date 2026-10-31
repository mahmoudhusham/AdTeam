"""Creative-quality ranker (§4.2 C): plain pairwise LLM comparisons -> Bradley-Terry -> bounded CTR multiplier.

No persona role-play: a 2026 sim-to-real study found a plain LLM ranker predicted real CTR order
better than a persona panel. Each pair is shown in a random order (deterministic per seed) to
reduce the model's bias towards "A".
"""

from __future__ import annotations

import itertools
import random
from collections.abc import Callable
from typing import Literal

import numpy as np
from pydantic import BaseModel

from adteam.llm.base import LLM
from adteam.llm.structured import structured_call

CTR_MULT_BOUNDS = (0.7, 1.4)
STRENGTH = 0.35  # how far one unit of Bradley-Terry score moves the CTR (in log space)


class Pick(BaseModel):
    winner: Literal["A", "B"]


SYSTEM = "You judge online ads. Answer with the JSON only."


def pair_prompt(platform: str, a: str, b: str) -> str:
    return (
        f"Two ads for {platform.replace('_', ' ')}. Which one gets more clicks from a general "
        "audience scrolling past?\n\n"
        f"A: {a}\n\nB: {b}\n\nAnswer A or B."
    )


def judge_pair(llm: LLM, platform: str, a: str, b: str, *, agent: str = "ranker", raw_dir=None) -> str:
    """'A' or 'B' (which text the model thinks gets more clicks)."""
    return structured_call(
        llm, Pick, system=SYSTEM, user=pair_prompt(platform, a, b), agent=agent,
        context={"platform": platform, "a": a, "b": b}, raw_dir=raw_dir,
    ).winner


def bradley_terry(wins: np.ndarray, iters: int = 200, prior: float = 0.5) -> np.ndarray:
    """Log-strengths (mean 0) from ``wins[i, j]`` = times i beat j. A small ridge (``prior`` wins
    each way) keeps scores finite when someone never loses."""
    n = wins.shape[0]
    w = wins + prior * (1 - np.eye(n))
    p = np.ones(n)
    for _ in range(iters):
        games = w + w.T
        denom = games / (p[:, None] + p[None, :] + np.eye(n))
        new = w.sum(axis=1) / np.maximum(denom.sum(axis=1), 1e-12)
        new /= np.exp(np.mean(np.log(new)))
        if np.max(np.abs(np.log(new) - np.log(p))) < 1e-9:
            p = new
            break
        p = new
    return np.log(p)


def multipliers(theta: np.ndarray, bounds: tuple[float, float] = CTR_MULT_BOUNDS) -> np.ndarray:
    return np.clip(np.exp(STRENGTH * theta), *bounds)


def rank_texts(
    texts: list[str],
    judge: Callable[[str, str], str],
    *,
    rounds: int = 1,
    seed: int = 0,
    max_pairs: int | None = None,
) -> dict:
    """Pairwise-compare ``texts`` with ``judge(a, b) -> 'A'|'B'``; returns scores and CTR multipliers."""
    n = len(texts)
    rng = random.Random(seed)
    wins = np.zeros((n, n))
    pairs = list(itertools.combinations(range(n), 2))
    if max_pairs is not None and len(pairs) > max_pairs:
        pairs = rng.sample(pairs, max_pairs)
    calls = 0
    for i, j in pairs:
        for r in range(max(rounds, 1)):
            first, second = (i, j) if (rng.random() < 0.5) != (r % 2 == 1) else (j, i)
            win = first if judge(texts[first], texts[second]) == "A" else second
            wins[win, second if win == first else first] += 1
            calls += 1
    theta = bradley_terry(wins)
    return {
        "scores": theta.round(4).tolist(),
        "multipliers": multipliers(theta).round(4).tolist(),
        "order": [int(i) for i in np.argsort(-theta)],
        "calls": calls,
    }


def variant_text(v: dict) -> str:
    return f"{v.get('headline', '')}. {v.get('primary_text', '')}".strip(". ")[:400]


def rank_campaign(ctx, copy: dict, *, seed: int) -> dict:
    """Rank the ad variants of every platform. Returns {platform: {...}} for the simulator."""
    llm = ctx.llm("strategic")
    rounds = ctx.preset_obj.ranker_rounds
    out: dict[str, dict] = {}
    for plat, pc in copy.items():
        variants = pc.get("variants") or []
        if len(variants) < 2:
            out[plat] = {"scores": [0.0] * len(variants), "multipliers": [1.0] * len(variants),
                         "order": list(range(len(variants))), "calls": 0, "ctr_mult": 1.0, "best_gain": 1.0}
            continue
        ctx.say("simulator", "working", f"Ranking the {plat.replace('_', ' ')} ads against each other")
        texts = [variant_text(v) for v in variants]
        res = rank_texts(
            texts,
            lambda a, b, plat=plat: judge_pair(llm, plat, a, b, raw_dir=ctx.campaign_dir / "_raw"),
            rounds=rounds,
            seed=seed + len(plat),
        )
        m = np.array(res["multipliers"])
        # The plan rotates all variants evenly (geometric mean); the best one alone is the upside.
        res["ctr_mult"] = float(np.exp(np.mean(np.log(m))))
        res["best_gain"] = float(m.max() / res["ctr_mult"])
        res["texts"] = texts
        out[plat] = res
    return out
