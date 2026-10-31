"""API: auth/origin protection, campaign lifecycle with the worker logic, decisions, copy edits."""

import time

import pytest
from fastapi.testclient import TestClient

from adteam.api.server import PortBox, create_app

TOKEN = "test-token-123"


@pytest.fixture
def client():
    box = PortBox()
    box.port = 8765
    app = create_app(TOKEN, box, testing=True)
    return TestClient(app)


def auth(**extra):
    return {"Authorization": f"Bearer {TOKEN}", **extra}


def test_requires_token(client):
    assert client.get("/api/health").status_code == 401
    assert client.get("/api/health", headers={"Authorization": "Bearer nope"}).status_code == 401
    assert client.get("/api/health", headers=auth()).status_code == 200
    assert client.get(f"/api/health?token={TOKEN}").status_code == 200


def test_rejects_foreign_origin_and_host(client):
    r = client.get("/api/health", headers=auth(Origin="http://evil.example"))
    assert r.status_code == 403
    r = client.get("/api/health", headers=auth(Host="evil.example:8765"))
    assert r.status_code == 403
    r = client.get("/api/health", headers=auth(Origin="http://127.0.0.1:8765", Host="127.0.0.1:8765"))
    assert r.status_code == 200


def _product():
    return {
        "name": "GlowBrew", "one_liner": "Cold brew at home", "description": "A cold brew maker.",
        "category": "Kitchen", "target_markets": [{"country": "US", "cities": []}],
        "budget": {"amount": 3000, "currency": "USD"},
        "flight": {"start": "2026-11-16", "end": "2026-12-15"}, "brand_voice": "Warm",
    }


def _drain_worker():
    from adteam.api.worker import next_job, run_job

    for _ in range(10):
        job = next_job()
        if not job:
            return
        run_job(job)


def test_campaign_lifecycle_guided(client):
    c = client.post("/api/campaigns", json={"product": {}}, headers=auth()).json()
    assert c["status"] == "draft"
    r = client.put(f"/api/campaigns/{c['id']}", json={"product": _product()}, headers=auth())
    assert r.json()["name"] == "GlowBrew"

    r = client.post(f"/api/campaigns/{c['id']}/start",
                    json={"mode": "guided", "preset": "speed", "backend": "fake"}, headers=auth())
    assert r.status_code == 200
    _drain_worker()

    d = client.get(f"/api/campaigns/{c['id']}", headers=auth()).json()
    assert d["status"] == "needs_you" and d["decision"]["kind"] == "approve_brief"
    brief = d["decision"]["payload"]["brief"]
    brief["key_message"] = "Edited by a human"
    assert client.post(f"/api/decisions/{d['decision']['id']}",
                       json={"answer": {"approved": True, "brief": brief}}, headers=auth()).status_code == 200
    _drain_worker()

    d = client.get(f"/api/campaigns/{c['id']}", headers=auth()).json()
    assert d["decision"]["kind"] == "pick_concept"
    client.post(f"/api/decisions/{d['decision']['id']}", json={"answer": {"chosen_index": 1}}, headers=auth())
    _drain_worker()

    d = client.get(f"/api/campaigns/{c['id']}", headers=auth()).json()
    assert d["status"] == "done" and d["headline"]
    arts = client.get(f"/api/campaigns/{c['id']}/artifacts", headers=auth()).json()
    assert arts["brief"]["key_message"] == "Edited by a human"
    assert arts["concepts"]["chosen_index"] == 1
    assert "simulation" in arts and "analysis" in arts

    acts = client.get(f"/api/campaigns/{c['id']}/activity", headers=auth()).json()
    assert any(e["status"] == "needs_you" for e in acts["events"])

    # inline copy edit + undo
    plat = next(iter(arts["copy"]))
    variants = arts["copy"][plat]["variants"]
    variants[0]["headline"] = "A better headline"
    r = client.put(f"/api/campaigns/{c['id']}/copy/{plat}", json={"variants": variants}, headers=auth())
    assert r.json()["copy"]["variants"][0]["headline"] == "A better headline" and r.json()["can_undo"]
    r = client.put(f"/api/campaigns/{c['id']}/copy/{plat}", json={"undo": True}, headers=auth())
    assert r.json()["copy"]["variants"][0]["headline"] != "A better headline"


