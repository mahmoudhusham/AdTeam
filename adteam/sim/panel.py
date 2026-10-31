"""Audience panel (§4.2 D): synthetic personas write free-text reactions; Semantic Similarity Rating
turns each reaction into a 1-5 purchase-intent distribution. We never ask a model for a number.

The panel adjusts conversion rate (bounded) and gives the Analyst objections and example reactions.
It never touches CTR. The reactions are SIMULATED, not customer quotes.
"""

from __future__ import annotations

import numpy as np
from pydantic import BaseModel, Field

from adteam.llm.embed import Embedder
from adteam.llm.structured import structured_call

CVR_MULT_BOUNDS = (0.7, 1.3)
TEMPERATURE = 0.05  # softmax sharpness over cosine similarities

ANCHORS = [
    [  # 1 .. 5, set A
        "I would never buy this. It is not for me and I am not interested at all.",
        "I probably would not buy this. I am not convinced.",
        "I am unsure. Maybe, maybe not. I would need to think about it.",
        "I like this and would probably buy it.",
        "I love this and would definitely buy it right away.",
    ],
    [  # set B
        "No thanks, this does not appeal to me and I would ignore it.",
        "This is not very appealing and I doubt I would purchase it.",
        "It is okay, but nothing special. I could take it or leave it.",
        "This looks good. I would consider buying it.",
        "This is exactly what I want. I am ready to buy it now.",
    ],
]


class Reaction(BaseModel):
    reaction: str = Field(description="What this person says to a friend about the ad. 1-3 sentences, first person.")


SYSTEM = "You role-play one real consumer reacting honestly to an ad. Be candid, short and natural."


def build_personas(segments: list[dict], n: int) -> list[dict]:
    """``n`` personas spread over the research segments; each leans on a different motivation/barrier."""
    segments = segments or [{"name": "General audience", "description": "A typical online shopper.",
                             "motivations": ["good value"], "barriers": ["not sure it is worth it"]}]
    out = []
    for i in range(max(n, 1)):
        s = segments[i % len(segments)]
        k = i // len(segments)
        mot, bar = s.get("motivations") or ["value"], s.get("barriers") or ["price"]
        out.append({
            "segment": s["name"],
            "profile": f"{s.get('description', '')} Cares about: {mot[k % len(mot)]}. "
                       f"Hesitant because: {bar[(k + i) % len(bar)]}.",
        })
    return out


def ssr(reaction_vecs: np.ndarray, anchor_vecs: np.ndarray, temp: float = TEMPERATURE) -> np.ndarray:
    """Per reaction, a probability over the 5 scale points. ``anchor_vecs``: (sets, 5, dim)."""

    def unit(x):
        return x / np.maximum(np.linalg.norm(x, axis=-1, keepdims=True), 1e-9)

    sims = np.einsum("nd,skd->nsk", unit(reaction_vecs), unit(anchor_vecs))  # (n, sets, 5)
    probs = []
    for s in range(sims.shape[1]):
        z = sims[:, s, :]
        z = (z - z.min(axis=1, keepdims=True)) / temp  # min-shift as in the SSR paper
        e = np.exp(z - z.max(axis=1, keepdims=True))
        probs.append(e / e.sum(axis=1, keepdims=True))
    return np.mean(probs, axis=0)


def intent_to_cvr_mult(mean_intent: float) -> float:
    return float(np.clip(1.0 + 0.15 * (mean_intent - 3.0), *CVR_MULT_BOUNDS))


def run_panel(ctx, segments: list[dict], creative: str, embedder: Embedder) -> dict:
    llm = ctx.llm("worker")
    personas = build_personas(segments, ctx.preset_obj.personas)
    for i, p in enumerate(personas):
        ctx.say("simulator", "working", f"Audience panel: persona {i + 1} of {len(personas)} reacts to the ad")
        r = structured_call(
            llm, Reaction, system=SYSTEM, agent="panel",
            user=f"You are: {p['profile']}\n\nYou see this ad:\n{creative}\n\nWhat do you say about it?",
            context={"persona_index": i, "profile": p["profile"], "creative": creative},
            raw_dir=ctx.campaign_dir / "_raw",
        )
        p["reaction"] = r.reaction.strip()
    flat = [a for s in ANCHORS for a in s]
    vecs = embedder.embed([p["reaction"] for p in personas] + flat)
    rv, av = vecs[: len(personas)], vecs[len(personas):].reshape(len(ANCHORS), 5, -1)
    probs = ssr(rv, av)
    scale = np.arange(1, 6)
    for p, pr in zip(personas, probs, strict=True):
        p["intent_dist"] = pr.round(4).tolist()
        p["intent"] = round(float(pr @ scale), 3)
    mean_intent = float(np.mean([p["intent"] for p in personas]))
    by_intent = sorted(personas, key=lambda p: p["intent"])
    return {
        "creative": creative,
        "embedder": embedder.name,
        "personas": personas,
        "intent_distribution": probs.mean(axis=0).round(4).tolist(),
        "mean_intent": round(mean_intent, 3),
        "cvr_mult": round(intent_to_cvr_mult(mean_intent), 4),
        "objections": [{"segment": p["segment"], "reaction": p["reaction"]} for p in by_intent[:2]],
        "likes": [{"segment": p["segment"], "reaction": p["reaction"]} for p in by_intent[::-1][:2]],
        "note": "Simulated persona reactions, not real customers or testimonials.",
    }
