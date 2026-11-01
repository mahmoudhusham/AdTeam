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
    AssetReview,
    Brief,
    ComplianceReview,
    ConceptCritique,
    Concepts,
    Critique,
    EditDecisionList,
    LandingEmail,
    MediaPlan,
    Messaging,
    Partners,
    PlatformCopy,
    PRKit,
    Research,
    SocialCalendar,
    Storyboard,
    Strategy,
    TrackingSpec,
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


def learnings_note(ctx: RunContext) -> str:
    from adteam.learning.service import digest

    d = digest(ctx.learnings())
    return f"\n\n{d}" if d else ""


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
        f"{d_brief(a)}\n\n{d_research(a)}\n\n{d_messaging(a)}{learnings_note(ctx)}"
        f"{critic_feedback(state, 'critic_strategy')}",
        message="The Strategist is finding the core insight",
        context={"learnings": [x["ref"] for x in ctx.learnings()]},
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
        f"{d_messaging(a)}{learnings_note(ctx)}{feedback}{critic_feedback(state, 'critic_concepts')}",
        message=f"The Creative Director is developing {n} creative concepts",
        context={"n_concepts": n, "learnings": [x["ref"] for x in ctx.learnings()]},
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
    # Same platforms the Copywriter writes for (same rule), so no budget goes to a channel
    # without ads, even when the two run in parallel.
    extra = pick_platforms(ctx, a, ctx.preset_obj.copy_platforms)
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
        "Optionally propose up to 2 playbook edits (role, plain sentence, one-line rule) when a lesson "
        "clearly calls for one; otherwise leave playbook_proposals empty.\n\n"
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


# --- P3: review loops, the rest of the team ----------------------------------------


def critic_feedback(state: dict, gate: str) -> str:
    g = (state.get("gates") or {}).get(gate) or {}
    if not g.get("revise") or not g.get("feedback"):
        return ""
    return f"\n\nThe Critic asked for a revision. Fix these points:\n{g['feedback']}"


def critic_strategy(ctx: RunContext, agent: AgentSpec, state: dict) -> dict:
    a = state["artifacts"]
    rnd = ((state.get("gate_rounds") or {}).get("critic_strategy") or 0)
    c = ctx.ask(
        agent, "critic", Critique,
        "Review this strategy with your rubric (insight_truth, distinctiveness, scroll_stopping, "
        "brand_fit, feasibility; 1-5 each). Give a specific fix for any score under 4. "
        "Verdict 'pass' or 'revise'.\n\n"
        f"{d_strategy(a)}\n\n{d_messaging(a)}",
        message="The Critic is stress-testing the strategy",
        context={"round": rnd},
    )
    revise = not c.passes()
    feedback = "\n".join(f"- {s.criterion}: {s.fix}" for s in c.scores if s.fix)
    reviews = dict(a.get("reviews") or {})
    reviews.setdefault("strategy", []).append(c.model_dump())
    outputs.write_json(ctx.campaign_dir / "reviews" / "strategy_critique.json", reviews["strategy"])
    return {"reviews": reviews, "_gate": {"revise": revise, "feedback": feedback or c.summary}}


def critic_concepts(ctx: RunContext, agent: AgentSpec, state: dict) -> dict:
    a = state["artifacts"]
    concepts = (a.get("concepts") or {}).get("concepts", [])
    listing = "\n".join(f"{i}. {k['title']}: {k['idea']} (headline: {k['sample_headline']})"
                        for i, k in enumerate(concepts))
    c = ctx.ask(
        agent, "critic", ConceptCritique,
        "Critique each concept honestly: strengths, concerns and a 1-5 score. "
        f"concept_index is 0-based.\n\n{d_strategy(a)}\n\nCONCEPTS\n{listing}",
        message="The Critic is reviewing the concepts",
        context={"n_concepts": len(concepts)},
    )
    notes = [n.model_dump() for n in c.notes if n.concept_index < len(concepts)]
    outputs.write_json(ctx.campaign_dir / "reviews" / "concept_critique.json", notes)
    outputs.write_concepts(ctx.campaign_dir, Concepts.model_validate(a["concepts"]), notes)
    # Ask for new concepts only if even the best one is weak.
    best = max((n["score"] for n in notes), default=5)
    feedback = "\n".join(f"- {concepts[n['concept_index']]['title']}: {n['concerns']}" for n in notes)
    return {"concepts": {**a["concepts"], "critic_notes": notes},
            "_gate": {"revise": best < 3, "feedback": feedback}}


