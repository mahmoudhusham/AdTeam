"""Deterministic fake LLM for tests, CI and GUI demos.

It returns schema-valid canned JSON built from the product in ``context``, so a
whole campaign runs end-to-end in seconds with no model installed. Set
``ADTEAM_FAKE_DELAY`` (seconds per call) to make the live view watchable.
"""

from __future__ import annotations

import json
import os
import time
from typing import Any

from adteam.llm.base import LLM


class FakeLLM(LLM):
    name = "fake"

    def __init__(self, usage=None, *, bad_replies: int = 0):
        """``bad_replies``: return invalid output this many times first (to test retries)."""
        super().__init__(usage)
        self.bad_replies = bad_replies
        self.delay = float(os.environ.get("ADTEAM_FAKE_DELAY", "0") or 0)

    def _generate(self, *, system, user, json_schema, schema_name, context, on_token):
        if self.bad_replies > 0:
            self.bad_replies -= 1
            text = '{"rationale": "incomplete'
        else:
            builder = BUILDERS.get(schema_name or "")
            data = builder(_ctx(context)) if builder else {"rationale": "n/a"}
            text = json.dumps(data, ensure_ascii=False)
        if on_token:
            step = max(1, len(text) // 12)
            for i in range(0, len(text), step):
                on_token(text[i : i + step])
                if self.delay:
                    time.sleep(self.delay / 12)
        elif self.delay:
            time.sleep(self.delay)
        return text, len(system + user) // 4, len(text) // 4


class _C:
    """Convenience accessors over the context dict."""

    def __init__(self, ctx: dict):
        self.ctx = ctx
        p = ctx.get("product") or {}
        self.p = p
        self.name = p.get("name") or "the product"
        self.one = p.get("one_liner") or f"{self.name}, made simple"
        self.cat = p.get("category") or "consumer product"
        self.obj = p.get("objective") or "launch"
        b = p.get("budget") or {}
        self.budget = b.get("amount") or 5000
        self.cur = b.get("currency") or "USD"
        markets = p.get("target_markets") or []
        self.country = (markets[0].get("country") if markets else "") or "the target market"
        self.b2b = any(k in self.cat.lower() for k in ("b2b", "saas", "software", "business"))
        self.must_say = p.get("must_say") or []

    def get(self, k, default=None):
        return self.ctx.get(k, default)


def _ctx(ctx: dict) -> _C:
    return _C(ctx)


def _place(country: str) -> str:
    """\"the US\", \"the UK\" but \"France\"."""
    return f"the {country}" if country.upper() in {"US", "UK", "USA", "UAE"} else country


def _brief(c: _C) -> dict:
    who = "operations managers at small and mid-sized businesses" if c.b2b else (
        "busy adults who care about quality but hate fuss"
    )
    assumptions = [f"Assumed {f.replace('_', ' ')} (not given in the input)."
                   for f in c.get("missing", [])]
    return {
        "objective": f"{c.obj.title()} {c.name} in {c.country} and build a base of first customers.",
        "audience_summary": f"Primary audience: {who} in {c.country}.",
        "key_message": c.one,
        "kpis": [
            {"name": "Reach", "target": "Grow awareness in the core segment", "why": "A launch needs people to know it exists."},
            {"name": "Click-through rate", "target": "At or above platform benchmark", "why": "Shows the message earns attention."},
            {"name": "Cost per acquisition", "target": "Below the price margin", "why": "Keeps the launch profitable."},
        ],
        "constraints": list(c.p.get("constraints") or []) + [f"Never say: {x}" for x in c.p.get("must_not_say") or []],
        "deliverables": ["Research and messaging", "Strategy", "Creative concept", "Platform ad copy", "Media plan", "Simulated results and analysis"],
        "budget_notes": f"Total {c.budget:,.0f} {c.cur}, split 70/20/10 across proven, emerging and experimental channels.",
        "timeline": "Brief and strategy first, then creative and media plan, then a simulated launch.",
        "assumptions": assumptions,
        "open_questions": ["Do you have customer reviews we may quote (with permission)?"],
        "rationale": f"The brief focuses on one clear audience and one message so every later step for {c.name} pulls in the same direction.",
    }


def _research(c: _C) -> dict:
    if c.b2b:
        segs = [
            {"name": "Stretched ops managers", "description": "Run schedules by spreadsheet and chat; want fewer last-minute gaps.", "size_hint": "large",
             "motivations": ["Save hours each week", "Fewer no-shows"], "barriers": ["Switching cost", "Team adoption"], "best_channels": ["linkedin", "google_search"]},
            {"name": "Owner-operators", "description": "Founders of 10-50 person shift businesses doing admin at night.", "size_hint": "medium",
             "motivations": ["Get evenings back", "Look professional"], "barriers": ["Price sensitivity"], "best_channels": ["meta", "youtube"]},
        ]
    else:
        segs = [
            {"name": "Quality-first routine builders", "description": "Want a better daily ritual without extra effort.", "size_hint": "large",
             "motivations": ["Better taste", "Save money vs. cafes"], "barriers": ["Unsure it is worth it", "Counter space"], "best_channels": ["meta", "tiktok"]},
            {"name": "Gift buyers", "description": "Looking for a useful, good-looking gift.", "size_hint": "medium",
             "motivations": ["Thoughtful gift", "Looks premium"], "barriers": ["Delivery timing"], "best_channels": ["meta", "youtube"]},
        ]
    return {
        "market_summary": f"{c.cat.title()} buyers in {c.country} compare options online and respond to clear, demonstrable benefits.",
        "audience_insights": [
            "People trust demonstrations more than claims.",
            "Short, honest videos outperform polished brand films on social feeds.",
            "Price objections fade when the cost is compared with the current habit.",
        ],
        "competitor_notes": [f"{x}: established alternative; differentiate on ease and honesty." for x in (c.p.get("competitors") or [])][:6],
        "trends": ["Creator-led demos", "Value-conscious buying"],
        "segments": segs,
        "sources_note": "General category knowledge from the AI model, not live web research. Verify before relying on it.",
        "rationale": "Two segments keep the plan focused: one large core segment for scale and one smaller one to test.",
    }


def _messaging(c: _C) -> dict:
    proofs = [{"claim": s, "source": "Product input (must say)"} for s in c.must_say][:3]
    proofs.append({"claim": "Customers save time every week", "source": "[NEEDS SOURCE]"})
    return {
        "positioning": f"For people who want {c.cat} without the hassle, {c.name} is {c.one.lower()}.",
        "value_props": ["Easy from day one", "Clear value for money", "Made to fit real routines"],
        "proof_points": proofs,
        "objections": [
            {"objection": "Is it worth the price?", "response": "Compare it with what you spend today; the difference adds up fast."},
            {"objection": "Will I actually use it?", "response": "It is designed to take less effort than what you do now."},
        ],
        "tagline_options": [c.one, f"{c.name}. Less hassle, more of what matters."],
        "rationale": "Messaging leads with ease because effort is the biggest barrier in both segments.",
    }


def _fake_learnings(c: _C) -> dict:
    """Cite the retrieved learnings: the first is used, the others are left out with a reason."""
    refs = c.get("learnings") or []
    return {
        "learnings_applied": [f"{r}: Used because it fits this audience and goal." for r in refs[:1]],
        "learnings_rejected": [f"{r}: Left out because it does not fit this product." for r in refs[1:]],
    }


def _strategy(c: _C) -> dict:
    return {
        "insight": "People don't avoid better options because they don't care; they avoid them because switching feels like work.",
        "creative_platform": f"{c.name}: the easy upgrade.",
        "target_segment": "Shift-heavy small businesses" if c.b2b else "Quality-first routine builders",
        "funnel": [
            {"stage": "awareness", "objective": "Show the before/after in 5 seconds", "kpi": "Reach and video views"},
            {"stage": "consideration", "objective": "Answer the price and effort objections", "kpi": "Click-through rate"},
            {"stage": "conversion", "objective": "Make the first purchase or trial easy", "kpi": "Cost per acquisition"},
        ],
        "kpi_tree": ["Sales", "= clicks x conversion rate", "clicks = impressions x CTR", "impressions = budget / CPM x 1000"],
        "budget_logic": [
            {"bucket": "proven", "share": 0.7, "what": "Main paid social placements"},
            {"bucket": "emerging", "share": 0.2, "what": "Short-form video and creator content"},
            {"bucket": "experimental", "share": 0.1, "what": "New hooks and an untested channel"},
        ],
        **_fake_learnings(c),
        "rationale": "The strategy turns the effort barrier into the message: show how little it takes to switch.",
    }


def _concepts(c: _C) -> dict:
    n = int(c.get("n_concepts", 3) or 3)
    pool = [
        {"title": "The 10-Second Switch", "idea": f"Show someone switching to {c.name} in real time, start to finish, in one take.",
         "key_visual": "A split screen: old routine on the left, the product on the right, a timer in the corner.",
         "sample_headline": "The upgrade that takes ten seconds.", "tone": "Confident, light", "why_it_works": "It proves ease instead of claiming it."},
        {"title": "Small Wins", "idea": "A series of tiny everyday moments that get better.",
         "key_visual": "Close-ups of hands, morning light, the product in use.", "sample_headline": "Small change. Every day better.",
         "tone": "Warm", "why_it_works": "Relatable and works across many short formats."},
        {"title": "Do the Math", "idea": "Compare the cost of the current habit with the product, live on screen.",
         "key_visual": "A receipt that shrinks as the narrator talks.", "sample_headline": "Your old habit costs more than you think.",
         "tone": "Witty, direct", "why_it_works": "Tackles the price objection head on."},
    ]
    return {
        "concepts": pool[: max(1, min(n, 3))],
        "chosen_index": 0,
        "choice_reason": "It is the most distinctive and the easiest to make well with a small budget.",
        **_fake_learnings(c),
        "rationale": "Each territory attacks the effort barrier from a different angle; the first is the sharpest.",
    }


def _platform_copy(c: _C) -> dict:
    platform = c.get("platform", "meta")
    n = int(c.get("n_variants", 2) or 2)
    hooks = [
        ("Still doing it the hard way?", f"Meet {c.name}"),
        ("Ten seconds. That's it.", "The easy upgrade"),
        ("Do the math on your old habit.", "It adds up"),
        ("Tiny change, big difference.", f"Try {c.name}"),
    ]
    must = (" " + ". ".join(c.must_say) + ".") if c.must_say else ""
    variants = [
        {"hook": h, "headline": hl, "primary_text": f"{c.one}.{must} See how easy it is to switch.",
         "cta": "Start free trial" if c.b2b else "Shop now"}
        for h, hl in hooks[: max(1, min(n, 4))]
    ]
    video = platform in ("tiktok", "youtube", "snapchat")
    return {
        "platform": platform,
        "format": "vertical video" if video else {"linkedin": "sponsored post",
                                                  "google_search": "search ad"}.get(platform, "feed image"),
        "variants": variants,
        "video_script": (f"0-2s: hook on screen. 2-8s: show the switch to {c.name}. 8-12s: the result. 12-15s: logo and CTA." if video else ""),
        "hashtags": ["#" + c.name.replace(" ", "")] if not c.b2b else [],
        "rationale": f"Hooks open with the effort barrier; the strongest variant is first. Written natively for {platform}.",
    }


def _media_plan(c: _C) -> dict:
    platforms = c.get("platforms") or (["linkedin", "google_search", "meta"] if c.b2b else ["meta", "tiktok", "youtube"])
    shares = [0.5, 0.3, 0.2, 0.1][: len(platforms)]
    total = sum(shares)
    buckets = ["proven", "emerging", "experimental", "experimental"]
    lines = [
        {"platform": p, "placement": {"meta": "Feeds and Reels", "tiktok": "For You feed", "youtube": "Shorts",
                                      "linkedin": "Sponsored content", "google_search": "Search ads"}.get(p, "Feed"),
         "objective": "conversion" if i == 0 else ("consideration" if i == 1 else "awareness"),
         "budget_share": round(s / total, 2), "bucket": buckets[i],
         "targeting": "Core segment, interest and lookalike audiences", "frequency_cap_per_week": 3,
         "reason": "Largest reach in the core segment" if i == 0 else "Cheaper attention for testing new hooks"}
        for i, (p, s) in enumerate(zip(platforms, shares, strict=False))
    ]
    diff = round(1 - sum(line["budget_share"] for line in lines), 2)
    lines[0]["budget_share"] = round(lines[0]["budget_share"] + diff, 2)
    return {
        "lines": lines,
        "flighting": "Steady daily spend, with a 20% boost in the first week to learn fast.",
        "test_matrix": ["Hook A vs Hook B on the main platform", "Video vs static on the second platform"],
        "rationale": "Most budget goes where the core segment already spends time; 30% is reserved to learn.",
    }


def _analysis(c: _C) -> dict:
    head = c.get("headline_hint") or f"{c.name} is likely to reach its first customers within budget (simulated)."
    return {
        "headline": head,
        "what_works": ["The main platform delivers most results at the lowest cost per sale.", "The ease-first message suits short video."],
        "risks": ["Click-through rate is the biggest unknown; the range is wide.", "Creative fatigue after week two if only one ad runs."],
        "next_steps": ["Approve the plan and prepare two more ad versions.", "After launch, import real results to calibrate the simulator."],
        "hypotheses": ["Ease-first hooks beat price-first hooks on short video (to test)."],
        "playbook_proposals": [{"role": "copywriter", "plain": "The Copywriter will open short-video ads with a question.",
                                "rule": "Open short-video ads with a question that names the viewer's effort barrier.",
                                "reason": "Ease-first hooks are the main test for this audience."}],
        "rationale": "These are estimates from a simulation, not a forecast; real results will differ.",
    }


def _critique(c: _C) -> dict:
    # The first review asks for a revision so the loop is exercised; later reviews pass.
    first = int(c.get("round", 0) or 0) == 0
    s = 2 if first else 4
    return {
        "scores": [
            {"criterion": "insight_truth", "score": 4, "fix": ""},
            {"criterion": "distinctiveness", "score": s, "fix": "Name the moment of switching more precisely." if first else ""},
            {"criterion": "scroll_stopping", "score": s, "fix": "Lead with the visual contrast, not the claim." if first else ""},
            {"criterion": "brand_fit", "score": 4, "fix": ""},
            {"criterion": "feasibility", "score": 5, "fix": ""},
        ],
        "verdict": "revise" if first else "pass",
        "summary": "Sharp insight; make the idea more visual." if first else "Strong and specific. Ready for concepts.",
        "rationale": "Scored against the five-point rubric; anything under 4 gets a concrete fix.",
    }


def _concept_critique(c: _C) -> dict:
    n = int(c.get("n_concepts", 2) or 2)
    notes = [
        {"concept_index": 0, "strengths": "Proves the benefit on screen in seconds.",
         "concerns": "Needs a real product shot to land.", "score": 4},
        {"concept_index": 1, "strengths": "Warm and flexible across formats.",
         "concerns": "Could feel generic without a distinct visual device.", "score": 3},
        {"concept_index": 2, "strengths": "Tackles price head on.",
         "concerns": "Risky if the savings claim can't be sourced.", "score": 3},
    ]
    return {"notes": notes[: max(1, min(n, 3))],
            "rationale": "Judged on distinctiveness, scroll-stopping power and feasibility."}


def _landing_email(c: _C) -> dict:
    return {
        "landing_headline": c.one,
        "landing_subhead": f"See why switching to {c.name} takes less effort than you think.",
        "landing_bullets": ["Set up in minutes", "Save up to 50% compared with what you do today", *c.must_say][:4],
        "landing_cta": "Start free trial" if c.b2b else "Shop now",
        "email_subject": f"Meet {c.name}",
        "email_preview": "The easy upgrade you've been putting off.",
        "email_body": f"Hi there,\n\n{c.one}. It takes less effort than what you do today.\n\nTake a look: [link]\n\nThe {c.name} team",
        "rationale": "Landing and email repeat the ease-first message so the click pays off.",
    }


def _social_calendar(c: _C) -> dict:
    plats = ["linkedin", "linkedin", "meta"] if c.b2b else ["tiktok", "meta", "tiktok"]
    ideas = ["Before/after demo", "Behind the scenes", "Customer question answered"]
    return {
        "posts": [
            {"day": 1 + 3 * i, "platform": plats[i % 3], "format": "short video" if plats[i % 3] == "tiktok" else "image post",
             "idea": ideas[i % 3], "caption": f"{ideas[i % 3]}: {c.one}."}
            for i in range(6)
        ],
        "rationale": "Two posts a week keeps the brand visible without needing a big content team.",
    }


def _storyboard(c: _C) -> dict:
    plat = c.get("platform", "tiktok")
    return {
        "platform": plat,
        "title": f"{c.name}: the easy upgrade (15s)",
        "visual_system": "Clean daylight kitchen or office, brand colour accents, bold sans-serif captions.",
        "scenes": [
            {"voiceover": "Still doing it the hard way?", "on_screen_text": "Still doing it the hard way?",
             "visual": "A generic person sighs at a messy routine (no real or famous person).", "duration_s": 3, "transition": "cut"},
            {"voiceover": f"Meet {c.name}.", "on_screen_text": c.name,
             "visual": "Close-up of the product in use, hands only.", "duration_s": 4, "transition": "zoom"},
            {"voiceover": "Less hassle, every day.", "on_screen_text": "Less hassle, every day",
             "visual": "Split screen: old routine left, new routine right, timer in the corner.", "duration_s": 5, "transition": "slide"},
        ],
        "end_card": f"{c.name} - {'Start free trial' if c.b2b else 'Shop now'}",
        "image_prompts": [f"Product photo of {c.name} on a clean counter, soft daylight, no people"],
        "rationale": "Three fast scenes: problem, product, payoff; captions carry it with sound off.",
    }


def _edl(c: _C) -> dict:
    return {
        "music_cue": "Light upbeat acoustic, ducked under the voiceover",
        "decisions": [
            {"scene_index": 0, "pace": "fast", "transition": "cut", "note": "Hook lands in the first second."},
            {"scene_index": 1, "pace": "medium", "transition": "zoom", "note": "Slow push-in on the product."},
            {"scene_index": 2, "pace": "fast", "transition": "slide", "note": "Snappy reveal, then end card."},
        ],
        "rationale": "Fast open, breathing room for the product, quick payoff.",
    }


def _tracking_spec(c: _C) -> dict:
    slug = "".join(ch if ch.isalnum() else "-" for ch in c.name.lower()).strip("-")
    return {
        "campaign_name": f"{slug}-{c.obj}",
        "utm_source_by_platform": {"meta": "facebook", "tiktok": "tiktok", "youtube": "youtube",
                                   "linkedin": "linkedin", "google_search": "google"},
        "utm_medium": "paid_social",
        "naming_rule": "<campaign>_<platform>_<bucket>_<concept>_v<variant>",
        "rationale": "One naming rule so results can be matched back to each ad.",
    }


def _partners(c: _C) -> dict:
    topic = "operations and small-business" if c.b2b else "home and lifestyle"
    disclosure = "This would be a paid partnership and must be disclosed (#ad / Paid partnership)."
    return {
        "partners": [
            {"name": f"Micro-tier {topic} creator, 10K-50K followers, {c.country} (archetype)", "kind": "creator", "tier": "micro",
             "audience": f"Engaged {topic} followers in {c.country}", "fit_reason": "Shows real routines; demos feel natural.",
             "fee_range": "300-1,000 USD per post (estimate)", "vetting": ["Check fake-follower share", "Review recent posts for brand safety", "Confirm audience country split"],
             "outreach_draft": f"Hi! We make {c.name}. We think your audience would like it and would love to send you one, no strings attached. If you'd like to do a paid post later, we can talk terms. {disclosure}"},
            {"name": f"Mid-tier {topic} creator, 100K-500K followers (archetype)", "kind": "creator", "tier": "mid",
             "audience": f"Broad {topic} audience", "fit_reason": "Reach for the launch week.",
             "fee_range": "2,000-6,000 USD per post (estimate)", "vetting": ["Check fake-follower share (often higher in this tier)", "Ask for audience screenshots"],
             "outreach_draft": f"Hello, we're launching {c.name} and would like to discuss a paid partnership. {disclosure}"},
        ],
        "rationale": "Archetypes, not names: no verified creator data is available offline. Check every fact before outreach.",
    }


def _pr_kit(c: _C) -> dict:
    return {
        "story_angle": f"Why {c.cat.lower()} buyers are switching to simpler tools.",
        "headline": f"{c.name} launches: {c.one}",
        "press_release": (f"{c.name} today announced its launch in {_place(c.country)}. {c.one}. "
                          f"The product is designed for people who want results without extra effort. "
                          f"[NEEDS SOURCE: customer or founder quote, with permission]. "
                          f"{c.name} is available now. Media contact: [press email]."),
        "media_targets": ["Trade press in the category", "Local business news", "Lifestyle newsletters"],
        "talking_points": ["What problem it solves", "Who it is for", "What makes it different"],
        "rationale": "A modest, factual launch angle; quotes are left for the client to supply.",
    }


def _asset_review(c: _C) -> dict:
    plats = c.get("platforms") or ["meta"]
    return {
        "notes": [{"asset": f"{p} copy", "approved": True, "note": "On brief and on brand."} for p in plats]
        + [{"asset": "storyboard", "approved": True, "note": "Clear three-beat story."}],
        "revise_platforms": [],
        "rationale": "Everything matches the chosen concept; no rewrites needed.",
    }


def _compliance_review(c: _C) -> dict:
    return {
        "flags": [],
        "brand_voice_ok": True,
        "summary": "No issues beyond the automatic checks.",
        "rationale": "Reviewed claims, tone and disclosures against the rules.",
    }


def _pick(c: _C) -> dict:
    import hashlib

    h = hashlib.md5((str(c.get("a")) + "|" + str(c.get("b"))).encode()).digest()[0]
    return {"winner": "A" if h % 2 == 0 else "B"}


_REACTIONS = [
    "I love this, it looks exactly like what I need and I would buy it right away.",
    "Looks good, I would probably buy it if the price is fair.",
    "Not sure. Maybe, but I would need to think about it.",
    "I am not convinced and probably would not buy this.",
    "Not interested at all, this is not for me and I would ignore it.",
]


def _reaction(c: _C) -> dict:
    i = int(c.get("persona_index", 0))
    return {"reaction": _REACTIONS[(i * 2) % len(_REACTIONS)]}


BUILDERS: dict[str, Any] = {
    "Pick": _pick,
    "Reaction": _reaction,
    "Critique": _critique,
    "ConceptCritique": _concept_critique,
    "LandingEmail": _landing_email,
    "SocialCalendar": _social_calendar,
    "Storyboard": _storyboard,
    "EditDecisionList": _edl,
    "TrackingSpec": _tracking_spec,
    "Partners": _partners,
    "PRKit": _pr_kit,
    "AssetReview": _asset_review,
    "ComplianceReview": _compliance_review,
    "Brief": _brief,
    "Research": _research,
    "Messaging": _messaging,
    "Strategy": _strategy,
    "Concepts": _concepts,
    "PlatformCopy": _platform_copy,
    "MediaPlan": _media_plan,
    "Analysis": _analysis,
}
