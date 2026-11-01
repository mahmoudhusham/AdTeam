"""P5 learning loop: ledger rules, retrieval, real-results import, Bayesian priors, playbooks, experiment."""

from __future__ import annotations

import csv
import json
import subprocess
import uuid
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from adteam.api.server import PortBox, create_app
from adteam.campaign import load_artifacts, open_checkpointer, run_campaign
from adteam.learning import bayes, calibration, ledger, playbooks, service
from adteam.sim.priors import load_priors
from adteam.storage import Campaign, Learning, session

TOKEN = "t-p5"


@pytest.fixture
def learn(monkeypatch):
    """Let fake-LLM runs write to the ledger (normally they don't, so the demo can't pollute it)."""
    monkeypatch.setenv("ADTEAM_LEARN_FROM_FAKE", "1")
    from adteam.config import get_settings

    get_settings.cache_clear()


@pytest.fixture
def client():
    box = PortBox()
    box.port = 8765
    return TestClient(create_app(TOKEN, box, testing=True))


def auth():
    return {"Authorization": f"Bearer {TOKEN}"}


def run(ctx) -> dict:
    cp = open_checkpointer(ctx.campaign_dir / "_state" / "cp.db")
    try:
        out = run_campaign(ctx, uuid.uuid4().hex, cp)
    finally:
        cp.conn.close()
    assert out.status == "done"
    return out.artifacts


def register(settings, ctx, product, *, demo=False) -> Campaign:
    c = Campaign(name=product.name, product_json=product.model_dump_json(), folder=str(ctx.campaign_dir),
                 status="done", backend="fake", is_demo=demo)
    with session(settings.db_path) as s:
        s.add(c)
        s.commit()
    return c