def copywriter_landing(ctx: RunContext, agent: AgentSpec, a: dict) -> dict:
    le = ctx.ask(
        agent, "copywriter", LandingEmail,
        f"Write landing page and launch email copy for the chosen concept. {rules(ctx)}\n\n"
        f"{d_concept(a)}\n\n{d_messaging(a)}",
        message="The Copywriter is writing the landing page and email",
    )
    outputs.write_json(ctx.campaign_dir / "creative" / "copy" / "landing_email.json", le.model_dump())
    return le.model_dump()


def copywriter_full(ctx: RunContext, agent: AgentSpec, state: dict) -> dict:
    out = copywriter(ctx, agent, state)
    out["landing_email"] = copywriter_landing(ctx, agent, state["artifacts"])
    return out


def copywriter_revise(ctx: RunContext, agent: AgentSpec, state: dict) -> dict:
    """Rewrite the copy the CD or Compliance flagged (a review-loop step)."""
    a = state["artifacts"]
    g = (state.get("gates") or {}).get(state.get("return_gate") or "", {})
    targets = g.get("platforms") or list((a.get("copy") or {}).keys())
    notes = g.get("feedback", "")
    copies = dict(a.get("copy") or {})
    p = ctx.preset_obj
    for plat in targets:
        if plat not in copies:
            continue
        old = copies[plat]
        prev = "\n".join(f"- {v['hook']} | {v['headline']} | {v['primary_text']}" for v in old["variants"])
        pc = ctx.ask(
            agent, "copywriter", PlatformCopy,
            f"Rewrite the {plat} ads (platform = {plat!r}) to fix these review notes:\n{notes}\n"
            f"Keep what works. {rules(ctx)}\n\nCURRENT ADS\n{prev}\n\n{d_concept(a)}",
            message=f"The Copywriter is revising the {plat.replace('_', ' ')} ads",
            context={"platform": plat, "n_variants": p.copy_variants},
        )
        pc.platform = plat  # type: ignore[assignment]
        outputs.write_copy(ctx.campaign_dir, pc)
        copies[plat] = pc.model_dump()
    return {"copy": copies}


def social_media(ctx: RunContext, agent: AgentSpec, state: dict) -> dict:
    a = state["artifacts"]
    plats = pick_platforms(ctx, a, ctx.preset_obj.copy_platforms)
    sc = ctx.ask(
        agent, "social_media", SocialCalendar,
        f"Plan {ctx.preset_obj.social_posts} organic social posts across the flight on "
        f"{', '.join(plats)}. Day 1 is the first day of the flight. {rules(ctx)}\n\n{d_concept(a)}",
        message="The Social lead is planning the posting calendar",
    )
    outputs.write_social_calendar(ctx.campaign_dir, sc, ctx.product)
    return {"social_calendar": sc.model_dump()}


def video_platform(ctx: RunContext, a: dict) -> str:
    plats = pick_platforms(ctx, a, ctx.preset_obj.copy_platforms)
    for pref in ("tiktok", "youtube", "snapchat", "meta"):  # vertical-video first
        if pref in plats:
            return pref
    return plats[0] if plats else "meta"


def art_director(ctx: RunContext, agent: AgentSpec, state: dict) -> dict:
    from adteam.compliance.rules import scrub_storyboard

    a = state["artifacts"]
    plat = video_platform(ctx, a)
    script = ((a.get("copy") or {}).get(plat) or {}).get("video_script", "")
    sb = ctx.ask(
        agent, "art_director", Storyboard,
        f"Create the visual system and a 15-30 second vertical video storyboard for {plat} "
        f"(platform = {plat!r}), 3-6 scenes, plus up to 3 still-image prompts. Show only generic, "
        f"unnamed people; never a real or famous person. {rules(ctx)}\n\n{d_concept(a)}\n"
        f"Script idea: {script or 'none yet'}",
        message="The Art Director is storyboarding the video",
        context={"platform": plat},
    )
    sb.platform = plat  # type: ignore[assignment]
    sb, removed = scrub_storyboard(sb, ctx.product)
    if removed:
        ctx.say(agent, "working", "The Art Director replaced real people's names with generic people")
    outputs.write_storyboard(ctx.campaign_dir, sb)
    return {"storyboard": sb.model_dump(), "storyboard_scrubbed": removed}


