"""Learning-loop endpoints (P5): ledger, real results, priors, playbook proposals, compare, experiment."""

from __future__ import annotations

import json
import random
from pathlib import Path
from urllib.parse import unquote

from fastapi import APIRouter, Body, HTTPException, Request
from fastapi.responses import PlainTextResponse
from sqlmodel import col, select

from adteam import experiment as exp
from adteam.campaign import load_artifacts
from adteam.config import PRESETS, get_settings
from adteam.learning import bayes, calibration, ledger, playbooks, service
from adteam.product import Product
from adteam.storage import Campaign, Learning, PriorUpdate, Rating, session

router = APIRouter()

MAX_UPLOAD = 25 * 1024 * 1024


def _db() -> Path:
    return get_settings().db_path


def _camp(cid: str) -> Campaign:
    with session(_db()) as s:
        c = s.get(Campaign, cid)
    if not c:
        raise HTTPException(404, "That campaign doesn't exist any more.")
    return c


# --- ledger ---------------------------------------------------------------------------------


@router.get("/api/learnings")
def learnings(status: str | None = None, source: str | None = None, q: str | None = None):
    items = ledger.list_learnings(_db(), status=status, source=source, q=q)
    return {"items": items, "count": ledger.count_active(_db())}


@router.get("/api/learnings/count")
def learnings_count():
    return {"count": ledger.count_active(_db())}


@router.put("/api/learnings/{lid}")
def edit_learning(lid: str, body: dict = Body(...)):
    try:
        if body.get("retire") is True:
            return ledger.set_status(_db(), lid, "retired")
        if body.get("retire") is False:
            return ledger.set_status(_db(), lid, "hypothesis" if _is_sim(lid) else "validated")
        return ledger.edit_learning(_db(), lid, statement=body.get("statement"), scope=body.get("scope"))
    except KeyError as e:
        raise HTTPException(404, "That learning doesn't exist.") from e


def _is_sim(lid: str) -> bool:
    with session(_db()) as s:
        r = s.get(Learning, lid)
        return not r or not ledger.has_real_evidence(json.loads(r.evidence_json or "[]"))


@router.post("/api/learnings/{lid}/resolve")
def resolve_learning(lid: str, body: dict = Body(...)):
    """Mark a hypothesis supported/contradicted by a campaign's imported real results."""
    cid, outcome = body.get("campaign_id", ""), body.get("outcome")
    c = _camp(cid)
    if outcome not in ("supported", "contradicted", "unclear"):
        raise HTTPException(400, "Choose supported, contradicted or unclear.")
    if not service.load_calibration(Path(c.folder)) or c.is_demo:
        raise HTTPException(409, "Import this campaign's real results first: only real results can prove or disprove an idea.")
    if outcome == "unclear":
        return {"ok": True}
    try:
        return ledger.set_status(_db(), lid, "validated" if outcome == "supported" else "refuted",
                                 real_evidence={"campaign_id": cid, "note": f"Judged {outcome} by the user from real results."})
    except KeyError as e:
        raise HTTPException(404, "That learning doesn't exist.") from e
    except ledger.LedgerRuleError as e:
        raise HTTPException(409, str(e)) from e


# --- real results ---------------------------------------------------------------------------


@router.get("/api/campaigns/{cid}/real-results")
def real_state(cid: str):
    c = _camp(cid)
    if not c.folder:
        return {"imported": False, "hypotheses": []}
    cal = service.load_calibration(Path(c.folder))
    hyps = [x for x in ledger.list_learnings(_db(), status="hypothesis")
            if any(e.get("campaign_id") == Path(c.folder).name for e in x["evidence"])]
    return {**(cal or {"imported": False}), "hypotheses": hyps, "is_demo": c.is_demo,
            "has_template": (Path(c.folder) / "tracking_plan.csv").exists()}


@router.get("/api/campaigns/{cid}/real-results/template")
def real_template(cid: str):
    c = _camp(cid)
    if not c.folder:
        raise HTTPException(409, "Start the campaign first.")
    return PlainTextResponse(service.template_csv(Path(c.folder)), media_type="text/csv",
                             headers={"Content-Disposition": 'attachment; filename="results-template.csv"'})


