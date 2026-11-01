"""Tier 1 (§7): fal.ai stills and image-to-video clips per scene. Off by default.

Flow: ``plan()`` lists exactly what would be sent and what it costs (shown on the GUI's
confirmation card); ``run()`` re-checks the spending cap, calls fal's queue API and saves the
results next to the campaign. Prompts only: the user's own photos are never uploaded.
"""

from __future__ import annotations

import base64
import os
import time
from pathlib import Path

import httpx

from adteam.config import Settings
from adteam.video import spend
from adteam.video.guard import check_prompt
from adteam.video.sketch import prompt_for

QUEUE = "https://queue.fal.run/"


class FalError(RuntimeError):
    pass


def has_key() -> bool:
    return bool(os.environ.get("FAL_KEY"))


def plan(settings: Settings, storyboard: dict, *, clips: bool) -> dict:
    cm = settings.cloud_media
    scenes = storyboard.get("scenes") or []
    prompts = [prompt_for(s, storyboard.get("visual_system", "")) for s in scenes]
    for p in prompts:
        check_prompt(p)
    cost = len(prompts) * cm.still_usd + (len(prompts) * cm.clip_seconds * cm.clip_usd_per_s if clips else 0)
    return {
        "provider": "fal.ai", "still_model": cm.still_model,
        "clip_model": cm.clip_model if clips else None, "clips": clips,
        "prompts": prompts, "scenes": len(prompts), "clip_seconds": cm.clip_seconds if clips else 0,
        "cost_usd": round(cost, 3), "prices_checked": cm.prices_checked,
        "spend_limit_usd": settings.max_spend_usd, "spend_left_usd": round(spend.left(settings), 2),
        "has_key": has_key(),
        "sends": "Only the scene descriptions above (text). Your photos and other files stay here.",
    }


def _call(client: httpx.Client, model: str, payload: dict, timeout_s: float = 900) -> dict:
    r = client.post(QUEUE + model, json=payload)
    r.raise_for_status()
    job = r.json()
    status_url, response_url = job["status_url"], job["response_url"]
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        st = client.get(status_url).json()
        if st.get("status") == "COMPLETED":
            return client.get(response_url).json()
        if st.get("status") in ("FAILED", "ERROR"):
            raise FalError(str(st))
        time.sleep(2)
    raise FalError("fal.ai took too long")


def _save(client: httpx.Client, url: str, out: Path) -> Path:
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(client.get(url).content)
    return out


def run(settings: Settings, storyboard: dict, folder: Path, *, clips: bool, confirmed_usd: float,
        campaign_id: str = "", client: httpx.Client | None = None) -> dict[int, dict]:
    """Generate final stills (and clips). Returns {scene index: {"still": path, "clip": path}}."""
    p = plan(settings, storyboard, clips=clips)
    if p["cost_usd"] > confirmed_usd + 1e-9:
        raise spend.SpendCapError("The price changed since you confirmed it. Check the new cost and confirm again.")
    spend.check(settings, p["cost_usd"])
    if not has_key() and client is None:
        raise FalError("Add your fal.ai key (FAL_KEY) in Settings first.")
    cm = settings.cloud_media
    own = client is None
    client = client or httpx.Client(timeout=120, headers={"Authorization": f"Key {os.environ['FAL_KEY']}"})
    out: dict[int, dict] = {}
    try:
        for i, prompt in enumerate(p["prompts"]):
            res = _call(client, cm.still_model, {"prompt": prompt, "image_size": "portrait_16_9",
                                                  "num_images": 1, "enable_safety_checker": True})
            still = _save(client, res["images"][0]["url"], folder / "creative" / "images" / f"final_scene{i + 1}.jpg")
            spend.record(settings, cm.still_usd, f"final still scene {i + 1}", campaign_id)
            out[i] = {"still": still}
            if clips:
                data = "data:image/jpeg;base64," + base64.b64encode(still.read_bytes()).decode()
                res = _call(client, cm.clip_model, {"prompt": prompt, "image_url": data,
                                                     "duration": str(cm.clip_seconds)})
                clip = _save(client, res["video"]["url"], folder / "creative" / "video" / "clips" / f"scene{i + 1}.mp4")
                spend.record(settings, cm.clip_seconds * cm.clip_usd_per_s, f"final clip scene {i + 1}", campaign_id)
                out[i]["clip"] = clip
    finally:
        if own:
            client.close()
    return out
