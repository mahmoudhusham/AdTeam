"""P7: Settings (team default, tiers, keys), paid-run confirmation, backup/restore, diagnostics,
tracker, notifications, Piper fallback voice, cloud voice, AI-engine installer, user guide."""

from __future__ import annotations

import io
import json
import threading
import wave
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import httpx
import numpy as np
import pytest
from fastapi.testclient import TestClient

from adteam.api.server import PortBox, create_app
from tests.test_api import _drain_worker, _product

TOKEN = "test-token-123"
H = {"Authorization": f"Bearer {TOKEN}"}


@pytest.fixture
def client():
    box = PortBox()
    box.port = 8765
    return TestClient(create_app(TOKEN, box, testing=True))


def _settings():
    from adteam.config import get_settings

    get_settings.cache_clear()
    return get_settings()


# --- team default ----------------------------------------------------------------------


def test_new_campaigns_use_the_settings_team(client):
    assert client.get("/api/settings", headers=H).json()["team_preset"] == "lean11"
    c1 = client.post("/api/campaigns", json={"product": _product()}, headers=H).json()
    assert c1["team_preset"] == "lean11"
    r = client.put("/api/settings", json={"team_preset": "full17"}, headers=H)
    assert r.status_code == 200 and r.json()["team_preset"] == "full17"
    saved = json.loads((_settings().app_data_dir / "settings.json").read_text(encoding="utf-8"))
    assert saved["team_preset"] == "full17"  # the one-line switch documented in BUILD_LOG
    c2 = client.post("/api/campaigns", json={"product": _product()}, headers=H).json()
    assert c2["team_preset"] == "full17"
    assert client.get("/api/team", headers=H).json()["preset"] == "full17"
    assert client.put("/api/settings", json={"team_preset": "best"}, headers=H).status_code == 400


def test_custom_team_is_validated_and_used(client):
    from adteam.agents.factory import ROLES, team_for

    bad = {"everyone": {"title": "Everyone", "roles": ["copywriter"], "tier": "worker"}}
    r = client.put("/api/settings", json={"custom_team": bad}, headers=H)
    assert r.status_code == 400 and "not covered" in r.json()["detail"]
    llm_roles = [x for x in ROLES if x not in ("marketing_ops", "video_producer")]
    good = {"thinkers": {"title": "Thinkers", "roles": llm_roles[:6], "tier": "strategic"},
            "doers": {"title": "Doers", "roles": llm_roles[6:], "tier": "worker"}}
    r = client.put("/api/settings", json={"custom_team": good, "team_preset": "custom"}, headers=H)
    assert r.status_code == 200
    team = team_for(_settings())
    assert team.preset == "custom" and set(team.agents) == {"thinkers", "doers"}
    assert team.code_roles == ["marketing_ops", "video_producer"]
    out = client.get("/api/team?preset=custom", headers=H).json()
    assert [a["id"] for a in out["agents"]] == ["thinkers", "doers"]


def test_custom_team_runs_the_whole_pipeline(client):
    from adteam.agents.factory import ROLES

    llm_roles = [x for x in ROLES if x not in ("marketing_ops", "video_producer")]
    good = {"a": {"title": "Team A", "roles": llm_roles[:8], "tier": "strategic"},
            "b": {"title": "Team B", "roles": llm_roles[8:], "tier": "worker"}}
    client.put("/api/settings", json={"custom_team": good, "team_preset": "custom"}, headers=H)
    c = client.post("/api/campaigns", json={"product": _product()}, headers=H).json()
    client.post(f"/api/campaigns/{c['id']}/start", json={"mode": "autopilot", "preset": "speed",
                                                         "backend": "fake"}, headers=H)
    _drain_worker()
    d = client.get(f"/api/campaigns/{c['id']}", headers=H).json()
    assert d["status"] == "done"
    from pathlib import Path

    frozen = json.loads((Path(d["folder"]) / "_state" / "custom_team.json").read_text(encoding="utf-8"))
    assert set(frozen) == {"a", "b"}  # editing Settings -> Team later can't change this campaign