def video_producer_code(ctx: RunContext, state: dict, edl: dict | None = None) -> dict:
    """lean11: plain code that renders the storyboard into videos (§7 tier 0)."""
    from adteam.video.render import render_campaign

    a = state["artifacts"]
    sb = a.get("storyboard") or {}
    total = sum(s.get("duration_s", 0) for s in sb.get("scenes", []))
    plan = {"status": "planned", "platform": sb.get("platform"),
            "duration_s": total, "formats": list(ctx.settings.video.formats)}
    outputs.write_json(ctx.campaign_dir / "creative" / "video" / "render_plan.json", plan)
    who = ctx.team.agent_for("video_producer") or ctx.team.agent_for("art_director") or "video_producer"
    settings = ctx.settings
    if ctx.backend == "fake" and settings.video.quality == "standard":
        # demo / fake-team runs: one 720p video keeps the demo quick
        settings = settings.model_copy(update={"video": settings.video.model_copy(
            update={"quality": "draft", "formats": ["9:16"]})})
    video = render_campaign(settings, ctx.campaign_dir, ctx.product,
                            {**a, "edit_decisions": edl or a.get("edit_decisions")},
                            progress=lambda m: ctx.say(who, "working", m))
    if video.get("status") == "rendered":
        ctx.say(who, "working", f"The {round(video['duration_s'])}-second video is ready")
    elif video.get("status") in ("failed", "blocked"):
        ctx.say(who, "working", video["error"])
    return {"video_plan": plan, "video": video}


def video_producer(ctx: RunContext, agent: AgentSpec, state: dict) -> dict:
    """full17: an LLM edit decision list for the same renderer."""
    sb = state["artifacts"].get("storyboard") or {}
    scenes = "\n".join(f"{i}. {s['visual']} ({s['duration_s']}s)" for i, s in enumerate(sb.get("scenes", [])))
    edl = ctx.ask(
        agent, "video_producer", EditDecisionList,
        f"Write the edit decision list for this storyboard: pacing and transition per scene and "
        f"a music cue.\n\nSCENES\n{scenes}",
        message="The Video Producer is planning the edit",
    )
    outputs.write_json(ctx.campaign_dir / "creative" / "video" / "edit_decisions.json", edl.model_dump())
    out = video_producer_code(ctx, state, edl.model_dump())
    return {**out, "edit_decisions": edl.model_dump()}


def partnerships(ctx: RunContext, agent: AgentSpec, state: dict) -> dict:
    a = state["artifacts"]
    n = ctx.preset_obj.partners
    ps = ctx.ask(
        agent, "partnerships", Partners,
        f"Suggest {n} creators or partners. Without verified data, describe ARCHETYPES (tier, "
        "niche, follower range, country), not real names. Fee ranges are estimates. Every "
        "outreach draft is a draft that is never sent, and paid posts must be disclosed.\n\n"
        f"{ctx.product.digest()}\n\n{d_concept(a)}",
        message="Partnerships is shortlisting creators and partners",
    )
    from adteam.compliance.rules import mark_unverified

    plist = mark_unverified([p.model_dump() for p in ps.partners])
    outputs.write_partners(ctx.campaign_dir, plist)
    return {"partners": {"partners": plist, "rationale": ps.rationale}}


def pr(ctx: RunContext, agent: AgentSpec, state: dict) -> dict:
    a = state["artifacts"]
    kit = ctx.ask(
        agent, "pr", PRKit,
        "Write the PR kit: a newsworthy story angle, a headline and a short press release. "
        "Never invent quotes or numbers: write [NEEDS SOURCE] where a quote or figure belongs.\n\n"
        f"{ctx.product.digest()}\n\n{d_strategy(a)}",
        message="PR is writing the press kit",
    )
    outputs.write_pr_kit(ctx.campaign_dir, kit)
    return {"pr_kit": kit.model_dump()}


def cd_review(ctx: RunContext, agent: AgentSpec, state: dict) -> dict:
    a = state["artifacts"]
    copies = a.get("copy") or {}
    listing = "\n".join(
        f"{plat}: " + " / ".join(f"[{v['hook']} | {v['headline']}]" for v in pc["variants"])
        for plat, pc in copies.items()
    )
    sb = a.get("storyboard") or {}
    r = ctx.ask(
        agent, "creative_director", AssetReview,
        "Review every asset against the chosen concept and brand voice. Approve or give a note. "
        "List in revise_platforms only platforms whose copy truly needs a rewrite.\n\n"
        f"{d_concept(a)}\n\nCOPY\n{listing}\n\nSTORYBOARD: {sb.get('title', 'none')} - "
        f"{len(sb.get('scenes', []))} scenes",
        message="The Creative Director is reviewing every asset",
        context={"platforms": list(copies)},
    )
    revise = [p for p in r.revise_platforms if p in copies]
    feedback = "\n".join(f"- {n.asset}: {n.note}" for n in r.notes if not n.approved)
    outputs.write_json(ctx.campaign_dir / "reviews" / "asset_review.json", r.model_dump())
    return {"asset_review": r.model_dump(),
            "_gate": {"revise": bool(revise), "feedback": feedback, "platforms": revise}}