@router.put("/api/campaigns/{cid}/real-results/upload")
async def real_upload(cid: str, request: Request):
    """Raw file body (header X-Filename). Saved in the campaign folder; returns the detected columns."""
    c = _camp(cid)
    if c.status != "done":
        raise HTTPException(409, "The campaign isn't finished yet.")
    name = unquote(request.headers.get("x-filename", "results.csv"))
    suffix = Path(name).suffix.lower() or ".csv"
    if suffix not in (".csv", ".tsv", ".txt", ".xlsx", ".xlsm"):
        raise HTTPException(400, "Please use a CSV or Excel (.xlsx) file.")
    body = b""
    async for chunk in request.stream():
        body += chunk
        if len(body) > MAX_UPLOAD:
            raise HTTPException(413, "That file is too large (25 MB at most).")
    if not body:
        raise HTTPException(400, "That file is empty.")
    dest = service.upload_path(Path(c.folder), suffix)
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(body)
    try:
        return {**service.preview(dest), "filename": name}
    except calibration.ImportError_ as e:
        raise HTTPException(422, str(e)) from e
    except Exception as e:  # noqa: BLE001 - corrupt xlsx etc.
        raise HTTPException(422, "We couldn't read that file. Save it as CSV and try again.") from e


@router.post("/api/campaigns/{cid}/real-results")
def real_import(cid: str, body: dict = Body(default={})):
    c = _camp(cid)
    files = sorted((Path(c.folder) / "_state").glob("real_upload.*"))
    if not files:
        raise HTTPException(409, "Add a results file first.")
    try:
        return service.run_import(_db(), c, files[0], body.get("mapping") or None)
    except calibration.ImportError_ as e:
        raise HTTPException(422, str(e)) from e
    except Exception as e:  # noqa: BLE001
        raise HTTPException(422, "We couldn't read that file. Check the columns and try again.") from e


# --- priors and playbooks -------------------------------------------------------------------


@router.get("/api/priors")
def priors_summary():
    with session(_db()) as s:
        n = len(s.exec(select(PriorUpdate)).all())
    return {"learned": bayes.summary(), "updates": n}


@router.post("/api/priors/reset")
def priors_reset():
    bayes.reset_learned()
    return {"ok": True}


@router.get("/api/playbook-proposals")
def proposals(status: str | None = None):
    return {"items": playbooks.list_proposals(_db(), status)}


@router.post("/api/playbook-proposals/{pid}/{action}")
def decide_proposal(pid: str, action: str):
    if action not in ("approve", "reject"):
        raise HTTPException(404, "Not found")
    try:
        return playbooks.decide(_db(), pid, action == "approve")
    except KeyError as e:
        raise HTTPException(404, "That proposal doesn't exist.") from e
    except ValueError as e:
        raise HTTPException(409, str(e)) from e


# --- compare + blind A/B --------------------------------------------------------------------


def campaign_summary(c: Campaign, *, reveal: bool = True) -> dict:
    arts = load_artifacts(Path(c.folder)) if c.folder else {}
    p = Product.model_validate(c.product)
    sim = arts.get("simulation") or {}
    tot = sim.get("total") or {}
    cs = arts.get("concepts") or {}
    concepts = cs.get("concepts") or []
    chosen = concepts[min(int(cs.get("chosen_index", 0)), len(concepts) - 1)] if concepts else {}
    plan = (arts.get("media_plan") or {}).get("lines", [])
    copies = arts.get("copy") or {}
    first = next(iter(copies.values()), {})
    lead = (first.get("variants") or [{}])[0]
    out = {
        "id": c.id, "name": p.name, "headline": (arts.get("analysis") or {}).get("headline", ""),
        "budget": {"amount": p.budget.amount, "currency": p.budget.currency},
        "platforms": [{"platform": x["platform"], "share": x["budget_share"]} for x in plan],
        "concept": {"title": chosen.get("title", ""), "idea": chosen.get("idea", ""),
                    "headline": chosen.get("sample_headline", "")},
        "insight": (arts.get("strategy") or {}).get("insight", ""),
        "lead_ad": {"platform": next(iter(copies), ""), "hook": lead.get("hook", ""),
                    "headline": lead.get("headline", ""), "text": lead.get("primary_text", "")},
        "ads": sum(len(pc.get("variants", [])) for pc in copies.values()),
        "kpis": {k: tot.get(k) for k in ("reach", "clicks", "conversions", "cpa", "roas") if tot.get(k)},
        "critic": exp.critic_scores(arts)["overall"],
        "strategy": {"creative_platform": (arts.get("strategy") or {}).get("creative_platform", "")},
        "sim_note": "SIMULATED",
    }
    if reveal:
        out |= {"team_preset": c.team_preset, "preset": c.preset, "experiment_id": c.experiment_id}
    return out


