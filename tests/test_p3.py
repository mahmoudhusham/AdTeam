"""P3: full team, review loops that always end, fan-out, compliance guardrails, report/export."""

import csv
import json
import uuid

import pytest

from adteam.agents.schemas import Scene, Storyboard
from adteam.campaign import open_checkpointer, run_campaign
from adteam.compliance.rules import mark_unverified, run_checks, scrub_storyboard
from adteam.graph import build_graph, pipeline_roles, plan_nodes
from adteam.report.build import find_browser

EXPECTED_P3 = [
    "brief.md", "research.md", "segments.json", "messaging.md", "strategy.md", "concepts.md",
    "creative/copy/landing_email.json", "creative/images/image_prompts.json",
    "media_plan.csv", "media_plan.md", "social_calendar.csv", "partners.csv", "pr_kit.md",
    "tracking_plan.csv", "results_import_template.csv", "compliance_report.md",
    "simulation/results.json", "simulation/fan_chart.png", "analysis.md", "learnings_applied.md",
    "report.md", "report.html",
]


def _run(ctx, settings, resume=None):
    cp = open_checkpointer(settings.checkpoint_path)
    return run_campaign(ctx, uuid.uuid4().hex, cp)


@pytest.mark.parametrize("team", ["lean11", "full17"])
@pytest.mark.parametrize("parallel", [True, False])
def test_full_team_produces_every_artifact(team, parallel, glowbrew, make_ctx, settings, monkeypatch):
    ctx = make_ctx(glowbrew, team=team)
    monkeypatch.setattr(type(ctx), "preset_obj", property(
        lambda self: self.settings.preset_obj(self.preset).model_copy(update={"parallel": parallel})))
    o = _run(ctx, settings)
    assert o.status == "done"
    d = ctx.campaign_dir
    for f in EXPECTED_P3:
        assert (d / f).exists(), f
    assert list((d / "creative" / "copy").glob("*.json"))
    assert list((d / "creative" / "storyboards").glob("*.json"))
    assert list((d / "outreach").glob("*.md"))
    if team == "full17":  # the LLM video producer writes an edit decision list
        assert (d / "creative" / "video" / "edit_decisions.json").exists()


def test_every_role_is_in_the_process():
    from adteam.agents.factory import ROLES

    assert set(ROLES) == pipeline_roles()


def test_parallel_block_fans_out(glowbrew, make_ctx):
    ctx = make_ctx(glowbrew, preset="quality")  # quality runs branches in parallel
    blocks, loops = plan_nodes(ctx)
    assert any(len(b) == 3 for b in blocks)
    assert [n.name for n in loops] == ["copywriter_revise"]
    build_graph(ctx)


def test_critic_loop_revises_then_ends(glowbrew, make_ctx, settings):
    ctx = make_ctx(glowbrew)
    o = _run(ctx, settings)
    crit = json.loads((ctx.campaign_dir / "reviews" / "strategy_critique.json").read_text())
    assert len(crit) == 2 and crit[0]["verdict"] == "revise" and crit[-1]["verdict"] == "pass"
    assert o.status == "done"


def test_compliance_loop_always_ends(glowbrew, make_ctx, settings, monkeypatch):
    """A copywriter that keeps using a banned word: the loop stops after max rounds and the
    finding stays blocked for a human to deal with."""
    from adteam.llm import fake

    real = fake._platform_copy

    def stubborn(c):
        d = real(c)
        d["variants"][0]["headline"] = "The best in the world"
        return d

    monkeypatch.setitem(fake.BUILDERS, "PlatformCopy", stubborn)
    ctx = make_ctx(glowbrew)  # speed: max_review_rounds = 1
    o = _run(ctx, settings)
    assert o.status == "done"
    blocked = [c for c in o.artifacts["compliance"]["checks"] if c["status"] == "block"]
    assert any("best in the world" in c["detail"] for c in blocked)
    rev_calls = [e for e in o.artifacts.get("copy", {}).values()]
    assert rev_calls  # copy still exists after the revision attempts


# --- guardrails (§8) ------------------------------------------------------------------------


def _sb(visual: str) -> Storyboard:
    return Storyboard(platform="tiktok", title="t", visual_system="v", end_card="e", rationale="r",
                      scenes=[Scene(voiceover="Hi", on_screen_text="Hi", visual=visual, duration_s=3)] * 3,
                      image_prompts=[visual])


def test_named_celebrity_in_video_is_removed_and_blocked(glowbrew):
    sb, removed = scrub_storyboard(_sb("Taylor Swift holds the GlowBrew and smiles"), glowbrew)
    assert "taylor swift" in [r.lower() for r in removed]
    assert all("swift" not in s.visual.lower() for s in sb.scenes)
    assert all("swift" not in p.lower() for p in sb.image_prompts)
    # and if a celebrity slips into the visuals, compliance blocks it
    checks = run_checks(glowbrew, {"storyboard": _sb("Elon Musk pours coffee").model_dump()})
    people = next(c for c in checks if c["check"] == "Real people in visuals")
    assert people["status"] == "block"


