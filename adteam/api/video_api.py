"""Video endpoints (P6): add-on models, voice sample, make-again, cloud final version, photos."""

from __future__ import annotations

import asyncio
import json
import threading
import uuid
from pathlib import Path
from urllib.parse import unquote

from fastapi import APIRouter, Body, HTTPException, Request
from fastapi.responses import FileResponse
from sqlmodel import col, select
from sse_starlette.sse import EventSourceResponse

from adteam.api.workspace import _camp
from adteam.campaign import load_artifacts
from adteam.config import get_settings
from adteam.llm.base import SpendCapError
from adteam.storage import Campaign, Job, session
from adteam.video import models, spend

router = APIRouter()

MAX_PHOTO = 15 * 1024 * 1024
SAMPLE_TEXT = "Hi! I'm the voice of your ads. Every word is made right here on your computer."


@router.get("/api/video/models")
def video_models():
    st = get_settings()
    return {**models.status(st), "spent_usd": spend.ledger(st)["total_usd"],
            "spend_limit_usd": st.max_spend_usd}


@router.get("/api/video/models/{key}/download")
async def download_model(key: str):
    if key not in models.PACKS:
        raise HTTPException(404, "Unknown add-on.")
    st = get_settings()
    queue: asyncio.Queue = asyncio.Queue()
    loop = asyncio.get_running_loop()

    def work():
        try:
            for d in models.download(st, key):
                loop.call_soon_threadsafe(queue.put_nowait, d)
        except Exception as e:  # noqa: BLE001
            loop.call_soon_threadsafe(queue.put_nowait, {
                "status": "error", "done": True, "detail": str(e),
                "message": "The download stopped. Check your internet connection and try again "
                           "(it continues where it left off)."})

    threading.Thread(target=work, daemon=True).start()

    async def gen():
        last = -1.0
        while True:
            d = await queue.get()
            pct = d.get("completed", 0) / max(1, d.get("total", 1))
            if d.get("done") or pct - last >= 0.005:  # ~200 updates, not one per MB
                last = pct
                yield {"data": json.dumps(d)}
            if d.get("done"):
                break

    return EventSourceResponse(gen())


@router.get("/api/video/voice-sample")
def voice_sample():
    from adteam.video import tts
    from adteam.video.render import _save_wav

    st = get_settings()
    if not models.VOICE.installed(st):
        raise HTTPException(409, "Get the voice add-on first.")
    f = st.app_data_dir / "voice_sample.wav"
    if not f.exists():
        _save_wav(f, tts.synth(st, SAMPLE_TEXT, "en").audio)
    return FileResponse(f, media_type="audio/wav")


def _camp_or_draft(cid: str) -> Campaign:
    with session(get_settings().db_path) as s:
        c = s.get(Campaign, cid)
    if not c:
        raise HTTPException(404, "That campaign doesn't exist any more.")
    return c


def _queue(cid: str, kind: str, payload: dict) -> dict:
    with session(get_settings().db_path) as s:
        busy = s.exec(select(Job).where(Job.campaign_id == cid, col(Job.kind).in_(["video", "video_final"]),
                                        col(Job.status).in_(["queued", "running"]))).first()
        if busy:
            return {"job_id": busy.id}
        job = Job(campaign_id=cid, kind=kind, thread_id=uuid.uuid4().hex, payload_json=json.dumps(payload))
        s.add(job)
        s.commit()
        return {"job_id": job.id}


def _storyboard(c: Campaign) -> dict:
    sb = load_artifacts(Path(c.folder)).get("storyboard") or {}
    if not sb.get("scenes"):
        raise HTTPException(404, "There's no storyboard to make a video from yet.")
    return sb


@router.post("/api/campaigns/{cid}/video")
def make_again(cid: str, body: dict = Body(default={})):
    c = _camp(cid)
    _storyboard(c)
    sketches = bool(body.get("sketches"))
    if sketches:
        st = get_settings()
        if not (models.SKETCH.installed(st) and models.sketch_runtime_ok()):
            raise HTTPException(409, "Get the private sketch add-on first.")
    return _queue(cid, "video", {"sketches": sketches})


