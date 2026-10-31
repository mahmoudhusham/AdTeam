"""Role handlers: what each role does when its agent runs.

A handler takes the run context, the agent covering the role and the graph
state, makes its LLM call(s), writes its deliverables and returns artifact
updates. Agents covering several roles simply run several handlers.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from adteam import outputs
from adteam.agents.factory import AgentSpec
from adteam.agents.schemas import (
    Analysis,
    Brief,
    Concepts,
    MediaPlan,
    Messaging,
    PlatformCopy,
    Research,
    Strategy,
)
from adteam.runtime import RunContext

Handler = Callable[[RunContext, AgentSpec, dict], dict[str, Any]]
PLATFORMS = ("meta", "tiktok", "youtube", "linkedin", "google_search", "x", "snapchat")


# --- digests: short text versions of earlier work, to keep prompts small ------


def d_brief(a: dict) -> str:
    b = a.get("brief") or {}
    if not b:
        return ""
    kpis = "; ".join(f"{k['name']} ({k['target']})" for k in b.get("kpis", []))
    return (
        f"BRIEF\nObjective: {b.get('objective')}\nAudience: {b.get('audience_summary')}\n"
        f"Key message: {b.get('key_message')}\nKPIs: {kpis}\nBudget: {b.get('budget_notes')}"
    )


def d_research(a: dict) -> str:
    r = a.get("research") or {}
    if not r:
        return ""
    segs = "\n".join(
        f"- {s['name']}: {s['description']} Motivations: {', '.join(s['motivations'])}. "
        f"Barriers: {', '.join(s['barriers'])}."
        for s in r.get("segments", [])
    )
    return f"RESEARCH\n{r.get('market_summary')}\nInsights: {'; '.join(r.get('audience_insights', []))}\nSegments:\n{segs}"


def d_messaging(a: dict) -> str:
    m = a.get("messaging") or {}
    if not m:
        return ""
    proofs = "; ".join(f"{p['claim']} ({p['source']})" for p in m.get("proof_points", []))
    return (
        f"MESSAGING\nPositioning: {m.get('positioning')}\nValue props: {'; '.join(m.get('value_props', []))}\n"
        f"Proof points: {proofs or 'none'}"
    )


def d_strategy(a: dict) -> str:
    s = a.get("strategy") or {}
    if not s:
        return ""
    return (
        f"STRATEGY\nInsight: {s.get('insight')}\nCreative platform: {s.get('creative_platform')}\n"
        f"Target segment: {s.get('target_segment')}"
    )


def d_concept(a: dict) -> str:
    c = a.get("concepts") or {}
    if not c:
        return ""
    chosen = c["concepts"][c.get("chosen_index", 0)]
    return (
        f"CHOSEN CONCEPT: {chosen['title']}\nIdea: {chosen['idea']}\nKey visual: {chosen['key_visual']}\n"
        f"Sample headline: {chosen['sample_headline']}\nTone: {chosen['tone']}"
    )


def rules(ctx: RunContext) -> str:
    p = ctx.product
    out = []
    if p.brand_voice:
        out.append(f"Brand voice: {p.brand_voice}.")
    if p.must_say:
        out.append("Must say: " + "; ".join(p.must_say) + ".")
    if p.must_not_say:
        out.append("Never say: " + "; ".join(p.must_not_say) + ".")
    return " ".join(out)


# --- handlers ----------------------------------------------------------------


def account_director(ctx: RunContext, agent: AgentSpec, state: dict) -> dict:
    missing = ctx.product.missing_fields()
    note = ""
    if missing:
        note = (
            "\nThese inputs are missing: " + ", ".join(missing) + ". Fill them with sensible "
            "assumptions and list each one in `assumptions`, starting with 'Assumed'."
        )
    brief = ctx.ask(
        agent,
        "account_director",
        Brief,
        f"Write the campaign brief for this product.\n\n{ctx.product.digest()}{note}",
        message="The Account Director is writing the campaign brief",
        context={"missing": missing},
    )
    outputs.write_brief(ctx.campaign_dir, brief)
    return {"brief": brief.model_dump()}


def researcher(ctx: RunContext, agent: AgentSpec, state: dict) -> dict:
    a = state["artifacts"]
    r = ctx.ask(
        agent,
        "researcher",
        Research,
        f"Research the market and audience. Give 2-3 segments.\n\n{ctx.product.digest()}\n\n{d_brief(a)}",
        message="The Planner is researching the market and the audience",
    )
    outputs.write_research(ctx.campaign_dir, r)
    return {"research": r.model_dump()}


def product_marketing(ctx: RunContext, agent: AgentSpec, state: dict) -> dict:
    a = state["artifacts"]
    m = ctx.ask(
        agent,
        "product_marketing",
        Messaging,
        "Write the positioning and messaging. Proof points must come from the product input; "
        f"otherwise set source to [NEEDS SOURCE]. {rules(ctx)}\n\n{ctx.product.digest()}\n\n"
        f"{d_brief(a)}\n\n{d_research(a)}",
        message="The Planner is writing positioning and key messages",
    )
    outputs.write_messaging(ctx.campaign_dir, m)
    return {"messaging": m.model_dump()}


def strategist(ctx: RunContext, agent: AgentSpec, state: dict) -> dict:
    a = state["artifacts"]
    s = ctx.ask(
        agent,
        "strategist",
        Strategy,
        "Write the strategy: one sharp insight, a creative platform, funnel objectives, a KPI "
        "tree and a 70/20/10 budget split (proven/emerging/experimental, shares sum to 1).\n\n"
        f"{d_brief(a)}\n\n{d_research(a)}\n\n{d_messaging(a)}",
        message="The Strategist is finding the core insight",
    )
    outputs.write_strategy(ctx.campaign_dir, s)
    return {"strategy": s.model_dump()}


def creative_director(ctx: RunContext, agent: AgentSpec, state: dict) -> dict:
    a = state["artifacts"]
    n = ctx.preset_obj.n_concepts
    redo = ((state.get("decisions") or {}).get("pick_concept") or {})
    feedback = ""
    if redo.get("another_round"):
        old = ", ".join(k["title"] for k in (a.get("concepts") or {}).get("concepts", []))
        feedback = (
            f"\n\nThe client rejected these concepts: {old}. Make new, different ones."
            + (f" Their note: {redo['feedback']}" if redo.get("feedback") else "")
        )
    c = ctx.ask(
        agent,
        "creative_director",
        Concepts,
        f"Create {n} distinct creative concepts (territories) for the strategy, then pick the "
        f"best one (chosen_index, 0-based) and say why. {rules(ctx)}\n\n{d_strategy(a)}\n\n"
        f"{d_messaging(a)}{feedback}",
        message=f"The Creative Director is developing {n} creative concepts",
        context={"n_concepts": n},
    )
    if c.chosen_index >= len(c.concepts):
        c.chosen_index = 0
    outputs.write_concepts(ctx.campaign_dir, c)
    return {"concepts": c.model_dump()}


def pick_platforms(ctx: RunContext, a: dict, n: int) -> list[str]:
    ranked: list[str] = []
    for s in (a.get("research") or {}).get("segments", []):
        for ch in s.get("best_channels", []):
            key = ch.lower().strip().replace(" ", "_")
            key = {"facebook": "meta", "instagram": "meta", "google": "google_search"}.get(key, key)
            if key in PLATFORMS and key not in ranked:
                ranked.append(key)
    b2b = any(k in ctx.product.category.lower() for k in ("b2b", "saas", "software"))
    for d in (("linkedin", "google_search", "meta") if b2b else ("meta", "tiktok", "youtube")):
        if d not in ranked:
            ranked.append(d)
    return ranked[:n]


def copywriter(ctx: RunContext, agent: AgentSpec, state: dict) -> dict:
    a = state["artifacts"]
    p = ctx.preset_obj
    platforms = pick_platforms(ctx, a, p.copy_platforms)
    copies = {}
    for plat in platforms:
        pc = ctx.ask(
            agent,
            "copywriter",
            PlatformCopy,
            f"Write {p.copy_variants} ad variants for {plat} (platform = {plat!r}). Open with a "
            f"hook that works in the first second. {rules(ctx)}\n\n{d_concept(a)}\n\n{d_messaging(a)}",
            message=f"The Copywriter is writing {p.copy_variants} {plat.replace('_', ' ')} ads",
            context={"platform": plat, "n_variants": p.copy_variants},
        )
        pc.platform = plat  # type: ignore[assignment]
        outputs.write_copy(ctx.campaign_dir, pc)
        copies[plat] = pc.model_dump()
    return {"copy": copies}


def media_planner(ctx: RunContext, agent: AgentSpec, state: dict) -> dict:
    a = state["artifacts"]
    # Only plan platforms that have ads written for them; budget with no creative is wasted.
    extra = list((a.get("copy") or {}).keys()) or pick_platforms(ctx, a, 2)
    pr = ctx.product
    mp = ctx.ask(
        agent,
        "media_planner",
        MediaPlan,
        f"Write the media plan. Use these platforms: {', '.join(extra)}. Budget shares must "
        f"sum to 1. Give a reason, targeting and a weekly frequency cap per line.\n"
        f"Budget {pr.budget.amount:g} {pr.budget.currency}, flight {pr.flight.start} to {pr.flight.end}.\n\n"
        f"{d_brief(a)}\n\n{d_strategy(a)}",
        message="The Media Planner is splitting the budget across channels",
        context={"platforms": extra},
    )
    mp.lines = [line for line in mp.lines if line.platform in extra] or mp.lines
    mp = normalize_media_plan(mp)
    outputs.write_media_plan(ctx.campaign_dir, mp, pr)
    return {"media_plan": mp.model_dump()}


def normalize_media_plan(mp: MediaPlan) -> MediaPlan:
    total = sum(line.budget_share for line in mp.lines)
    if total <= 0:
        for line in mp.lines:
            line.budget_share = 1 / len(mp.lines)
    elif abs(total - 1) > 1e-6:
        for line in mp.lines:
            line.budget_share = line.budget_share / total
    return mp


def analyst(ctx: RunContext, agent: AgentSpec, state: dict) -> dict:
    from adteam.sim.summary import plain_summary

    a = state["artifacts"]
    sim = a.get("simulation") or {}
    s = ctx.ask(
        agent,
        "analyst",
        Analysis,
        "Analyse the SIMULATED results below. They are estimates under assumptions, not a "
        "forecast; always give ranges. New lessons are hypotheses only.\n\n"
        f"{plain_summary(sim, ctx.product)}\n\n{d_strategy(a)}\n\n{d_concept(a)}",
        message="The Analyst is reading the simulated results",
        context={"headline_hint": _headline_hint(sim, ctx)},
    )
    # The headline is the honest numeric summary, computed - never left to a small model,
    # which may write a slogan or invent a number.
    hint = _headline_hint(sim, ctx)
    if hint:
        s.headline = hint
    outputs.write_analysis(ctx.campaign_dir, s)
    return {"analysis": s.model_dump()}


def _headline_hint(sim: dict, ctx: RunContext) -> str | None:
    t = (sim.get("total") or {}).get("conversions")
    if not t:
        return None
    return (
        f"{ctx.product.name} is likely to win about {t['p50']:,.0f} customers "
        f"(could be {t['p10']:,.0f}-{t['p90']:,.0f}) - simulated."
    )


HANDLERS: dict[str, Handler] = {
    "account_director": account_director,
    "researcher": researcher,
    "product_marketing": product_marketing,
    "strategist": strategist,
    "creative_director": creative_director,
    "copywriter": copywriter,
    "media_planner": media_planner,
    "analyst": analyst,
}
