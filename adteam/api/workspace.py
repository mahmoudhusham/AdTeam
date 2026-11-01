"""Workspace endpoints (P3): compliance ticks, asset approval, edits, new versions, export."""

from __future__ import annotations

import contextlib
import json
import time
import uuid
import zipfile
from pathlib import Path
from types import SimpleNamespace

from fastapi import APIRouter, Body, HTTPException
from fastapi.responses import FileResponse

from adteam.campaign import load_artifacts, snapshot_artifacts
from adteam.config import get_settings
from adteam.outputs import slugify, write_json
from adteam.product import Product
from adteam.storage import Campaign, Job, session

router = APIRouter(prefix="/api/campaigns")

TEXT_FIELDS = {
    # dotted path in artifacts -> rewrite function name
    "pr_kit.story_angle", "pr_kit.headline", "pr_kit.press_release",
    "landing_email.landing_headline", "landing_email.landing_subhead", "landing_email.landing_cta",
    "landing_email.email_subject", "landing_email.email_preview", "landing_email.email_body",
}


def _camp(cid: str) -> Campaign:
    with session(get_settings().db_path) as s:
        c = s.get(Campaign, cid)
    if not c:
        raise HTTPException(404, "That campaign doesn't exist any more.")
    if not c.folder:
        raise HTTPException(409, "Start the campaign first.")
    return c


def _state_file(c: Campaign, name: str) -> Path:
    return Path(c.folder) / "_state" / name


def _read(p: Path, default):
    try:
        return json.loads(p.read_text(encoding="utf-8")) if p.exists() else default
    except (OSError, json.JSONDecodeError):
        return default


def workspace_extras(folder: Path) -> dict:
    """Human-side state shown next to the artifacts."""
    st = folder / "_state"
    hist = _read(st / "text_history.json", [])
    return {"compliance_ticks": _read(st / "compliance_ticks.json", {}),
            "asset_status": _read(st / "asset_status.json", {}),
            # text keys with edit history, so Undo still works after a reload
            "text_can_undo": sorted({h["key"] for h in hist})}


def pending_ticks(folder: Path) -> list[dict]:
    arts = load_artifacts(folder)
    ticks = _read(folder / "_state" / "compliance_ticks.json", {})
    checks = (arts.get("compliance") or {}).get("checks", [])
    flags = [{"id": f"r{i:02d}", "check": "Compliance review", "status": f["severity"],
              "detail": f"{f['where']}: {f['issue']}", "needs_human": True}
             for i, f in enumerate((arts.get("compliance") or {}).get("review", {}).get("flags", []), 1)]
    return [c for c in checks + flags if c.get("needs_human") and not ticks.get(c["id"])]


@router.put("/{cid}/compliance/{item_id}")
def tick(cid: str, item_id: str, body: dict = Body(...)):
    c = _camp(cid)
    p = _state_file(c, "compliance_ticks.json")
    ticks = _read(p, {})
    if body.get("ticked"):
        ticks[item_id] = {"ticked": True, "at": time.time(), "note": (body.get("note") or "")[:500]}
    else:
        ticks.pop(item_id, None)
    write_json(p, ticks)
    return {"compliance_ticks": ticks, "pending": len(pending_ticks(Path(c.folder)))}


@router.put("/{cid}/assets/{platform}/{index}")
def asset_status(cid: str, platform: str, index: int, body: dict = Body(...)):
    c = _camp(cid)
    status = body.get("status")
    if status not in ("approved", "rejected", None):
        raise HTTPException(400, "Choose approve or reject.")
    p = _state_file(c, "asset_status.json")
    st = _read(p, {})
    key = f"{platform}:{index}"
    if status:
        st[key] = status
    else:
        st.pop(key, None)
    write_json(p, st)
    return {"asset_status": st}


@router.put("/{cid}/text")
def edit_text(cid: str, body: dict = Body(...)):
    """Edit a text deliverable (PR kit, landing/email, an outreach draft). Keeps history for undo."""
    from adteam import outputs
    from adteam.agents.schemas import PRKit

    c = _camp(cid)
    folder = Path(c.folder)
    key, value = body.get("key", ""), body.get("value")
    arts = load_artifacts(folder)
    hist_p = folder / "_state" / "text_history.json"
    hist = _read(hist_p, [])
    if body.get("undo"):
        prev = next((h for h in reversed(hist) if h["key"] == key), None)
        if not prev:
            raise HTTPException(409, "Nothing to undo.")
        hist.remove(prev)
        value = prev["old"]
    elif not isinstance(value, str):
        raise HTTPException(400, "Write some text first.")
    parts = key.split(".")
    if key in TEXT_FIELDS:
        sec = dict(arts.get(parts[0]) or {})
        old = sec.get(parts[1], "")
        sec[parts[1]] = value
        arts[parts[0]] = sec
    elif len(parts) == 3 and parts[0] == "partners" and parts[2] == "outreach_draft" and parts[1].isdigit():
        plist = list((arts.get("partners") or {}).get("partners", []))
        i = int(parts[1])
        if not 0 <= i < len(plist):
            raise HTTPException(404, "That partner doesn't exist.")
        old = plist[i].get("outreach_draft", "")
        plist[i] = {**plist[i], "outreach_draft": value}
        arts["partners"] = {**arts["partners"], "partners": plist}
        outputs.write_partners(folder, plist)
    else:
        raise HTTPException(400, "That text can't be edited here.")
    if not body.get("undo"):
        hist.append({"key": key, "old": old, "at": time.time()})
    write_json(hist_p, hist[-200:])
    snapshot_artifacts(folder, arts)
    if parts[0] == "pr_kit" and arts.get("pr_kit"):
        outputs.write_pr_kit(folder, PRKit.model_validate(arts["pr_kit"]))
    if parts[0] == "landing_email":
        write_json(folder / "creative" / "copy" / "landing_email.json", arts["landing_email"])
    from adteam.compliance.refresh import refresh_compliance

    refresh_compliance(folder, Product.model_validate(c.product))
    return {"value": value, "can_undo": any(h["key"] == key for h in hist)}


