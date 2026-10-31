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