def test_cancel_while_waiting_for_decision(client):
    c = client.post("/api/campaigns", json={"product": _product()}, headers=auth()).json()
    client.post(f"/api/campaigns/{c['id']}/start", json={"mode": "guided", "preset": "speed",
                                                         "backend": "fake"}, headers=auth())
    _drain_worker()
    assert client.post(f"/api/campaigns/{c['id']}/cancel", headers=auth()).status_code == 200
    assert client.get(f"/api/campaigns/{c['id']}", headers=auth()).json()["status"] == "cancelled"


def test_demo_campaign_is_instant(client):
    t0 = time.perf_counter()
    c = client.post("/api/demo", headers=auth()).json()
    assert c["status"] == "done" and c["is_demo"]
    assert time.perf_counter() - t0 < 15
    again = client.post("/api/demo", headers=auth()).json()
    assert again["id"] == c["id"]


def test_errors_are_plain_language(client):
    r = client.get("/api/campaigns/doesnotexist", headers=auth())
    assert r.status_code == 404 and "doesn't exist" in r.json()["detail"]


def test_estimate_and_system(client):
    r = client.get("/api/estimate?preset=balanced", headers=auth()).json()
    assert r["minutes"] > 0 and r["low"] <= r["minutes"] <= r["high"]
    s = client.get("/api/system", headers=auth()).json()
    assert s["hardware"]["recommended_preset"] in ("speed", "balanced", "quality")


def test_pause_while_waiting_then_answer_still_finishes(client):
    c = client.post("/api/campaigns", json={"product": _product()}, headers=auth()).json()
    client.post(f"/api/campaigns/{c['id']}/start", json={"mode": "guided", "preset": "speed",
                                                         "backend": "fake"}, headers=auth())
    _drain_worker()
    assert client.post(f"/api/campaigns/{c['id']}/pause", headers=auth()).status_code == 200
    d = client.get(f"/api/campaigns/{c['id']}", headers=auth()).json()
    client.post(f"/api/decisions/{d['decision']['id']}", json={"answer": {"approved": True}}, headers=auth())
    _drain_worker()
    d = client.get(f"/api/campaigns/{c['id']}", headers=auth()).json()
    client.post(f"/api/decisions/{d['decision']['id']}", json={"answer": {"chosen_index": 0}}, headers=auth())
    _drain_worker()
    assert client.get(f"/api/campaigns/{c['id']}", headers=auth()).json()["status"] == "done"


def test_autopilot_runs_without_decisions_and_reports_queue(client):
    c = client.post("/api/campaigns", json={"product": _product()}, headers=auth()).json()
    client.post(f"/api/campaigns/{c['id']}/start", json={"mode": "autopilot", "preset": "speed",
                                                         "backend": "fake"}, headers=auth())
    assert client.get(f"/api/campaigns/{c['id']}", headers=auth()).json()["queue_ahead"] == 0
    _drain_worker()
    d = client.get(f"/api/campaigns/{c['id']}", headers=auth()).json()
    assert d["status"] == "done" and d["decision"] is None


def test_file_route_on_draft_is_404(client):
    c = client.post("/api/campaigns", json={"product": {}}, headers=auth()).json()
    assert client.get(f"/api/campaigns/{c['id']}/file?path=brief.md", headers=auth()).status_code == 404
    assert client.get("/api/health?token=t%C3%A9st").status_code == 401


def _done_campaign(client):
    c = client.post("/api/campaigns", json={"product": _product()}, headers=auth()).json()
    client.post(f"/api/campaigns/{c['id']}/start", json={"mode": "autopilot", "preset": "speed",
                                                         "backend": "fake"}, headers=auth())
    _drain_worker()
    return c["id"]


def test_export_needs_compliance_ticks_then_works(client):
    cid = _done_campaign(client)
    arts = client.get(f"/api/campaigns/{cid}/artifacts", headers=auth()).json()
    need = [x for x in arts["compliance"]["checks"] if x["needs_human"]]
    if need:
        r = client.get(f"/api/campaigns/{cid}/export/zip", headers=auth())
        assert r.status_code == 409 and "tick" in r.json()["detail"]
        for x in need:
            client.put(f"/api/campaigns/{cid}/compliance/{x['id']}", json={"ticked": True}, headers=auth())
    r = client.get(f"/api/campaigns/{cid}/export/zip", headers=auth())
    assert r.status_code == 200 and r.headers["content-type"] == "application/zip"
    import io
    import zipfile

    names = zipfile.ZipFile(io.BytesIO(r.content)).namelist()
    assert "report.html" in names and "media_plan.csv" in names and not any(n.startswith("_state") for n in names)