def marketing_ops_code(ctx: RunContext, state: dict) -> dict:
    from adteam.ops.tracking import build_tracking_plan

    plan = build_tracking_plan(ctx.product, state["artifacts"], spec=None)
    outputs.write_tracking(ctx.campaign_dir, plan)
    return {"tracking": {"rows": len(plan["rows"]), "campaign_name": plan["campaign_name"]}}


def marketing_ops(ctx: RunContext, agent: AgentSpec, state: dict) -> dict:
    from adteam.ops.tracking import build_tracking_plan

    spec = ctx.ask(
        agent, "marketing_ops", TrackingSpec,
        "Define the tracking plan: a campaign name, utm_source per platform, utm_medium and the "
        f"ad naming rule.\n\n{ctx.product.digest()}",
        message="Marketing ops is setting up tracking",
    )
    plan = build_tracking_plan(ctx.product, state["artifacts"], spec=spec)
    outputs.write_tracking(ctx.campaign_dir, plan)
    return {"tracking": {"rows": len(plan["rows"]), "campaign_name": plan["campaign_name"]}}


def compliance(ctx: RunContext, agent: AgentSpec, state: dict) -> dict:
    from adteam.compliance.rules import run_checks

    a = state["artifacts"]
    checks = run_checks(ctx.product, a)
    copies = a.get("copy") or {}
    sample = "\n".join(f"{plat}: " + " / ".join(v["primary_text"] for v in pc["variants"])
                       for plat, pc in copies.items())
    review = ctx.ask(
        agent, "compliance", ComplianceReview,
        "The automatic checks found the issues below. Now judge what code can't: misleading "
        "claims, unfair comparisons, missing disclosures, tone against the brand voice. Flag "
        "only real problems; 'block' only for things that must not ship.\n\n"
        f"Brand voice: {ctx.product.brand_voice or 'not given'}\n{rules(ctx)}\n"
        f"Regulated category: {'yes' if ctx.product.regulated else 'no'}\n\n"
        f"AUTOMATIC FINDINGS\n" + ("\n".join(f"- {c['check']}: {c['detail']}" for c in checks if c['status'] != 'pass') or "none")
        + f"\n\nAD COPY\n{sample}\n\nPRESS RELEASE\n{(a.get('pr_kit') or {}).get('press_release', '')[:800]}",
        message="Compliance is checking every claim and rule",
    )
    report = {"checks": checks, "review": review.model_dump()}
    outputs.write_compliance(ctx.campaign_dir, report, ctx.product)
    fixable = [c for c in checks if c["status"] == "block" and c.get("platform")]
    llm_block = [f for f in review.flags if f.severity == "block"]
    plats = sorted({c["platform"] for c in fixable})
    feedback = "\n".join([f"- {c['detail']} Fix: {c['fix']}" for c in fixable]
                         + [f"- {f.where}: {f.issue} Fix: {f.fix}" for f in llm_block])
    revise = bool(plats) or bool(llm_block)
    return {"compliance": report,
            "_gate": {"revise": revise, "feedback": feedback,
                      "platforms": plats or list(copies)}}


def retrospective(ctx: RunContext, agent: AgentSpec, state: dict) -> dict:
    """Record what the team applied or rejected, and what the simulation suggests testing next.

    Simulation can only ever produce hypotheses (anti-circularity, §5).
    """
    from adteam.learning.service import record_campaign

    lr = record_campaign(ctx, state["artifacts"])
    outputs.write_learnings_applied(ctx.campaign_dir, lr["applied"], lr["rejected"], lr["hypotheses"])
    return {"learnings": lr}


HANDLERS: dict[str, Handler] = {
    "account_director": account_director,
    "researcher": researcher,
    "product_marketing": product_marketing,
    "strategist": strategist,
    "critic:strategy": critic_strategy,
    "creative_director": creative_director,
    "critic:concepts": critic_concepts,
    "copywriter": copywriter_full,
    "copywriter:revise": copywriter_revise,
    "social_media": social_media,
    "art_director": art_director,
    "video_producer": video_producer,
    "media_planner": media_planner,
    "partnerships": partnerships,
    "pr": pr,
    "creative_director:review": cd_review,
    "marketing_ops": marketing_ops,
    "compliance": compliance,
    "analyst": analyst,
    "retrospective": retrospective,
}

# Roles that may run as plain code (team.yaml `code_roles`).
CODE_HANDLERS = {
    "video_producer": video_producer_code,
    "marketing_ops": marketing_ops_code,
}