def test_settings_tiers_video_and_folders(client, tmp_path):
    r = client.put("/api/settings", json={
        "strategic": {"provider": "anthropic", "model": "claude-x"},
        "video": {"quality": "draft", "formats": ["9:16"], "sketches": True},
        "notifications": False, "campaigns_dir": str(tmp_path / "elsewhere"),
    }, headers=H)
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["strategic"] == {"provider": "anthropic", "model": "claude-x", "base_url": None}
    assert j["video"]["formats"] == ["9:16"] and j["video"]["voice"] is True
    assert j["notifications"] is False and (tmp_path / "elsewhere").is_dir()  # env var wins over the saved folder here
    saved = json.loads((_settings().app_data_dir / "settings.json").read_text(encoding="utf-8"))
    assert saved["campaigns_dir"].endswith("elsewhere")
    assert client.put("/api/settings", json={"video": {"formats": []}}, headers=H).status_code == 400
    assert client.put("/api/settings", json={"max_spend_usd": -1}, headers=H).status_code == 400
    assert client.put("/api/settings", json={"strategic": {"provider": "skynet"}}, headers=H).status_code == 400


def test_keys_are_never_returned_and_not_plain_text(client, monkeypatch):
    monkeypatch.delenv("FAL_KEY", raising=False)
    r = client.put("/api/settings/keys", json={"FAL_KEY": "fal-secret-123456"}, headers=H)
    assert r.status_code == 200
    assert "fal-secret" not in r.text and r.json()["keys"]["FAL_KEY"]["set"] is True
    import os
    import sys

    assert os.environ["FAL_KEY"] == "fal-secret-123456"  # providers read it from the environment
    raw = (_settings().app_data_dir / "secrets.json").read_text(encoding="utf-8")
    assert "fal-secret" not in raw
    if sys.platform == "win32":
        import base64

        assert b"fal-secret" not in base64.b64decode(json.loads(raw)["FAL_KEY"])  # DPAPI
    client.put("/api/settings/keys", json={"FAL_KEY": ""}, headers=H)
    assert "FAL_KEY" not in os.environ
    assert client.put("/api/settings/keys", json={"PASSWORD": "x"}, headers=H).status_code == 400


# --- paid run: cost first, then a yes --------------------------------------------------


def test_paid_model_run_needs_cap_and_confirmation(client, monkeypatch):
    monkeypatch.setenv("ADTEAM_STRATEGIC__PROVIDER", "anthropic")
    monkeypatch.setenv("ADTEAM_STRATEGIC__MODEL", "claude-test")
    _settings()
    c = client.post("/api/campaigns", json={"product": _product()}, headers=H).json()
    start = f"/api/campaigns/{c['id']}/start"
    r = client.post(start, json={"mode": "autopilot", "preset": "speed"}, headers=H)
    assert r.status_code == 409 and "$0" in r.json()["detail"]
    client.put("/api/settings", json={"max_spend_usd": 5}, headers=H)
    r = client.post(start, json={"mode": "autopilot", "preset": "speed"}, headers=H)
    assert r.status_code == 402
    d = r.json()["detail"]
    assert d["needs_confirmation"] and 0 < d["usd"] < 5
    r = client.post(start, json={"mode": "autopilot", "preset": "speed", "confirmed_usd": d["usd"]},
                    headers=H)
    assert r.status_code == 200
    from adteam.video import spend

    assert spend.ledger(_settings())["total_usd"] == pytest.approx(d["usd"])


# --- backup / restore / diagnostics / tracker ------------------------------------------