def results_csv(path: Path, sim: dict, *, ctr_x=1.0, headers=None) -> None:
    """A fake ads-manager export whose numbers are the simulation's own medians (scaled)."""
    h = headers or ["Date", "Platform", "Campaign", "Ad set", "Ad", "Spend", "Impressions", "Clicks",
                    "Conversions", "Revenue"]
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(h)
        for plat, ch in sim["channels"].items():
            imp = 40000
            clicks = round(imp * ch["ctr"]["p50"] * ctr_x)
            conv = max(1, round(clicks * 0.04))
            for day in ("2027-01-11", "2027-01-12"):
                w.writerow([day, plat.capitalize(), "c", "s", f"c_{plat}_v1", 100, imp // 2, clicks // 2, conv // 2, 50])


# --- anti-circularity ---------------------------------------------------------------------------


def test_simulation_can_never_validate_a_learning(settings):
    db = settings.db_path
    with pytest.raises(ledger.LedgerRuleError):
        ledger.add_learning(db, "Hooks win", source="sim", status="validated")
    row = ledger.add_learning(db, "Question hooks win", source="sim", status="hypothesis")
    assert row["status"] == "hypothesis"
    with pytest.raises(ledger.LedgerRuleError):
        ledger.set_status(db, row["id"], "validated")
    with pytest.raises(ledger.LedgerRuleError):
        ledger.set_status(db, row["id"], "refuted", real_evidence=None)
    ok = ledger.set_status(db, row["id"], "validated", real_evidence={"campaign_id": "x"})
    assert ok["status"] == "validated" and ok["source"] == "real"
    assert (db.parent / "learnings.jsonl").read_text(encoding="utf-8").count("\n") == 1


def test_a_simulated_run_never_moves_priors_or_validates(learn, settings, make_ctx, glowbrew):
    before = load_priors()
    ctx = make_ctx(glowbrew)
    run(ctx)
    after = load_priors()
    assert not bayes.learned_path().exists()
    for name, p in before.platforms.items():
        for m in ("ctr", "cvr", "cpm"):
            assert getattr(p, m) == getattr(after.platforms[name], m)
    rows = ledger.list_learnings(settings.db_path)
    assert rows and all(r["status"] == "hypothesis" and r["source"] == "sim" for r in rows)


def test_fake_runs_do_not_fill_the_ledger_by_default(settings, make_ctx, glowbrew):
    run(make_ctx(glowbrew))
    assert ledger.count_active(settings.db_path) == 0


# --- retrieval ----------------------------------------------------------------------------------


def test_second_campaign_cites_applied_and_rejected_learnings(learn, settings, make_ctx, glowbrew):
    first = make_ctx(glowbrew)
    run(first)  # leaves one hypothesis in the ledger
    ledger.add_learning(settings.db_path, "Price-led hooks work best for kitchen products", source="sim",
                        scope={"category": glowbrew.category})
    second = make_ctx(glowbrew)
    arts = run(second)
    lr = arts["learnings"]
    assert lr["retrieved"] >= 2
    assert lr["applied"] and lr["rejected"]
    assert all(x.get("why") for x in lr["applied"] + lr["rejected"])
    assert load_artifacts(second.campaign_dir)["strategy"]["learnings_applied"][0].startswith("L1")
    text = (second.campaign_dir / "learnings_applied.md").read_text(encoding="utf-8")
    assert "Applied from earlier campaigns" in text and "None yet" not in text
    saved = json.loads((second.campaign_dir / service.RETRIEVED).read_text(encoding="utf-8"))
    assert saved[0]["ref"] == "L1"


def test_retrieval_prefers_similar_scope(settings, glowbrew):
    from adteam.llm.embed import FakeEmbedder

    emb = FakeEmbedder()
    ledger.add_learning(settings.db_path, "Kitchen appliance coffee brewing ads need taste proof",
                        scope={"category": glowbrew.category}, embedder=emb)
    ledger.add_learning(settings.db_path, "Enterprise payroll software buyers want security proof",
                        scope={"category": "B2B SaaS"}, embedder=emb)
    got = ledger.retrieve(settings.db_path, glowbrew, emb, k=2)
    assert "coffee" in got[0]["statement"] and got[0]["ref"] == "L1" and got[0]["score"] >= got[1]["score"]


# --- real results -------------------------------------------------------------------------------


def test_column_detection_and_number_parsing(tmp_path):
    h = ["Day", "Network", "Campaign name", "Ad set name", "Ad name", "Amount spent (USD)", "Impressions",
         "Link clicks", "Purchases", "Purchase conversion value"]
    m = calibration.detect_mapping(h)
    assert m["date"] == "Day" and m["platform"] == "Network" and m["spend"] == "Amount spent (USD)"
    assert m["clicks"] == "Link clicks" and m["conversions"] == "Purchases" and m["revenue"] == "Purchase conversion value"
    assert calibration._num("$1,234.50") == 1234.5 and calibration._num("1.234,50") == 1234.5
    assert calibration._num("") is None and calibration.platform_key("Facebook Ads") == "meta"
    with pytest.raises(calibration.ImportError_):
        calibration.parse_rows(["a", "b"], [[1, 2]], {c: None for c in calibration.RESULTS_COLUMNS})


def test_import_calibrates_updates_priors_and_derives_learnings(settings, make_ctx, glowbrew, tmp_path):
    ctx = make_ctx(glowbrew)
    arts = run(ctx)
    camp = register(settings, ctx, glowbrew)
    sim = arts["simulation"]
    f = tmp_path / "real.csv"
    results_csv(f, sim, ctr_x=1.0)
    before = load_priors()
    res = service.run_import(settings.db_path, camp, f)
    cmp_ = res["comparison"]
    assert cmp_["total"] > 0 and "real numbers landed inside" in cmp_["plain"]
    assert all({"real", "sim", "in_range", "error_pct"} <= set(c) for c in cmp_["checks"])
    ctr_check = next(c for c in cmp_["checks"] if c["metric"] == "ctr")
    assert ctr_check["in_range"]  # real = the sim's own median
    # priors moved (and only through the learned file)
    assert bayes.learned_path().exists() and res["prior_changes"]
    after = load_priors()
    plat = res["prior_changes"][0]["platform"]
    assert before.platform(plat).ctr != after.platform(plat).ctr
    # measured learnings are validated and cite real evidence
    assert res["learnings"] and all(x["status"] in ("validated", "refuted") and x["source"] == "real"
                                    and ledger.has_real_evidence(x["evidence"]) for x in res["learnings"])
    assert service.load_calibration(Path(camp.folder))["imported"]
    rec = json.loads((Path(camp.folder) / "campaign_record.json").read_text(encoding="utf-8"))
    assert rec["real_results"]["platforms"]


def test_reimport_replaces_instead_of_double_counting(settings, make_ctx, glowbrew, tmp_path):
    ctx = make_ctx(glowbrew)
    arts = run(ctx)
    camp = register(settings, ctx, glowbrew)
    f = tmp_path / "real.csv"
    results_csv(f, arts["simulation"], ctr_x=1.4)
    service.run_import(settings.db_path, camp, f)
    once = load_priors().platform("meta").ctr
    n_learn = ledger.count_active(settings.db_path)
    service.run_import(settings.db_path, camp, f)
    twice = load_priors().platform("meta").ctr
    assert (once.a, once.b) == pytest.approx((twice.a, twice.b))
    assert ledger.count_active(settings.db_path) == n_learn
    bayes.reset_learned()
    assert load_priors().platform("meta").ctr.a != once.a


def test_import_accepts_excel_and_demo_campaigns_learn_nothing(settings, make_ctx, glowbrew, tmp_path):
    import openpyxl

    ctx = make_ctx(glowbrew)
    arts = run(ctx)
    camp = register(settings, ctx, glowbrew, demo=True)
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["Date", "Platform", "Spend", "Impressions", "Clicks", "Conversions"])
    for plat in arts["simulation"]["channels"]:
        ws.append(["2027-01-11", plat, 100, 20000, 200, 8])
    f = tmp_path / "real.xlsx"
    wb.save(f)
    res = service.run_import(settings.db_path, camp, f)
    assert res["comparison"]["total"] > 0 and res["demo_note"]
    assert not bayes.learned_path().exists() and ledger.count_active(settings.db_path) == 0


def test_beta_update_is_weighted_and_capped(glowbrew):
    base = load_priors(learned={}).platform("meta").ctr
    small = bayes.posterior(base, [{"campaign_id": "a", "n": 100.0, "k": 5.0}])
    big = bayes.posterior(base, [{"campaign_id": "a", "n": bayes.MAX_TRIALS, "k": bayes.MAX_TRIALS * 0.05}])
    assert abs(small.median - base.median) < abs(big.median - base.median)  # more data, bigger move
    assert big.median > base.median  # 5% CTR is far above the benchmark
    assert big.p90 - big.p10 < base.p90 - base.p10  # and the range tightens


def test_hypothesis_needs_real_results_to_resolve(learn, settings, make_ctx, glowbrew, tmp_path, client):
    ctx = make_ctx(glowbrew)
    arts = run(ctx)
    camp = register(settings, ctx, glowbrew)
    hyp = ledger.list_learnings(settings.db_path, status="hypothesis")[0]
    r = client.post(f"/api/learnings/{hyp['id']}/resolve", headers=auth(),
                    json={"campaign_id": camp.id, "outcome": "supported"})
    assert r.status_code == 409  # nothing imported yet
    f = tmp_path / "real.csv"
    results_csv(f, arts["simulation"])
    service.run_import(settings.db_path, camp, f)
    r = client.post(f"/api/learnings/{hyp['id']}/resolve", headers=auth(),
                    json={"campaign_id": camp.id, "outcome": "contradicted"})
    assert r.status_code == 200 and r.json()["status"] == "refuted" and r.json()["source"] == "real"


# --- playbooks ----------------------------------------------------------------------------------


@pytest.fixture
def playbook_dir(tmp_path, monkeypatch):
    d = tmp_path / "pb" / "playbooks"
    d.mkdir(parents=True)
    (d / "copywriter.md").write_text("# Copywriter\nWrite clearly.\n", encoding="utf-8")
    monkeypatch.setattr("adteam.agents.factory.playbooks_dir", lambda: d)
    return d


def test_playbook_proposal_approve_applies_diff_and_commits(settings, playbook_dir):
    subprocess.run(["git", "init", "-q"], cwd=playbook_dir.parent, check=True)
    subprocess.run(["git", "config", "user.email", "t@t"], cwd=playbook_dir.parent, check=True)
    subprocess.run(["git", "config", "user.name", "t"], cwd=playbook_dir.parent, check=True)
    subprocess.run(["git", "add", "."], cwd=playbook_dir.parent, check=True)
    subprocess.run(["git", "commit", "-qm", "init"], cwd=playbook_dir.parent, check=True)
    made = playbooks.add_proposals(settings.db_path, "c1", [
        {"role": "copywriter", "plain": "The Copywriter will open fitness ads with a question.",
         "rule": "Open fitness ads with a question."},
        {"role": "nobody", "plain": "x", "rule": "y"}, {"role": "copywriter", "plain": "", "rule": ""}])
    assert len(made) == 1 and "+- Open fitness ads with a question." in made[0]["diff"]
    done = playbooks.decide(settings.db_path, made[0]["id"], True)
    text = (playbook_dir / "copywriter.md").read_text(encoding="utf-8")
    assert "## Learned rules" in text and "- Open fitness ads with a question." in text
    assert done["status"] == "approved" and done["commit"]
    log = subprocess.run(["git", "log", "--oneline"], cwd=playbook_dir.parent, capture_output=True, text=True).stdout
    assert "Playbook (copywriter)" in log
    with pytest.raises(ValueError):
        playbooks.decide(settings.db_path, made[0]["id"], False)  # already decided


def test_rejected_proposal_leaves_playbook_alone(settings, playbook_dir):
    made = playbooks.add_proposals(settings.db_path, "c1", [{"role": "copywriter", "plain": "p", "rule": "Do X."}])
    playbooks.decide(settings.db_path, made[0]["id"], False)
    assert "Do X" not in (playbook_dir / "copywriter.md").read_text(encoding="utf-8")


def test_analyst_proposals_reach_the_queue_in_a_full_run(learn, settings, make_ctx, glowbrew, playbook_dir):
    from adteam.agents.factory import load_team

    ctx = make_ctx(glowbrew)
    ctx.team = load_team(playbook_folder=playbook_dir)
    run(ctx)
    assert any(p["role"] == "copywriter" and p["status"] == "pending"
               for p in playbooks.list_proposals(settings.db_path))


# --- API ----------------------------------------------------------------------------------------


def _api_done_campaign(client) -> str:
    from tests.test_api import _drain_worker, _product

    c = client.post("/api/campaigns", json={"product": _product()}, headers=auth()).json()
    client.post(f"/api/campaigns/{c['id']}/start", json={"mode": "autopilot", "preset": "speed",
                                                         "backend": "fake"}, headers=auth())
    _drain_worker()
    return c["id"]


def test_import_flow_through_the_api(client, tmp_path):
    cid = _api_done_campaign(client)
    t = client.get(f"/api/campaigns/{cid}/real-results/template", headers=auth())
    assert t.status_code == 200 and t.text.splitlines()[0].startswith("date,platform")
    assert client.get(f"/api/campaigns/{cid}/real-results", headers=auth()).json()["imported"] is False
    sim = client.get(f"/api/campaigns/{cid}/artifacts", headers=auth()).json()["simulation"]
    f = tmp_path / "r.csv"
    results_csv(f, sim, headers=["Reporting starts", "Channel", "Campaign name", "Ad set name", "Ad name",
                                 "Amount spent", "Impressions", "Link clicks", "Purchases", "Revenue"])
    up = client.put(f"/api/campaigns/{cid}/real-results/upload", content=f.read_bytes(),
                    headers={**auth(), "X-Filename": "r.csv"})
    assert up.status_code == 200 and up.json()["mapping"]["spend"] == "Amount spent" and not up.json()["missing"]
    bad = client.put(f"/api/campaigns/{cid}/real-results/upload", content=b"x", headers={**auth(), "X-Filename": "r.pdf"})
    assert bad.status_code == 400
    res = client.post(f"/api/campaigns/{cid}/real-results", json={}, headers=auth())
    assert res.status_code == 200 and res.json()["comparison"]["total"] > 0
    st = client.get(f"/api/campaigns/{cid}/real-results", headers=auth()).json()
    assert st["imported"] and "hypotheses" in st
    assert client.get("/api/priors", headers=auth()).json()["updates"] > 0
    lib = client.get("/api/learnings?source=real", headers=auth()).json()
    assert lib["count"] > 0 and all(x["status"] != "hypothesis" for x in lib["items"])
    lid = lib["items"][0]["id"]
    r = client.put(f"/api/learnings/{lid}", json={"retire": True}, headers=auth())
    assert r.json()["status"] == "retired"
    assert all(x["id"] != lid for x in client.get("/api/learnings", headers=auth()).json()["items"])


def test_garbage_upload_gets_a_plain_error(client):
    cid = _api_done_campaign(client)
    r = client.put(f"/api/campaigns/{cid}/real-results/upload", content=b"just one line",
                   headers={**auth(), "X-Filename": "r.csv"})
    assert r.status_code == 422 and "no rows" in r.json()["detail"]


def test_playbook_api_and_hidden_experiment_runs(client, settings, playbook_dir):
    made = playbooks.add_proposals(settings.db_path, "c1", [{"role": "copywriter", "plain": "Will do X.", "rule": "Do X."}])
    items = client.get("/api/playbook-proposals?status=pending", headers=auth()).json()["items"]
    assert items[0]["id"] == made[0]["id"] and items[0]["diff"]
    assert client.post(f"/api/playbook-proposals/{made[0]['id']}/approve", headers=auth()).json()["status"] == "approved"
    assert client.post(f"/api/playbook-proposals/{made[0]['id']}/approve", headers=auth()).status_code == 409


# --- compare, blind A/B and the experiment --------------------------------------------------------


def test_experiment_report_blind_ratings_and_recommendation(client, settings, tmp_path):
    from typer.testing import CliRunner

    from adteam import experiment as exp
    from adteam.cli import app

    shiftly = Path(__file__).resolve().parent.parent / "examples" / "shiftly.yaml"
    out = CliRunner().invoke(app, ["experiment", "--llm", "fake", "--repeats", "1", "--products", str(shiftly),
                                   "--preset", "speed", "--out", str(tmp_path / "exp")])
    assert out.exit_code == 0, out.output
    rows = exp.collect(settings.db_path)
    assert {r["team"] for r in rows} == {"lean11", "full17"} and all(r["calls"] for r in rows)
    assert all(r["critic"]["overall"] for r in rows)
    # experiment campaigns stay off Home but are reachable for Compare
    assert client.get("/api/campaigns", headers=auth()).json() == []
    allc = client.get("/api/campaigns?all=1", headers=auth()).json()
    assert len(allc) == 2
    cmp_ = client.get(f"/api/compare?ids={allc[0]['id']},{allc[1]['id']}", headers=auth()).json()["campaigns"]
    assert {c["team_preset"] for c in cmp_} == {"lean11", "full17"}
    # blind: no team labels on the pair, and a rating reveals them afterwards
    pair = client.get("/api/blind/pair", headers=auth()).json()
    assert pair["remaining"] == 1
    blob = json.dumps(pair["pair"])
    assert "lean11" not in blob and "full17" not in blob and "team_preset" not in blob
    left, right = pair["pair"]["left"]["id"], pair["pair"]["right"]["id"]
    r = client.post("/api/blind/rate", json={"left_id": left, "right_id": right, "chosen": left}, headers=auth()).json()
    assert set(r["reveal"].values()) == {"lean11", "full17"} and r["remaining"] == 0
    assert client.get("/api/blind/pair", headers=auth()).json()["pair"] is None
    md = (Path(exp.reports_dir()) / "team_experiment.md").read_text(encoding="utf-8")
    assert "Recommendation" in md and "Pipeline check only" in md and "lean11" in md
    exp_reports = client.get("/api/experiments/report", headers=auth()).json()
    assert exp_reports["recommendation"]["verdict"] == "keep" and exp_reports["ratings"] == 1
    (Path(exp.reports_dir()) / "team_experiment.md").unlink()
    (Path(exp.reports_dir()) / "team_experiment.json").unlink()


def _rts(winners: list[str], team_of: dict[str, str]):
    from adteam.storage import Rating

    ids = {t: i for i, t in team_of.items()}
    return [Rating(left_id=ids["lean11"], right_id=ids["full17"], chosen=ids[w] if w != "tie" else "tie")
            for w in winners]


def test_recommendation_changes_default_only_when_data_supports_it():
    from adteam import experiment as exp

    rows = [{"campaign_id": "a", "team": "lean11"}, {"campaign_id": "b", "team": "full17"}]
    team_of = {"a": "lean11", "b": "full17"}  # id -> team
    stats = {"lean11": {"critic": 4.0, "minutes": 30.0}, "full17": {"critic": 4.1, "minutes": 40.0}}
    inv = {v: k for k, v in team_of.items()}

    def rts(winners):
        from adteam.storage import Rating

        return [Rating(left_id="a", right_id="b", chosen=inv[w] if w != "tie" else "tie") for w in winners]

    assert exp.recommend(stats, rts(["full17"] * 3), rows)["verdict"] == "keep"  # too few ratings
    assert exp.recommend(stats, rts(["full17"] * 6 + ["lean11"]), rows)["verdict"] == "switch"
    assert exp.recommend(stats, rts(["lean11"] * 5 + ["full17"] * 2), rows)["verdict"] == "keep"
    slow = {**stats, "full17": {"critic": 4.1, "minutes": 80.0}}
    assert "as long" in exp.recommend(slow, rts(["full17"] * 7), rows)["text"]
    worse = {**stats, "full17": {"critic": 3.2, "minutes": 35.0}}
    assert "Critic" in exp.recommend(worse, rts(["full17"] * 7), rows)["text"]
    assert exp.recommend(stats, rts(["full17"] * 7), rows, "fake model")["verdict"] == "keep"


def test_learning_rows_roundtrip(settings):
    with session(settings.db_path) as s:
        s.add(Learning(statement="x"))
        s.commit()
    assert ledger.count_active(settings.db_path) == 1


def test_experiment_runs_neither_use_nor_add_learnings(learn, settings, make_ctx, glowbrew):
    ledger.add_learning(settings.db_path, "Question hooks win on short video", source="sim")
    n = ledger.count_active(settings.db_path)
    ctx = make_ctx(glowbrew)
    ctx.learn = False
    arts = run(ctx)
    assert arts["learnings"]["retrieved"] == 0 and not arts["learnings"]["applied"]
    assert ledger.count_active(settings.db_path) == n
    assert not playbooks.list_proposals(settings.db_path)
