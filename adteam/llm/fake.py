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
        "learnings_applied": [],
        "learnings_rejected": [],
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
        "rationale": "These are estimates from a simulation, not a forecast; real results will differ.",
    }


BUILDERS: dict[str, Any] = {
    "Brief": _brief,
    "Research": _research,
    "Messaging": _messaging,
    "Strategy": _strategy,
    "Concepts": _concepts,
    "PlatformCopy": _platform_copy,
    "MediaPlan": _media_plan,
    "Analysis": _analysis,
}