def test_backup_and_restore_round_trip(client, tmp_path, monkeypatch):
    c = client.post("/api/demo", headers=H).json()
    folder = client.get(f"/api/campaigns/{c['id']}", headers=H).json()["folder"]
    client.put("/api/settings", json={"team_preset": "full17"}, headers=H)
    r = client.get("/api/backup", headers=H)
    assert r.status_code == 200 and r.headers["content-type"] == "application/zip"
    z = zipfile.ZipFile(io.BytesIO(r.content))
    names = z.namelist()
    assert "adteam-backup.json" in names and "appdata/adteam.db" in names
    assert "appdata/settings.json" in names and any(n.startswith("campaigns/") for n in names)
    assert not any("secrets" in n or "models/" in n for n in names)

    # A fresh computer: new app data and campaigns folders.
    monkeypatch.setenv("ADTEAM_APP_DATA_DIR", str(tmp_path / "new_app"))
    monkeypatch.setenv("ADTEAM_CAMPAIGNS_DIR", str(tmp_path / "new_camps"))
    _settings()
    fresh = TestClient(create_app(TOKEN, PortBox(), testing=True))
    assert fresh.get("/api/campaigns", headers=H).json() == []
    r = fresh.put("/api/restore", content=r.content, headers=H)
    assert r.status_code == 200, r.text
    camps = fresh.get("/api/campaigns", headers=H).json()
    assert [x["id"] for x in camps] == [c["id"]]
    restored = fresh.get(f"/api/campaigns/{c['id']}", headers=H).json()["folder"]
    assert restored.startswith(str(tmp_path / "new_camps")) and restored != folder
    assert fresh.get(f"/api/campaigns/{c['id']}/artifacts", headers=H).status_code == 200
    assert fresh.get("/api/settings", headers=H).json()["team_preset"] == "full17"
    assert fresh.put("/api/restore", content=b"not a zip", headers=H).status_code == 400


def test_diagnostics_hide_keys_and_tokens(client, monkeypatch):
    import logging

    monkeypatch.setenv("OPENAI_API_KEY", "sk-supersecretvalue123")
    from adteam.maintenance import diagnostics, setup_logging

    st = _settings()
    setup_logging(st, "test")
    logging.getLogger("x").info("opened http://127.0.0.1:1/?token=abcdef123456 with sk-supersecretvalue123")
    for h in logging.getLogger().handlers:
        h.flush()
    text = client.get("/api/diagnostics", headers=H).text
    assert "AdTeam" in text and "Cloud keys set: OPENAI_API_KEY" in text
    assert "supersecret" not in text and "abcdef123456" not in text
    assert diagnostics(st)


def test_tracker_lists_logged_campaigns(client, tmp_path):
    assert client.get("/api/tracker/runs", headers=H).json()["runs"] == []
    from adteam.experiments import log_campaign
    from adteam.product import Product

    (tmp_path / "c").mkdir()
    rid = log_campaign(_settings().app_data_dir, tmp_path / "c", Product.model_validate(_product()),
                       {"simulation": {"total": {"clicks": {"p10": 1, "p50": 2, "p90": 3}}}},
                       preset="speed", team="lean11", mode="autopilot", llm_name="test")
    runs = client.get("/api/tracker/runs", headers=H).json()["runs"]
    assert runs[0]["run_id"] == rid and runs[0]["params"]["team"] == "lean11"
    assert runs[0]["metrics"]["total_clicks_p50"] == 2


# --- notifications ---------------------------------------------------------------------


def test_notifications_on_needs_you_and_done(client, monkeypatch):
    from adteam import notify

    monkeypatch.setenv("ADTEAM_NOTIFICATIONS", "false")  # never pop real toasts from tests
    _settings()
    notify.sent.clear()
    c = client.post("/api/campaigns", json={"product": _product()}, headers=H).json()
    client.post(f"/api/campaigns/{c['id']}/start", json={"mode": "guided", "preset": "speed",
                                                         "backend": "fake"}, headers=H)
    _drain_worker()
    assert notify.sent and notify.sent[-1][0] == "AdTeam needs you"
    d = client.get(f"/api/campaigns/{c['id']}", headers=H).json()
    while d.get("decision"):
        dec = d["decision"]
        ans = {"answer": {"approved": True} if dec["kind"] == "approve_brief" else {"chosen_index": 0}}
        client.post(f"/api/decisions/{dec['id']}", json=ans, headers=H)
        _drain_worker()
        d = client.get(f"/api/campaigns/{c['id']}", headers=H).json()
    assert d["status"] == "done"
    assert notify.sent[-1][0] == "Your campaign is ready"


# --- voices ----------------------------------------------------------------------------


