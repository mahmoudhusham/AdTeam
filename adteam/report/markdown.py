"""report.md: the whole campaign on one page, with the SIMULATED badge (§4.1)."""

from __future__ import annotations

from adteam.outputs import SIM_BADGE, _w
from adteam.sim.summary import KINDS, LABELS, fmt_num, likely, v2_lines

RATIONALE_ORDER = [
    ("brief", "Account Director"),
    ("research", "Planner (research)"),
    ("messaging", "Planner (messaging)"),
    ("strategy", "Strategist"),
    ("concepts", "Creative Director"),
    ("media_plan", "Media Planner"),
    ("analysis", "Analyst"),
]


def build_report(ctx, artifacts: dict) -> str:
    p = ctx.product
    cur = p.budget.currency
    a = artifacts
    sim = a.get("simulation") or {}
    t = sim.get("total") or {}
    concepts = a.get("concepts") or {}
    chosen = concepts["concepts"][concepts.get("chosen_index", 0)] if concepts else None
    s = a.get("strategy") or {}
    an = a.get("analysis") or {}

    kpi_rows = "\n".join(
        f"| {LABELS.get(k, k).capitalize()} | {fmt_num(t[k]['p10'], KINDS.get(k, 'count'), cur)} | "
        f"**{fmt_num(t[k]['p50'], KINDS.get(k, 'count'), cur)}** | {fmt_num(t[k]['p90'], KINDS.get(k, 'count'), cur)} |"
        for k in ("reach", "impressions", "frequency", "clicks", "conversions", "cpa", "roas")
        if k in t
    )
    chan_rows = "\n".join(
        f"| {plat} | {fmt_num(m['spend']['p50'], 'money', cur)} | {likely(m['reach'])} | "
        f"{likely(m['conversions'])} |"
        for plat, m in (sim.get("channels") or {}).items()
    )
    tops = "\n".join(
        f"{i + 1}. **{x['label']}** — if it is low, about {fmt_num(x['low'])} sales or sign-ups; "
        f"if high, about {fmt_num(x['high'])}."
        for i, x in enumerate(sim.get("top_assumptions") or [])
    )
    copy_blocks = []
    for plat, pc in (a.get("copy") or {}).items():
        v = pc["variants"][0]
        copy_blocks.append(f"- **{plat}** ({pc['format']}): *{v['hook']}* — {v['headline']}. {v['primary_text']} [{v['cta']}]")
    rationales = "\n\n".join(
        f"**{who}.** {(a.get(key) or {}).get('rationale', '')}" for key, who in RATIONALE_ORDER if a.get(key)
    )
    fixed = "\n".join(f"- {x}" for x in (sim.get("meta") or {}).get("assumptions_fixed", []))
    spent = (t.get("spend") or {}).get("p50", 0)
    budget = p.budget.amount
    if budget and spent < 0.95 * budget:
        fixed += (
            f"\n- **Not all of the budget can be used:** the plan can likely spend only about "
            f"{fmt_num(spent, 'money', cur)} of {fmt_num(budget, 'money', cur)} without showing "
            "the same people the ads more often than the frequency caps allow. Widen the "
            "audience, raise the caps or lower the budget."
        )

    return f"""# {p.name}: campaign report

{SIM_BADGE}

## The headline
{an.get('headline', '')}

- **Sales or sign-ups:** {likely(t['conversions']) if 'conversions' in t else 'n/a'} — SIMULATED
- **People reached:** {likely(t['reach']) if 'reach' in t else 'n/a'} — SIMULATED
- **Cost per sale:** {likely(t['cpa'], 'money', cur) if 'cpa' in t else 'n/a'} — SIMULATED

## The idea
**Insight:** {s.get('insight', '')}

**Creative platform:** {s.get('creative_platform', '')}

**Concept:** {chosen['title'] + ' — ' + chosen['idea'] if chosen else ''}

## Where it runs
| Platform | Spend (likely) | People reached | Sales or sign-ups |
|---|---|---|---|
{chan_rows}

## Simulated results (P10 / P50 / P90)
| Measure | Low (P10) | Likely (P50) | High (P90) |
|---|---|---|---|
{kpi_rows}

## Creators, press, mid-flight changes and how sure we are
{chr(10).join('- ' + x for x in v2_lines(sim, cur)) or 'Nothing extra was simulated.'}

## The three assumptions that move the result most
{tops}

Other fixed assumptions:
{fixed}

## Sample ads
{chr(10).join(copy_blocks)}

## Risks
{chr(10).join('- ' + r for r in an.get('risks', []))}

## Next steps
{chr(10).join('- ' + r for r in an.get('next_steps', []))}

## Why the team made these choices
{rationales}

## Everything the team made
| Role | Deliverable |
|---|---|
| Account Director | brief.md |
| Researcher / Product marketing | research.md, segments.json, messaging.md |
| Strategist (+ Critic) | strategy.md, reviews/strategy_critique.json |
| Creative Director (+ Critic) | concepts.md, reviews/concept_critique.json, reviews/asset_review.json |
| Copywriter / Social media | creative/copy/*.json, social_calendar.csv |
| Art Director / Video producer | creative/storyboards/*.json, creative/images/image_prompts.json, creative/video/*.mp4 (+ .jpg thumbnails, .vtt captions), render_plan.json |
| Media Planner | media_plan.csv, media_plan.md |
| Partnerships / PR | partners.csv, outreach/*.md (drafts, never sent), pr_kit.md |
| Marketing ops | tracking_plan.csv, results_import_template.csv |
| Compliance | compliance_report.md |
| Analyst / Retrospective | analysis.md, learnings_applied.md, simulation/results.json, simulation/*.png |

---
*All results above are SIMULATED from public benchmark ranges ({(sim.get('meta') or {}).get('draws', 0):,} simulated launches). They are not a forecast. Import real results after launch to see how close the simulation was.*
"""


def report_step(ctx, state) -> dict:
    text = build_report(ctx, state["artifacts"])
    _w(ctx.campaign_dir / "report.md", text)
    return {"report": {"path": "report.md"}}
