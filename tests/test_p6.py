"""P6 video: timeline, rendering, voice, captions, RTL, guardrails, sketch tier, fal + spend cap."""

from __future__ import annotations

import json
from pathlib import Path

import httpx
import numpy as np
import pytest

from adteam.llm.base import SpendCapError
from adteam.llm.fake import _C, _storyboard
from adteam.video import assemble as A
from adteam.video import frames as F
from adteam.video import models, spend, tts
from adteam.video.guard import GuardrailError, check_prompt
from adteam.video.render import render_campaign, render_video


@pytest.fixture
def sb(glowbrew):
    return _storyboard(_C({"product": glowbrew.model_dump(), "platform": "tiktok"}))


def _secs(path: Path) -> float:
    import imageio_ffmpeg

    return imageio_ffmpeg.count_frames_and_secs(str(path))[1]


def test_timeline_fits_15_30_and_never_cuts_the_voice():
    scenes = [{"duration_s": 2, "voiceover": "a b c d e f g h", "on_screen_text": "x"}] * 3
    tl = A.build_timeline(scenes, [4.0, 1.0, 0.0])
    assert A.MIN_S - 1e-6 <= tl.total <= A.MAX_S + 1e-6
    for st in tl.scenes:
        assert st.duration >= st.voice_s + A.VOICE_LEAD_S
        assert all(st.start <= c.start < c.end <= st.end + 1e-6 for c in st.cues)
    long = A.build_timeline([{"duration_s": 10, "voiceover": "w " * 20}] * 6, [6.0] * 6)
    # slack is squeezed but the voice never is (render.py speeds the voice up to fit 30 s)
    assert long.total == pytest.approx(6 * (6 + A.VOICE_LEAD_S + 0.3) + A.END_CARD_S, abs=0.05)
    assert all(s.duration >= 6.0 for s in long.scenes)


def test_edl_pace_and_transition_are_followed():
    scenes = [{"duration_s": 5, "voiceover": "", "transition": "cut"}] * 4
    edl = {"decisions": [{"scene_index": 1, "pace": "fast", "transition": "slide"},
                         {"scene_index": 2, "pace": "slow", "transition": "fade"}]}
    tl = A.build_timeline(scenes, [0.0] * 4, edl)
    assert [s.transition for s in tl.scenes] == ["cut", "slide", "fade", "cut"]
    assert tl.scenes[1].duration < tl.scenes[0].duration < tl.scenes[2].duration


def test_render_captions_only_three_formats(settings, glowbrew, sb, tmp_path):
    m = render_video(settings, tmp_path, glowbrew, sb)
    assert m["status"] == "rendered" and m["voice_mode"] == "captions_only_no_voice"
    assert {v["format"] for v in m["videos"]} == {"9:16", "1:1", "16:9"}
    for v in m["videos"]:
        assert (tmp_path / v["path"]).stat().st_size > 1000
        assert (tmp_path / v["thumb"]).exists()
        assert 15 <= _secs(tmp_path / v["path"]) <= 30.5
    vtt = (tmp_path / m["captions"]).read_text(encoding="utf-8")
    assert vtt.startswith("WEBVTT") and "Meet GlowBrew" in vtt
    assert json.loads((tmp_path / "creative/video/video.json").read_text())["duration_s"] == m["duration_s"]


def test_render_with_voice_syncs_scenes_to_audio(settings, glowbrew, sb, tmp_path, monkeypatch):
    lens = {}

    def fake_synth(_st, text, _lang, speed=1.0, engine=None):
        n = int(tts.SR * (0.3 + 0.35 * len(text.split())) / speed)
        lens[text] = n / tts.SR
        return tts.Voiceover(np.sin(np.arange(n) / 9).astype(np.float32) * 0.3, n / tts.SR)

    monkeypatch.setattr(tts, "engine_for", lambda *_: "kokoro")
    monkeypatch.setattr(tts, "synth", fake_synth)
    m = render_video(settings, tmp_path, glowbrew, sb)
    assert m["voice_mode"] == "kokoro" and (tmp_path / m["voiceover"]).exists()
    for scene, st in zip(sb["scenes"], m["scenes"], strict=True):
        assert st["voice_s"] == pytest.approx(lens[scene["voiceover"]], abs=0.01)
        assert st["duration"] >= st["voice_s"]
        assert st["cues"][0][0] >= st["start"] and st["cues"][-1][1] <= st["start"] + st["duration"] + 0.01