def test_piper_id_rule_and_fallback_engine(settings, monkeypatch):
    from adteam.video import models, tts

    m = {"^": [1], "$": [2], "_": [0], "a": [5], "b": [6]}
    assert tts.piper_ids("ab?", m) == [1, 0, 5, 0, 6, 0, 2]
    assert tts.engine_for(settings, "ar") is None and tts.has_any_voice("ar")
    pack = models.PIPER["ar"]
    d = pack.path(settings)
    d.mkdir(parents=True)
    (d / pack.files[0][0]).write_bytes(b"x" * pack.files[0][1])
    (d / pack.files[1][0]).write_text("{}", encoding="utf-8")
    assert tts.engine_for(settings, "ar") == "piper" and tts.engine_for(settings, "ar-SA") == "piper"
    monkeypatch.setattr(tts, "_piper_synth", lambda *_: (np.ones(22050, np.float32) * 0.1, 22050))
    v = tts.synth(settings, "مرحبا", "ar")
    assert v.seconds == pytest.approx(1.0, abs=0.01)
    assert models.status(settings)["piper"]["ar"]["installed"] is True


def test_kokoro_failure_falls_back_to_piper(settings, monkeypatch):
    from adteam.video import tts

    monkeypatch.setattr(tts, "piper_ready", lambda *_: True)

    def broken(_s):
        raise RuntimeError("kokoro broke")

    monkeypatch.setattr(tts, "_kokoro", broken)
    monkeypatch.setattr(tts, "_piper_synth", lambda *_: (np.ones(16000, np.float32) * 0.1, 16000))
    assert tts.synth(settings, "Hello", "en", engine="kokoro").seconds == pytest.approx(1.0, abs=0.01)


def _wav(seconds: float = 0.5, sr: int = 24000) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(np.zeros(int(sr * seconds), "<i2").tobytes())
    return buf.getvalue()


def test_cloud_voice_respects_the_cap(monkeypatch):
    from adteam.llm.base import SpendCapError
    from adteam.video import spend
    from adteam.video.adapters import cloud_tts

    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    monkeypatch.setenv("ADTEAM_VIDEO__CLOUD_VOICE", "true")
    st = _settings()
    assert not cloud_tts.usable(st)  # cap is $0
    with pytest.raises(SpendCapError):
        cloud_tts.synth(st, "Hello there")
    monkeypatch.setenv("ADTEAM_MAX_SPEND_USD", "1")
    st = _settings()
    assert cloud_tts.usable(st)
    sent = {}

    def handler(req: httpx.Request) -> httpx.Response:
        sent.update(json.loads(req.content))
        return httpx.Response(200, content=_wav())

    audio, sr = cloud_tts.synth(st, "Hello there", client=httpx.Client(transport=httpx.MockTransport(handler)))
    assert sr == 24000 and len(audio) == 12000 and sent["input"] == "Hello there"
    assert spend.ledger(st)["total_usd"] > 0


# --- first run: AI engine installer, user guide ----------------------------------------


class _Installer(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_HEAD(self):
        self.send_response(200)
        self.send_header("Content-Length", str(3_000_000))
        self.end_headers()

    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-Length", str(3_000_000))
        self.end_headers()
        self.wfile.write(b"MZ" + b"\0" * (3_000_000 - 2))


def test_engine_installer_downloads_with_progress(client, monkeypatch):
    srv = ThreadingHTTPServer(("127.0.0.1", 0), _Installer)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        monkeypatch.setenv("ADTEAM_OLLAMA_INSTALLER_URL", f"http://127.0.0.1:{srv.server_port}/OllamaSetup.exe")
        monkeypatch.setenv("ADTEAM_OLLAMA_INSTALLER_LAUNCH", "false")
        st = _settings()
        assert client.get("/api/ollama/installer-info", headers=H).json()["size_mb"] == 3
        with client.stream("GET", "/api/ollama/install", headers=H) as r:
            events = [json.loads(line[5:]) for line in r.iter_lines() if line.startswith("data:")]
        assert events[-1]["status"] == "success" and events[-1]["launched"] is False
        assert any(e.get("percent") for e in events[:-1])
        assert (st.app_data_dir / "downloads" / "OllamaSetup.exe").stat().st_size == 3_000_000
    finally:
        srv.shutdown()


def test_user_guide_is_served_in_app(client):
    r = client.get("/api/help/guide", headers=H)
    assert r.status_code == 200 and r.text.startswith("# ")
    assert client.get("/api/help/image/..%2Fsecrets.png", headers=H).status_code == 404


def test_launcher_finds_no_running_copy():
    from desktop.launch import _running_copy

    assert _running_copy() is None
