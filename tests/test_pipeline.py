import contextlib
import json
import uuid

from typer.testing import CliRunner

from adteam.campaign import open_checkpointer, run_campaign
from adteam.cli import app
from tests.conftest import EXAMPLES

EXPECTED = [
    "product.yaml", "brief.md", "research.md", "segments.json", "messaging.md", "strategy.md",
    "concepts.md", "media_plan.csv", "media_plan.md", "simulation/results.json", "analysis.md",
    "report.md", "run.json",
]


def test_cli_fake_run_creates_campaign_folder(tmp_path):
    out = tmp_path / "out"
    r = CliRunner().invoke(app, ["run", str(EXAMPLES / "glowbrew.yaml"), "--llm", "fake", "--out", str(out)])
    assert r.exit_code == 0, r.output
    (folder,) = list(out.iterdir())
    for f in EXPECTED:
        assert (folder / f).exists(), f
    assert list((folder / "creative" / "copy").glob("*.json"))
    report = (folder / "report.md").read_text(encoding="utf-8")
    assert "SIMULATED" in report and "P10" in report and "could be" in report


def test_full17_runs(tmp_path):
    out = tmp_path / "out"
    r = CliRunner().invoke(app, ["run", str(EXAMPLES / "shiftly.yaml"), "--llm", "fake",
                                 "--team", "full17", "--out", str(out)])
    assert r.exit_code == 0, r.output


def test_guided_mode_interrupts_and_resumes(glowbrew, make_ctx, settings):
    events = []
    ctx = make_ctx(glowbrew, mode="guided", events=events)
    cp = open_checkpointer(settings.checkpoint_path)
    tid = uuid.uuid4().hex
    o = run_campaign(ctx, tid, cp)
    assert o.status == "needs_you" and o.interrupt["kind"] == "approve_brief"

    edited = dict(o.interrupt["brief"], key_message="Cold brew, zero fuss.")
    o = run_campaign(ctx, tid, cp, resume={"approved": True, "brief": edited})
    assert o.status == "needs_you" and o.interrupt["kind"] == "pick_concept"
    assert "zero fuss" in (ctx.campaign_dir / "brief.md").read_text(encoding="utf-8")

    o = run_campaign(ctx, tid, cp, resume={"another_round": True, "feedback": "bolder"})
    assert o.status == "needs_you" and o.interrupt["kind"] == "pick_concept"

    o = run_campaign(ctx, tid, cp, resume={"chosen_index": 1})
    assert o.status == "done"
    assert o.artifacts["concepts"]["chosen_index"] == 1
    assert any(e.status == "working" and e.partial_text for e in events)


def test_resume_after_crash_continues_from_checkpoint(glowbrew, make_ctx, settings, monkeypatch):
    from adteam.agents import roles

    ctx = make_ctx(glowbrew)
    cp = open_checkpointer(settings.checkpoint_path)
    tid = uuid.uuid4().hex
    calls = {"n": 0}
    real = roles.HANDLERS["media_planner"]

    def boom(*a, **k):
        calls["n"] += 1
        raise RuntimeError("power cut")

    monkeypatch.setitem(roles.HANDLERS, "media_planner", boom)
    with contextlib.suppress(RuntimeError):
        run_campaign(ctx, tid, cp)
    before = ctx.usage.calls
    monkeypatch.setitem(roles.HANDLERS, "media_planner", real)
    o = run_campaign(ctx, tid, cp)
    assert o.status == "done"
    # Only the media planner and later steps ran again - not the brief/research/etc.
    assert 0 < ctx.usage.calls - before < before
    sim = json.loads((ctx.campaign_dir / "simulation" / "results.json").read_text())
    assert sim["meta"]["simulated"] is True
