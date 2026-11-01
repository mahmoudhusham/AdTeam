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


def write_concepts(d: Path, c: Concepts, critic_notes: list[dict] | None = None) -> None:
    notes = {n["concept_index"]: n for n in (critic_notes or [])}
    blocks = []
    for i, k in enumerate(c.concepts):
        mark = " ✅ chosen" if i == c.chosen_index else ""
        crit = ""
        if i in notes:
            n = notes[i]
            crit = (f"\n- **Critic ({n['score']}/5):** strengths: {n['strengths']} "
                    f"Concerns: {n['concerns']}")
        blocks.append(
            f"## {i + 1}. {k.title}{mark}\n\n{k.idea}\n\n- **Key visual:** {k.key_visual}\n"
            f"- **Sample headline:** {k.sample_headline}\n- **Tone:** {k.tone}\n- **Why it works:** {k.why_it_works}"
            + crit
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


# --- P3 deliverables -----------------------------------------------------------------


def _csv(path: Path, rows: list[dict], fields: list[str] | None = None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fields = fields or (list(rows[0].keys()) if rows else ["empty"])
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


def write_social_calendar(d: Path, sc, product: Product) -> None:
    from datetime import date, timedelta

    try:
        start = date.fromisoformat(product.flight.start)
    except ValueError:
        start = None
    rows = [{"day": p.day, "date": (start + timedelta(days=p.day - 1)).isoformat() if start else "",
             "platform": p.platform, "format": p.format, "idea": p.idea, "caption": p.caption}
            for p in sorted(sc.posts, key=lambda p: p.day)]
    _csv(d / "social_calendar.csv", rows, ["day", "date", "platform", "format", "idea", "caption"])


def write_storyboard(d: Path, sb) -> None:
    write_json(d / "creative" / "storyboards" / f"{sb.platform}.json", sb.model_dump())
    write_json(d / "creative" / "images" / "image_prompts.json",
               {"note": "Prompts for still images. Generated images are an optional cloud add-on "
                        "(off by default). Never depict a real, identifiable person.",
                "visual_system": sb.visual_system, "prompts": sb.image_prompts})


def write_partners(d: Path, partners: list[dict]) -> None:
    fields = ["name", "kind", "tier", "audience", "fit_reason", "fee_range", "verified", "source_url",
              "vetting"]
    rows = [{**p, "vetting": " | ".join(p.get("vetting", []))} for p in partners]
    _csv(d / "partners.csv", rows, fields)
    out = d / "outreach"
    out.mkdir(parents=True, exist_ok=True)
    for i, p in enumerate(partners, 1):
        _w(out / f"{i:02d}-{slugify(p['name'])[:40]}.md",
           f"# Outreach draft: {p['name']}\n\n> DRAFT ONLY. AdTeam never sends messages. Check every "
           f"fact and use official business or management contacts only.\n\n{p['outreach_draft']}\n")


def write_pr_kit(d: Path, kit) -> None:
    _w(d / "pr_kit.md", f"""# PR kit

**Story angle:** {kit.story_angle}

## {kit.headline}

{kit.press_release}

## Media targets
{_bullets(kit.media_targets)}

## Talking points
{_bullets(kit.talking_points)}

## Rationale
{kit.rationale}
""")


def write_tracking(d: Path, plan: dict) -> None:
    _csv(d / "tracking_plan.csv", plan["rows"],
         ["platform", "campaign", "ad_set", "ad", "utm_source", "utm_medium", "utm_campaign",
          "utm_content", "url"])
    _csv(d / "results_import_template.csv", [], plan["results_columns"])


STATUS_ICON = {"pass": "✅ Pass", "warn": "⚠️ Check", "block": "⛔ Blocked"}


def _review_counts(rv: dict) -> str:
    flags = rv.get("flags", [])
    b = sum(1 for f in flags if f.get("severity") == "block")
    w = len(flags) - b
    if not flags:
        return "The agent found no issues beyond the automatic checks."
    return f"The agent raised {b} blocking issue(s) and {w} warning(s), listed below."


def write_compliance(d: Path, report: dict, product: Product) -> None:
    rows = "\n".join(
        f"| {STATUS_ICON.get(c['status'], c['status'])} | {c['check']} | {c['detail']} | {c['fix']} |"
        for c in report["checks"]
    )
    rv = report["review"]
    flags = "\n".join(f"- **{f['severity'].upper()}** {f['where']}: {f['issue']} Fix: {f['fix']}"
                      for f in rv.get("flags", [])) or "- No further issues."
    _w(d / "compliance_report.md", f"""# Compliance report

Automatic checks run first and cannot be overruled. Anything not marked Pass needs a human
tick in AdTeam before the campaign can be exported.

| Result | Check | Detail | Fix |
|---|---|---|---|
{rows}

## Compliance agent review
{_review_counts(rv)}

*In its own words:* {rv.get('summary', '')}

Brand voice OK: {'yes' if rv.get('brand_voice_ok') else 'no'}

{flags}

## Rationale
{rv.get('rationale', '')}
""")


def _learning_lines(items: list) -> list[str]:
    out = []
    for x in items:
        if isinstance(x, dict):
            tag = f" [{x['status']}]" if x.get("status") else ""
            out.append(f"{x.get('statement', '')}{tag}" + (f": {x['why']}" if x.get("why") else ""))
        else:
            out.append(str(x))
    return out


def write_learnings_applied(d: Path, applied: list, rejected: list, hyps: list) -> None:
    hyp_text = [h["statement"] if isinstance(h, dict) else str(h) for h in hyps]
    _w(d / "learnings_applied.md", f"""# Learnings

## Applied from earlier campaigns
{_bullets(_learning_lines(applied)) if applied else '- None yet. Lessons build up as you run campaigns and import real results.'}

## Considered and rejected
{_bullets(_learning_lines(rejected)) if rejected else '- None.'}

## New hypotheses from this campaign (to test; not validated)
Simulated results never count as proof. These stay hypotheses until real results are imported.

{_bullets(hyp_text)}
""")