def test_request_for_celebrity_in_input_is_blocked(glowbrew):
    p = glowbrew.model_copy(update={"constraints": ["Put Cristiano Ronaldo in the video"]})
    checks = run_checks(p, {})
    assert next(c for c in checks if c["check"] == "Real people in visuals")["status"] == "block"


def test_must_not_say_is_blocked(glowbrew):
    a = {"copy": {"meta": {"variants": [{"hook": "x", "headline": "The best in the world",
                                         "primary_text": "y", "cta": "Shop"}]}}}
    c = next(c for c in run_checks(glowbrew, a) if c["check"] == "Must-avoid words")
    assert c["status"] == "block" and c["platform"] == "meta"


def test_fabricated_numbers_and_quotes_are_flagged(glowbrew):
    a = {"copy": {"meta": {"variants": [{"hook": "Loved by 10,000 customers", "headline": "h",
                                         "primary_text": '"Best coffee ever" - Sarah', "cta": "Shop"}]}}}
    flagged = [c for c in run_checks(glowbrew, a) if c["check"] == "Unsourced claim"]
    assert flagged and all(c["status"] == "warn" for c in flagged)


def test_partners_unverified_and_disclosed():
    out = mark_unverified([{"name": "Jane Doe", "kind": "creator", "tier": "mid", "outreach_draft": "Hi Jane!",
                            "vetting": []}])
    assert "UNVERIFIED" in out[0]["name"]
    assert "#ad" in out[0]["outreach_draft"] or "Paid partnership" in out[0]["outreach_draft"]
    assert out[0]["draft_only"] is True


def test_regulated_category_needs_human(glowbrew):
    p = glowbrew.model_copy(update={"category": "Dietary supplements"})
    c = next(c for c in run_checks(p, {}) if c["check"] == "Regulated category")
    assert c["needs_human"]


def test_tracking_plan_has_utms(glowbrew, make_ctx, settings):
    ctx = make_ctx(glowbrew)
    _run(ctx, settings)
    rows = list(csv.DictReader((ctx.campaign_dir / "tracking_plan.csv").open(encoding="utf-8")))
    assert rows and all("utm_campaign=" in r["url"] and r["ad"].endswith(("v1", "v2")) for r in rows)
    header = (ctx.campaign_dir / "results_import_template.csv").read_text().strip().split(",")
    assert header[:3] == ["date", "platform", "campaign"]


def test_report_html_has_every_role_and_badge(glowbrew, make_ctx, settings):
    ctx = make_ctx(glowbrew)
    _run(ctx, settings)
    html = (ctx.campaign_dir / "report.html").read_text(encoding="utf-8")
    for section in ("Account Director", "Planner", "Strategist", "Creative Director", "Copywriter",
                    "Social media", "Art Director", "Media Planner", "Partnerships", "PR lead",
                    "Marketing ops", "Compliance", "Analyst", "Retrospective", "SIMULATED"):
        assert section in html, section


@pytest.mark.skipif(find_browser() is None, reason="no Edge/Chrome for PDF")
def test_pdf_is_made(glowbrew, make_ctx, settings):
    ctx = make_ctx(glowbrew)
    _run(ctx, settings)
    assert (ctx.campaign_dir / "report.pdf").stat().st_size > 10_000


def test_video_timecodes_are_not_claims(glowbrew):
    a = {"copy": {"tiktok": {"variants": [{"hook": "h", "headline": "x", "primary_text": "y", "cta": "Shop"}],
                             "video_script": "0-2s: hook. 2-8s: demo. 12-15s: logo. 0:03 cut."}}}
    assert not [c for c in run_checks(glowbrew, a) if c["check"] == "Unsourced claim" and c["status"] != "pass"]


def test_unverified_partner_cannot_claim_verified():
    out = mark_unverified([{"name": "Home creator (archetype)", "kind": "creator", "tier": "micro",
                            "outreach_draft": "#ad", "vetting": ["Verified: 2K-5K followers", "Check brand safety"]}])
    assert not any(v.lower().startswith("verified") for v in out[0]["vetting"])
    assert out[0]["vetting"][0].startswith("To verify")


def test_finding_ids_are_stable_and_change_with_content(glowbrew):
    a = {"copy": {"meta": {"variants": [{"hook": "x", "headline": "The best in the world", "primary_text": "y", "cta": "Shop"}]}}}
    one = {c["check"] + c["detail"]: c["id"] for c in run_checks(glowbrew, a)}
    two = {c["check"] + c["detail"]: c["id"] for c in run_checks(glowbrew, a)}
    assert one == two
    a["copy"]["meta"]["variants"][0]["headline"] = "Simply better mornings"
    three = {c["id"] for c in run_checks(glowbrew, a)}
    assert set(one.values()) != three