def test_arabic_without_piper_voice_is_captions_only_and_rtl_text_is_shaped(settings, glowbrew, sb, tmp_path):
    p = glowbrew.model_copy(update={"languages": ["ar"]})
    m = render_video(settings, tmp_path, p, {**sb, "scenes": [{**s, "voiceover": "قهوة باردة في البيت"} for s in sb["scenes"]]})
    assert m["voice_mode"] == "captions_only_no_voice"  # Kokoro has no Arabic; the Piper add-on isn't installed
    q = glowbrew.model_copy(update={"languages": ["ja"]})
    assert render_video(settings, tmp_path / "ja", q, sb)["voice_mode"] == "captions_only_language"
    ar = "قهوة باردة"
    assert F.is_rtl(ar) and F.visual_line(ar) != ar  # reshaped + reordered for Pillow
    assert F.text_block(ar, 40, 400) is not None


def test_user_photos_come_first(settings, glowbrew, sb, tmp_path):
    from PIL import Image

    (tmp_path / "inputs").mkdir()
    Image.new("RGB", (300, 200), (200, 50, 50)).save(tmp_path / "inputs" / "p.jpg")
    p = glowbrew.model_copy(deep=True)
    p.assets.product_images = ["inputs/p.jpg"]
    m = render_video(settings, tmp_path, p, sb)
    assert m["visuals"] == ["photo"] * len(sb["scenes"])


def test_celebrity_in_a_video_is_blocked(settings, glowbrew, sb, tmp_path):
    bad = {**sb, "scenes": [{**sb["scenes"][0], "visual": "Taylor Swift holds the cup"}] + sb["scenes"][1:]}
    v = render_campaign(settings, tmp_path, glowbrew, {"storyboard": bad})
    assert v["status"] == "blocked" and "taylor swift" in v["names"]
    assert not list((tmp_path / "creative" / "video").glob("*.mp4"))
    with pytest.raises(GuardrailError):
        check_prompt("a celebrity lookalike drinks coffee")
    check_prompt("A generic person (no real or famous person) drinks coffee")  # negated: fine


def test_sketch_guard_runs_before_any_model(settings, tmp_path):
    from adteam.video import sketch

    with pytest.raises(GuardrailError):
        sketch.generate(settings, "Elon Musk at a desk", tmp_path / "s.png")
    assert not sketch.available(settings)  # off by default and not downloaded


def test_sketch_label_is_stamped():
    from PIL import Image

    img = F.stamp_sketch(Image.new("RGB", (512, 768), (0, 0, 0)))
    px = np.asarray(img)
    assert (px[..., 0] > 150).sum() > 500  # the red "SKETCH - NOT FINAL" tag is there


def test_fal_refused_at_zero_cap_and_runs_with_mock(settings, sb, tmp_path):
    from adteam.video.adapters import fal

    p = fal.plan(settings, sb, clips=True)
    assert p["cost_usd"] > 0 and p["prompts"] and "Only the scene descriptions" in p["sends"]
    with pytest.raises(SpendCapError):
        fal.run(settings, sb, tmp_path, clips=False, confirmed_usd=99, client=httpx.Client())

    st = settings.model_copy(update={"max_spend_usd": 5.0})
    calls = []

    def handler(req: httpx.Request) -> httpx.Response:
        calls.append(req.url.path)
        u = str(req.url)
        if req.method == "POST":
            return httpx.Response(200, json={"request_id": "r", "status_url": u + "/status", "response_url": u + "/res"})
        if u.endswith("/status"):
            return httpx.Response(200, json={"status": "COMPLETED"})
        if u.endswith("/res"):
            return httpx.Response(200, json={"images": [{"url": "https://cdn.test/a.jpg"}]})
        return httpx.Response(200, content=b"\xff\xd8jpeg")

    client = httpx.Client(transport=httpx.MockTransport(handler))
    cheap = fal.plan(st, sb, clips=False)["cost_usd"]
    with pytest.raises(SpendCapError):  # confirmed less than the real price
        fal.run(st, sb, tmp_path, clips=False, confirmed_usd=cheap / 10, client=client)
    out = fal.run(st, sb, tmp_path, clips=False, confirmed_usd=cheap, client=client)
    assert len(out) == len(sb["scenes"]) and all(Path(v["still"]).exists() for v in out.values())
    assert spend.ledger(st)["total_usd"] == pytest.approx(cheap, abs=1e-6)
    assert any("flux" in c for c in calls)