@router.post("/{cid}/variants/{platform}")
def make_another_version(cid: str, platform: str):
    """Queue a small job: the Copywriter writes one more version for this platform."""
    c = _camp(cid)
    if platform not in (load_artifacts(Path(c.folder)).get("copy") or {}):
        raise HTTPException(404, "No ads for that platform yet.")
    job = Job(campaign_id=cid, kind="variant", thread_id=uuid.uuid4().hex,
              payload_json=json.dumps({"platform": platform}))
    with session(get_settings().db_path) as s:
        s.add(job)
        s.commit()
    return {"job_id": job.id}


@router.get("/{cid}/jobs/{job_id}")
def job_status(cid: str, job_id: str):
    with session(get_settings().db_path) as s:
        j = s.get(Job, job_id)
    if not j or j.campaign_id != cid:
        raise HTTPException(404, "Job not found.")
    return {"id": j.id, "kind": j.kind, "status": j.status, "error": j.error_plain}


def rebuild_report(c: Campaign) -> Path:
    """Re-render report.md/html (+PDF) from the current, possibly edited, artifacts."""
    from adteam.report.build import build_html, html_to_pdf, make_charts
    from adteam.report.markdown import build_report

    folder = Path(c.folder)
    product = Product.model_validate(c.product)
    arts = load_artifacts(folder)
    (folder / "report.md").write_text(build_report(SimpleNamespace(product=product), arts), encoding="utf-8")
    charts = make_charts(folder, arts.get("simulation") or {}, product.budget.currency)
    (folder / "report.html").write_text(build_html(product, arts, charts), encoding="utf-8")
    return html_to_pdf(folder / "report.html", folder / "report.pdf")


def _check_export(c: Campaign) -> None:
    if c.status != "done":
        raise HTTPException(409, "The campaign isn't finished yet.")
    from adteam.compliance.refresh import refresh_compliance

    refresh_compliance(Path(c.folder), Product.model_validate(c.product))  # edits since the run
    pend = pending_ticks(Path(c.folder))
    if pend:
        raise HTTPException(409, f"{len(pend)} compliance item(s) still need your tick. "
                                 "Open the Compliance tab, check each one, then export.")


@router.get("/{cid}/export/pdf")
def export_pdf(cid: str):
    from adteam.report.build import PdfError

    c = _camp(cid)
    _check_export(c)
    try:
        pdf = rebuild_report(c)
    except PdfError as e:
        raise HTTPException(503, str(e)) from e
    return FileResponse(pdf, filename=f"{slugify(c.name)}-report.pdf", media_type="application/pdf")


@router.get("/{cid}/export/zip")
def export_zip(cid: str):
    from adteam.report.build import PdfError

    c = _camp(cid)
    _check_export(c)
    folder = Path(c.folder)
    with contextlib.suppress(PdfError):  # the pack still contains report.html
        rebuild_report(c)
    out = folder / "exports" / f"{slugify(c.name)}-campaign-pack.zip"
    out.parent.mkdir(parents=True, exist_ok=True)
    skip = {"_state", "_raw", "exports"}
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted(folder.rglob("*")):
            rel = f.relative_to(folder)
            if f.is_file() and not skip.intersection(rel.parts):  # also creative/images/_raw
                z.write(f, rel.as_posix())
    return FileResponse(out, filename=out.name, media_type="application/zip")


@router.post("/{cid}/whatif")
def whatif(cid: str, body: dict = Body(default={})):
    """Re-simulate with a different budget split, budget or flight length. Numpy only, no AI call,
    and nothing is saved: the stored results stay as the run left them."""
    from adteam.sim.step import compute

    c = _camp(cid)
    arts = load_artifacts(Path(c.folder))
    plan, sim = arts.get("media_plan"), arts.get("simulation")
    if not plan or not sim:
        raise HTTPException(409, "The simulation isn't ready yet.")
    cr = sim.get("creative") or {}
    try:
        shares = {str(k): float(v) for k, v in (body.get("shares") or {}).items()}
        budget = float(body["budget"]) if body.get("budget") is not None else None
        days = int(body["days"]) if body.get("days") is not None else None
    except (TypeError, ValueError) as e:
        raise HTTPException(422, "Those numbers don't look right. Please check the sliders.") from e
    if budget is not None:
        budget = min(max(budget, 0.0), 1e9)
    if days is not None:
        days = min(max(days, 1), 365)
    out = compute(
        Product.model_validate(c.product), plan,
        draws=int((sim.get("meta") or {}).get("draws") or 2000),
        ranking=cr.get("ranking"), panel=cr.get("panel"),
        partners=(arts.get("partners") or {}).get("partners"), pr_kit=arts.get("pr_kit"),
        shares=shares or None, budget=budget, days=days,
    )
    out["meta"]["what_if"] = True
    return out
