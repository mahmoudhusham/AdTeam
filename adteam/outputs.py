"""Write each deliverable into the campaign folder (§11)."""

from __future__ import annotations

import csv
import json
import re
from pathlib import Path
from typing import Any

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
from adteam.product import Product

SIM_BADGE = "**[SIMULATED]** These numbers are estimates under stated assumptions, not a forecast."


def slugify(text: str) -> str:
    s = re.sub(r"[^\w\s-]", "", text, flags=re.UNICODE).strip().lower()
    return re.sub(r"[\s_-]+", "-", s)[:60] or "campaign"


def _w(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text.rstrip() + "\n", encoding="utf-8")


def _bullets(items: list[str]) -> str:
    return "\n".join(f"- {i}" for i in items) if items else "- (none)"


def write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False, default=str), encoding="utf-8")


def write_brief(d: Path, b: Brief) -> None:
    kpis = "\n".join(f"| {k.name} | {k.target} | {k.why} |" for k in b.kpis)
    _w(d / "brief.md", f"""# Campaign brief

**Objective:** {b.objective}

**Audience:** {b.audience_summary}

**Key message:** {b.key_message}

## KPIs
| KPI | Target | Why |
|---|---|---|
{kpis}

## Deliverables
{_bullets(b.deliverables)}

## Constraints
{_bullets(b.constraints)}

## Budget
{b.budget_notes}

## Timeline
{b.timeline}

## Assumptions (filled in because the input was missing)
{_bullets(b.assumptions)}

## Open questions
{_bullets(b.open_questions)}

## Rationale
{b.rationale}
""")


def write_research(d: Path, r: Research) -> None:
    segs = "\n\n".join(
        f"### {s.name}\n{s.description}\n\n- Size: {s.size_hint}\n- Motivations: {', '.join(s.motivations)}\n"
        f"- Barriers: {', '.join(s.barriers)}\n- Best channels: {', '.join(s.best_channels)}"
        for s in r.segments
    )
    _w(d / "research.md", f"""# Research

{r.market_summary}

## Audience insights
{_bullets(r.audience_insights)}

## Competitors
{_bullets(r.competitor_notes)}

## Trends
{_bullets(r.trends)}

## Segments
{segs}

## Sources
{r.sources_note}

## Rationale
{r.rationale}
""")
    write_json(d / "segments.json", [s.model_dump() for s in r.segments])


def write_messaging(d: Path, m: Messaging) -> None:
    proofs = "\n".join(f"- {p.claim} — *{p.source}*" for p in m.proof_points) or "- (none)"
    objs = "\n".join(f"- **{o.objection}** {o.response}" for o in m.objections) or "- (none)"
    _w(d / "messaging.md", f"""# Messaging

**Positioning:** {m.positioning}

## Value propositions
{_bullets(m.value_props)}

## Proof points
{proofs}

## Objections and answers
{objs}

## Tagline options
{_bullets(m.tagline_options)}

## Rationale
{m.rationale}
""")


def write_strategy(d: Path, s: Strategy) -> None:
    funnel = "\n".join(f"| {f.stage} | {f.objective} | {f.kpi} |" for f in s.funnel)
    budget = "\n".join(f"| {b.bucket} | {b.share:.0%} | {b.what} |" for b in s.budget_logic)
    _w(d / "strategy.md", f"""# Strategy

**Insight:** {s.insight}

**Creative platform:** {s.creative_platform}

**Target segment:** {s.target_segment}

## Funnel
| Stage | Objective | KPI |
|---|---|---|
{funnel}

## KPI tree
{_bullets(s.kpi_tree)}

## Budget logic (70/20/10)
| Bucket | Share | What |
|---|---|---|
{budget}

## Learnings applied
{_bullets(s.learnings_applied)}

## Learnings rejected
{_bullets(s.learnings_rejected)}

## Rationale
{s.rationale}
""")


def write_concepts(d: Path, c: Concepts) -> None:
    blocks = []
    for i, k in enumerate(c.concepts):
        mark = " ✅ chosen" if i == c.chosen_index else ""
        blocks.append(
            f"## {i + 1}. {k.title}{mark}\n\n{k.idea}\n\n- **Key visual:** {k.key_visual}\n"
            f"- **Sample headline:** {k.sample_headline}\n- **Tone:** {k.tone}\n- **Why it works:** {k.why_it_works}"
        )
    _w(d / "concepts.md", "# Creative concepts\n\n" + "\n\n".join(blocks)
       + f"\n\n## Why this one\n{c.choice_reason}\n\n## Rationale\n{c.rationale}\n")


def write_copy(d: Path, pc: PlatformCopy) -> None:
    write_json(d / "creative" / "copy" / f"{pc.platform}.json", pc.model_dump())


def write_media_plan(d: Path, mp: MediaPlan, product: Product) -> None:
    budget = product.budget.amount
    rows = [
        {
            "platform": line.platform,
            "placement": line.placement,
            "objective": line.objective,
            "bucket": line.bucket,
            "budget_share": round(line.budget_share, 4),
            "budget": round(budget * line.budget_share, 2),
            "currency": product.budget.currency,
            "targeting": line.targeting,
            "frequency_cap_per_week": line.frequency_cap_per_week,
            "reason": line.reason,
        }
        for line in mp.lines
    ]
    d.mkdir(parents=True, exist_ok=True)
    with (d / "media_plan.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    table = "\n".join(
        f"| {r['platform']} | {r['placement']} | {r['bucket']} | {r['budget_share']:.0%} | "
        f"{r['budget']:,.0f} {r['currency']} | {r['frequency_cap_per_week']}/wk | {r['reason']} |"
        for r in rows
    )
    _w(d / "media_plan.md", f"""# Media plan

| Platform | Placement | Bucket | Share | Budget | Freq. cap | Reason |
|---|---|---|---|---|---|---|
{table}

## Flighting
{mp.flighting}

## Test matrix
{_bullets(mp.test_matrix)}

## Rationale
{mp.rationale}
""")


def write_analysis(d: Path, a: Analysis) -> None:
    _w(d / "analysis.md", f"""# Analysis

{SIM_BADGE}

**{a.headline}**

## What works
{_bullets(a.what_works)}

## Risks
{_bullets(a.risks)}

## Next steps
{_bullets(a.next_steps)}

## Hypotheses to test (not validated)
{_bullets(a.hypotheses)}

## Rationale
{a.rationale}
""")