def test_spend_cap_counts_what_was_spent(settings):
    st = settings.model_copy(update={"max_spend_usd": 1.0})
    spend.check(st, 0.9)
    spend.record(st, 0.9, "x")
    with pytest.raises(SpendCapError):
        spend.check(st, 0.2)


def test_model_download_resumes_and_verifies(settings, monkeypatch):
    pack = models.ModelPack("t", "t", "https://dl.test/", (("a.bin", 6), ("b/c.txt", 0)), "MIT", "test")
    monkeypatch.setitem(models.PACKS, "t", pack)
    part = pack.path(settings) / "a.bin.part"
    part.parent.mkdir(parents=True)
    part.write_bytes(b"abc")
    seen = []

    def handler(req):
        seen.append(req.headers.get("range"))
        if req.url.path.endswith("a.bin"):
            return httpx.Response(206, content=b"def")
        return httpx.Response(200, content=b"hello")

    evs = list(models.download(settings, "t", client=httpx.Client(transport=httpx.MockTransport(handler))))
    assert evs[-1]["status"] == "success" and pack.installed(settings)
    assert (pack.path(settings) / "a.bin").read_bytes() == b"abcdef" and seen[0] == "bytes=3-"


def test_pipeline_renders_video_and_report_mentions_it(make_ctx, glowbrew, settings):
    import uuid

    from adteam.campaign import load_artifacts, open_checkpointer, run_campaign

    ctx = make_ctx(glowbrew, team="full17")  # full17: the Video Producer's EDL drives the edit
    run_campaign(ctx, uuid.uuid4().hex, open_checkpointer(settings.checkpoint_path))
    a = load_artifacts(ctx.campaign_dir)
    assert a["video"]["status"] == "rendered"
    assert (ctx.campaign_dir / a["video"]["videos"][0]["path"]).exists()
    assert (ctx.campaign_dir / "creative/video/edit_decisions.json").exists()
    assert "Video:" in (ctx.campaign_dir / "report.html").read_text(encoding="utf-8")


def test_video_api_make_again_final_plan_and_photos(settings):
    from io import BytesIO

    from fastapi.testclient import TestClient
    from PIL import Image

    from adteam.api.server import PortBox, create_app
    from adteam.api.worker import next_job, run_job

    box = PortBox()
    box.port = 8765
    client = TestClient(create_app("t", box, testing=True))
    h = {"Authorization": "Bearer t"}
    c = client.post("/api/demo", headers=h).json()
    arts = client.get(f"/api/campaigns/{c['id']}/artifacts", headers=h).json()
    v = arts["video"]
    assert v["status"] == "rendered"
    r = client.get(f"/api/campaigns/{c['id']}/file?path={v['videos'][0]['path']}&token=t")  # <video src>
    assert r.status_code == 200 and r.headers["content-type"] == "video/mp4"

    assert client.get("/api/video/models", headers=h).json()["voice"]["installed"] is False
    assert client.post(f"/api/campaigns/{c['id']}/video", headers=h, json={"sketches": True}).status_code == 409

    plan = client.get(f"/api/campaigns/{c['id']}/video/final-plan?clips=true", headers=h).json()
    assert plan["cost_usd"] > 0 and "$0" in plan["blocked"]
    r = client.post(f"/api/campaigns/{c['id']}/video/final", headers=h,
                    json={"clips": True, "confirmed_usd": plan["cost_usd"]})
    assert r.status_code == 409  # spending limit is $0

    buf = BytesIO()
    Image.new("RGB", (64, 64), (10, 120, 60)).save(buf, "PNG")
    r = client.put(f"/api/campaigns/{c['id']}/photos", headers={**h, "X-Filename": "me.png"}, content=buf.getvalue())
    assert r.status_code == 200 and len(r.json()["product_images"]) == 1
    assert client.put(f"/api/campaigns/{c['id']}/photos", headers={**h, "X-Filename": "x.png"},
                      content=b"nope").status_code == 400

    job = client.post(f"/api/campaigns/{c['id']}/video", headers=h, json={}).json()
    assert client.post(f"/api/campaigns/{c['id']}/video", headers=h, json={}).json() == job  # no duplicates
    run_job(next_job())
    st = client.get(f"/api/campaigns/{c['id']}/jobs/{job['job_id']}", headers=h).json()
    assert st["status"] == "done", st
    v2 = client.get(f"/api/campaigns/{c['id']}/artifacts", headers=h).json()["video"]
    assert set(v2["visuals"]) == {"photo"}