@router.get("/api/compare")
def compare(ids: str):
    wanted = [i for i in ids.split(",") if i][:4]
    if len(wanted) < 2:
        raise HTTPException(400, "Pick at least two campaigns to compare.")
    out = []
    for i in wanted:
        c = _camp(i)
        if c.status != "done":
            raise HTTPException(409, f"{c.name} isn't finished yet.")
        out.append(campaign_summary(c))
    return {"campaigns": out}


def _pairs(db: Path, experiment_id: str | None) -> list[tuple[Campaign, Campaign]]:
    with session(db) as s:
        q = select(Campaign).where(Campaign.status == "done", Campaign.experiment_id != "")
        if experiment_id:
            q = q.where(Campaign.experiment_id == experiment_id)
        camps = s.exec(q.order_by(col(Campaign.created))).all()
        rated = {frozenset((r.left_id, r.right_id)) for r in s.exec(select(Rating)).all()}
    pairs = []
    for i, a in enumerate(camps):
        for b in camps[i + 1:]:
            if (a.experiment_id == b.experiment_id and a.name.split(" (")[0] == b.name.split(" (")[0]
                    and a.team_preset != b.team_preset and frozenset((a.id, b.id)) not in rated):
                pairs.append((a, b))
    return pairs


@router.get("/api/blind/pair")
def blind_pair(experiment_id: str | None = None):
    pairs = _pairs(_db(), experiment_id)
    with session(_db()) as s:
        done = len(s.exec(select(Rating)).all())
    if not pairs:
        return {"pair": None, "remaining": 0, "rated": done}
    a, b = random.choice(pairs)  # noqa: S311 - presentation order only
    if random.random() < 0.5:  # noqa: S311
        a, b = b, a
    return {"pair": {"left": campaign_summary(a, reveal=False), "right": campaign_summary(b, reveal=False)},
            "remaining": len(pairs), "rated": done}


@router.post("/api/blind/rate")
def blind_rate(body: dict = Body(...)):
    left, right, chosen = body.get("left_id", ""), body.get("right_id", ""), body.get("chosen", "")
    a, b = _camp(left), _camp(right)
    if chosen not in (left, right, "tie"):
        raise HTTPException(400, "Choose one of the two campaigns, or say you have no preference.")
    with session(_db()) as s:
        s.add(Rating(experiment_id=a.experiment_id, product=a.name.split(" (")[0], left_id=left, right_id=right,
                     chosen=chosen))
        s.commit()
    return {"ok": True, "reveal": {left: a.team_preset, right: b.team_preset},
            "remaining": len(_pairs(_db(), a.experiment_id or None))}


# --- team experiment ------------------------------------------------------------------------


@router.post("/api/experiments")
def start_experiment(body: dict = Body(default={})):
    teams = [t for t in (body.get("teams") or list(exp.DEFAULT_TEAMS)) if t in ("lean11", "full17")]
    preset = body.get("preset") or get_settings().preset
    if preset not in PRESETS or len(teams) < 2:
        raise HTTPException(400, "Choose two teams and a speed setting.")
    repeats = min(max(int(body.get("repeats") or 1), 1), 3)
    backend = "fake" if body.get("backend") == "fake" else None
    from adteam.api.settings_api import paid_run_estimate

    if backend != "fake" and paid_run_estimate(get_settings(), preset) > 0:
        raise HTTPException(409, "The team experiment runs many campaigns, so it only runs on the free "
                                 "local AI engine. Switch the AI engine back in Settings first.")
    st = get_settings()
    eid = exp.queue_runs(st.db_path, st.campaigns_dir, teams, exp.example_products(), repeats, preset, backend)
    return exp.status(st.db_path, eid)


@router.get("/api/experiments")
def experiments():
    with session(_db()) as s:
        ids = sorted({c.experiment_id for c in s.exec(select(Campaign).where(Campaign.experiment_id != "")).all()})
    items = [exp.status(_db(), i) for i in ids]
    items.sort(key=lambda x: -x["created"])
    return {"items": items}


@router.get("/api/experiments/report")
def experiment_report(experiment_id: str | None = None):
    md, data = exp.build_report(_db(), experiment_id)
    return {"markdown": md, **data}