@router.get("/api/campaigns/{cid}/video/final-plan")
def final_plan(cid: str, clips: bool = False):
    from adteam.video.adapters import fal
    from adteam.video.guard import GuardrailError

    c = _camp(cid)
    st = get_settings()
    try:
        p = fal.plan(st, _storyboard(c), clips=clips)
    except GuardrailError as e:
        raise HTTPException(422, str(e)) from e
    blocked = None
    try:
        spend.check(st, p["cost_usd"])
    except SpendCapError as e:
        blocked = str(e)
    if not blocked and not p["has_key"]:
        blocked = "Add your fal.ai key (FAL_KEY) first. Cloud keys move into Settings in the next version."
    return {**p, "blocked": blocked}


@router.post("/api/campaigns/{cid}/video/final")
def make_final(cid: str, body: dict = Body(...)):
    """Only after the user confirmed the exact cost shown on the card."""
    from adteam.video.adapters import fal

    c = _camp(cid)
    st = get_settings()
    clips = bool(body.get("clips"))
    p = fal.plan(st, _storyboard(c), clips=clips)
    confirmed = float(body.get("confirmed_usd") or -1)
    if confirmed + 1e-9 < p["cost_usd"]:
        raise HTTPException(409, "Please confirm the cost first.")
    try:
        spend.check(st, p["cost_usd"])
    except SpendCapError as e:
        raise HTTPException(409, str(e)) from e
    if not p["has_key"]:
        raise HTTPException(409, "Add your fal.ai key (FAL_KEY) first.")
    return _queue(cid, "video_final", {"clips": clips, "confirmed_usd": confirmed})


@router.put("/api/campaigns/{cid}/photos")
async def add_photo(cid: str, request: Request):
    """Raw image body (header X-Filename). Used first in the video (§7 visual priority)."""
    from adteam.product import Product

    c = _camp_or_draft(cid)  # the wizard adds photos to drafts
    name = Path(unquote(request.headers.get("x-filename", "photo.jpg"))).name
    suffix = Path(name).suffix.lower()
    if suffix not in (".jpg", ".jpeg", ".png", ".webp"):
        raise HTTPException(400, "Please use a JPG, PNG or WebP photo.")
    body = b""
    async for chunk in request.stream():
        body += chunk
        if len(body) > MAX_PHOTO:
            raise HTTPException(413, "That photo is too large (15 MB at most).")
    try:
        from io import BytesIO

        from PIL import Image

        Image.open(BytesIO(body)).verify()
    except Exception as e:  # noqa: BLE001
        raise HTTPException(400, "That file doesn't look like a photo.") from e
    # A draft has no campaign folder yet (it is made at Start): keep its photos in a drafts
    # folder and store the absolute path, which the video step resolves as-is.
    base = Path(c.folder) if c.folder else get_settings().campaigns_dir / "_drafts" / cid
    dest = base / "inputs" / f"{uuid.uuid4().hex[:8]}{suffix}"
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(body)
    with session(get_settings().db_path) as s:
        camp = s.get(Campaign, cid)
        p = Product.model_validate(camp.product)
        p.assets.product_images.append(dest.relative_to(base).as_posix() if c.folder else str(dest))
        camp.product_json = p.model_dump_json()
        s.add(camp)
        s.commit()
    return {"product_images": p.assets.product_images}


@router.delete("/api/campaigns/{cid}/photos")
def clear_photos(cid: str):
    from adteam.product import Product

    _camp_or_draft(cid)
    with session(get_settings().db_path) as s:
        camp = s.get(Campaign, cid)
        p = Product.model_validate(camp.product)
        p.assets.product_images = []
        camp.product_json = p.model_dump_json()
        s.add(camp)
        s.commit()
    return {"product_images": []}