def test_asset_status_text_edit_and_new_version(client):
    cid = _done_campaign(client)
    r = client.put(f"/api/campaigns/{cid}/assets/meta/0", json={"status": "approved"}, headers=auth())
    assert r.json()["asset_status"] == {"meta:0": "approved"}
    r = client.put(f"/api/campaigns/{cid}/text", json={"key": "pr_kit.headline", "value": "New headline"}, headers=auth())
    assert r.json()["can_undo"]
    arts = client.get(f"/api/campaigns/{cid}/artifacts", headers=auth()).json()
    assert arts["pr_kit"]["headline"] == "New headline"
    r = client.put(f"/api/campaigns/{cid}/text", json={"key": "pr_kit.headline", "undo": True}, headers=auth())
    assert r.json()["value"] != "New headline"
    assert client.put(f"/api/campaigns/{cid}/text", json={"key": "brief.objective", "value": "x"},
                      headers=auth()).status_code == 400
    plat = next(iter(arts["copy"]))
    n = len(arts["copy"][plat]["variants"])
    job = client.post(f"/api/campaigns/{cid}/variants/{plat}", headers=auth()).json()["job_id"]
    _drain_worker()
    assert client.get(f"/api/campaigns/{cid}/jobs/{job}", headers=auth()).json()["status"] == "done"
    arts = client.get(f"/api/campaigns/{cid}/artifacts", headers=auth()).json()
    assert len(arts["copy"][plat]["variants"]) == n + 1
    assert isinstance(arts["copy"][plat]["variants"][-1], dict) and arts["copy"][plat]["variants"][-1]["hook"]
    # and exports still work with the new version in place
    for x in arts["compliance"]["checks"]:
        if x["needs_human"]:
            client.put(f"/api/campaigns/{cid}/compliance/{x['id']}", json={"ticked": True}, headers=auth())
    assert client.get(f"/api/campaigns/{cid}/export/zip", headers=auth()).status_code == 200


def test_team_endpoint_marks_all_agents_active(client):
    for preset in ("lean11", "full17"):
        r = client.get(f"/api/team?preset={preset}", headers=auth())
        assert r.status_code == 200 and all(a["active"] for a in r.json()["agents"])


def test_hand_edit_with_banned_word_blocks_export(client):
    cid = _done_campaign(client)
    arts = client.get(f"/api/campaigns/{cid}/artifacts", headers=auth()).json()
    for x in arts["compliance"]["checks"]:
        if x["needs_human"]:
            client.put(f"/api/campaigns/{cid}/compliance/{x['id']}", json={"ticked": True}, headers=auth())
    assert client.get(f"/api/campaigns/{cid}/export/zip", headers=auth()).status_code == 200
    plat = next(iter(arts["copy"]))
    v = arts["copy"][plat]["variants"]
    v[0]["headline"] = "Guaranteed results"  # an absolute claim typed in by a human
    client.put(f"/api/campaigns/{cid}/copy/{plat}", json={"variants": v}, headers=auth())
    r = client.get(f"/api/campaigns/{cid}/export/zip", headers=auth())
    assert r.status_code == 409
    arts = client.get(f"/api/campaigns/{cid}/artifacts", headers=auth()).json()
    assert any("Guaranteed" in x["detail"] for x in arts["compliance"]["checks"] if x["status"] != "pass")


def test_whatif_resimulates_instantly_and_saves_nothing(client):
    cid = _done_campaign(client)
    saved = client.get(f"/api/campaigns/{cid}/artifacts", headers=auth()).json()["simulation"]
    plats = list(saved["meta"]["shares"])
    t0 = time.perf_counter()
    r = client.post(f"/api/campaigns/{cid}/whatif", headers=auth(),
                    json={"shares": {plats[0]: 0.9}, "budget": 9000, "days": 40})
    assert r.status_code == 200 and time.perf_counter() - t0 < 1.5
    alt = r.json()
    assert alt["meta"]["what_if"] and alt["meta"]["days"] == 40 and alt["meta"]["budget"] == 9000
    assert alt["meta"]["shares"][plats[0]] > saved["meta"]["shares"][plats[0]]
    assert alt["creative"]["panel"] == saved["creative"]["panel"]  # same AI judgements, no new call
    again = client.get(f"/api/campaigns/{cid}/artifacts", headers=auth()).json()["simulation"]
    assert again["meta"]["budget"] == saved["meta"]["budget"] and not again["meta"].get("what_if")
    bad = client.post(f"/api/campaigns/{cid}/whatif", headers=auth(), json={"budget": "lots"})
    assert bad.status_code == 422 and "sliders" in bad.json()["detail"]
