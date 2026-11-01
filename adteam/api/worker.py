"""Background job worker (§9.3): runs one campaign at a time from the SQLite job queue.

Runs in its own process so the UI stays responsive and a model crash can't take the API
down. Progress events and "Needs you" decisions are written to SQLite; the API streams them
to the GUI over SSE. A job interrupted by a crash or a closed app is picked up again on the
next start and continues from its last LangGraph checkpoint.
"""

from __future__ import annotations

import json
import logging
import os
import time
import traceback
from pathlib import Path

from sqlmodel import col, select

from adteam.config import get_settings
from adteam.storage import Campaign, Decision, Event, Job, session

log = logging.getLogger("adteam.worker")
POLL_SECONDS = 0.5
STALE_SECONDS = 60
MAX_JOB_CRASHES = 2


class Stop(Exception):
    """Raised inside a run when the user pauses or cancels it."""

    def __init__(self, kind: str):
        super().__init__(kind)
        self.kind = kind


def _db():
    return get_settings().db_path


def recover_stale_jobs() -> None:
    """Jobs left 'running' by a crash go back to the queue (they resume from checkpoint).

    Only one worker exists, so at start-up any 'running' job is stale by definition.
    """
    with session(_db()) as s:
        for j in s.exec(select(Job).where(Job.status == "running")).all():
            j.status = "queued"
            s.add(j)
        for c in s.exec(select(Campaign).where(Campaign.status == "running")).all():
            c.status = "queued"
            s.add(c)
        s.commit()


def next_job() -> Job | None:
    with session(_db()) as s:
        q = select(Job).where(
            (Job.status == "queued") | ((Job.status == "needs_you") & (Job.resume_json.is_not(None)))  # type: ignore[union-attr]
        ).order_by(Job.created)
        return s.exec(q).first()


def _set(model, **kw) -> None:
    with session(_db()) as s:
        obj = s.get(type(model), model.id)
        for k, v in kw.items():
            setattr(obj, k, v)
        if hasattr(obj, "updated"):
            obj.updated = time.time()
        s.add(obj)
        s.commit()


def run_variant_job(job: Job) -> None:
    """'Make another version': the Copywriter writes one more ad for one platform."""
    from adteam.agents.roles import d_concept, d_messaging, rules
    from adteam.agents.schemas import PlatformCopy
    from adteam.campaign import load_artifacts, snapshot_artifacts
    from adteam.llm import AgentOutputError
    from adteam.outputs import write_copy
    from adteam.product import Product
    from adteam.runtime import RunContext

    settings = get_settings()
    with session(_db()) as s:
        camp = s.get(Campaign, job.campaign_id)
    _set(job, status="running", started=time.time(), heartbeat=time.time())
    plat = json.loads(job.payload_json or "{}").get("platform", "")
    folder = Path(camp.folder)
    team = _campaign_team(settings, camp)
    agent = team.agent_for("copywriter")

    def emit(ev):
        _event(camp.id, job.id, ev.agent, ev.status, ev.plain_language_message)

    ctx = RunContext(settings=settings, team=team, product=Product.model_validate(camp.product),
                     campaign_dir=folder, preset=camp.preset, backend=camp.backend, mode="autopilot",
                     emit=lambda ev: None if ev.partial_text else emit(ev))
    arts = load_artifacts(folder)
    cur = (arts.get("copy") or {}).get(plat)
    try:
        if not cur or agent is None:
            raise ValueError("no copy")
        have = "\n".join(f"- {v['hook']} | {v['headline']}" for v in cur["variants"])
        pc = ctx.ask(
            agent, "copywriter", PlatformCopy,
            f"Write ONE new ad variant for {plat} (platform = {plat!r}) that is clearly different "
            f"from these:\n{have}\n{rules(ctx)}\n\n{d_concept(arts)}\n\n{d_messaging(arts)}",
            message=f"The Copywriter is writing another {plat.replace('_', ' ')} version",
            context={"platform": plat, "n_variants": 1},
        )
        new = {**cur, "variants": cur["variants"] + [v.model_dump() for v in pc.variants[:1]]}
        arts.setdefault("copy", {})[plat] = new
        snapshot_artifacts(folder, arts)
        write_copy(folder, PlatformCopy.model_validate(new))
        from adteam.compliance.refresh import refresh_compliance

        refresh_compliance(folder, ctx.product)  # a new version is checked like the rest
        _set(job, status="done", finished=time.time())
        _event(camp.id, job.id, agent.id, "done", f"A new {plat.replace('_', ' ')} version is ready.")
    except AgentOutputError as e:
        _set(job, status="error", finished=time.time(), error_plain=e.plain)
    except Exception as e:  # noqa: BLE001
        _set(job, status="error", finished=time.time(), error_plain=_plain_error(e), error_detail=str(e))


def run_video_job(job: Job) -> None:
    """Make the video again (optionally with private sketches), or the paid cloud final version."""
    from adteam.campaign import load_artifacts, snapshot_artifacts
    from adteam.llm.base import SpendCapError
    from adteam.product import Product
    from adteam.video.render import render_campaign

    settings = get_settings()
    with session(_db()) as s:
        camp = s.get(Campaign, job.campaign_id)
    _set(job, status="running", started=time.time(), heartbeat=time.time())
    payload = json.loads(job.payload_json or "{}")
    folder = Path(camp.folder)
    product = Product.model_validate(camp.product)
    arts = load_artifacts(folder)
    who = "video_producer" if camp.team_preset == "full17" else "art_director"
    vs = settings.video.model_copy(update={"sketches": bool(payload.get("sketches"))})
    st = settings.model_copy(update={"video": vs})

    def say(m: str) -> None:
        _event(camp.id, job.id, who, "working", m)
        _set(job, heartbeat=time.time())

    try:
        video = dict(arts.get("video") or {})
        if job.kind == "video_final":
            from adteam.video.adapters import fal

            say("Making the final pictures in the cloud (fal.ai)")
            finals = fal.run(st, arts.get("storyboard") or {}, folder, clips=bool(payload.get("clips")),
                             confirmed_usd=float(payload.get("confirmed_usd") or 0), campaign_id=camp.id)
            video["finals"] = {str(k): {kk: str(vv) for kk, vv in v.items()} for k, v in finals.items()}
            arts["video"] = video
        new = render_campaign(st, folder, product, arts, progress=say)
        if video.get("finals") and "finals" not in new:
            new["finals"] = video["finals"]
        arts["video"] = new
        snapshot_artifacts(folder, arts)
        if new.get("status") != "rendered":
            raise RuntimeError(new.get("error") or "video not rendered")
        _set(job, status="done", finished=time.time())
        _event(camp.id, job.id, who, "done", "The new video is ready.")
    except SpendCapError as e:
        _set(job, status="error", finished=time.time(), error_plain=str(e))
    except Exception as e:  # noqa: BLE001
        plain = str(e) if isinstance(e, RuntimeError) and str(e) != "video not rendered" else _plain_error(e)
        _set(job, status="error", finished=time.time(), error_plain=plain, error_detail=repr(e)[:500])


def run_job(job: Job) -> None:
    if job.kind == "variant":
        return run_variant_job(job)
    if job.kind in ("video", "video_final"):
        return run_video_job(job)
    from adteam.campaign import open_checkpointer, run_campaign
    from adteam.llm import AgentOutputError
    from adteam.llm.base import SpendCapError
    from adteam.product import Product
    from adteam.runtime import RunContext

    settings = get_settings()
    with session(_db()) as s:
        camp = s.get(Campaign, job.campaign_id)
        job = s.get(Job, job.id)
    resume = json.loads(job.resume_json) if job.resume_json else None
    _set(job, status="running", started=job.started or time.time(), heartbeat=time.time(),
         resume_json=None)
    _set(camp, status="running")
    last_beat = [time.time()]

    def emit(ev) -> None:
        now = time.time()
        with session(_db()) as s:
            s.add(Event(campaign_id=camp.id, job_id=job.id, ts=ev.ts, agent=ev.agent, role=ev.role,
                        status=ev.status, message=ev.plain_language_message,
                        partial_text=ev.partial_text, progress=ev.progress))
            j = s.get(Job, job.id)
            if now - last_beat[0] > 2:
                j.heartbeat = now
                s.add(j)
                last_beat[0] = now
            s.commit()
            if j.cancel_requested:
                raise Stop("cancelled")
            if j.pause_requested:
                raise Stop("paused")

    product = Product.model_validate(camp.product)
    ctx = RunContext(
        settings=settings,
        team=_campaign_team(settings, camp),
        product=product,
        campaign_dir=Path(camp.folder),
        preset=camp.preset,
        backend=camp.backend,
        mode=camp.mode,  # type: ignore[arg-type]
        emit=emit,
        learn=not camp.experiment_id,  # experiment runs must not learn from each other
    )
    cp = open_checkpointer(settings.checkpoint_path)
    try:
        outcome = run_campaign(ctx, job.thread_id, cp, resume=resume)
    except Stop as st:
        status = "cancelled" if st.kind == "cancelled" else "paused"
        _set(job, status=status, finished=time.time(), pause_requested=False)
        _set(camp, status=status)
        _event(camp.id, job.id, "account_director", "waiting",
               "The run was cancelled." if status == "cancelled" else "The run is paused. Press Resume to continue.")
        return
    except AgentOutputError as e:
        _fail(job, camp, e.plain, str(e))
        return
    except SpendCapError as e:
        _fail(job, camp, str(e), str(e))
        return
    except Exception as e:  # noqa: BLE001 - must never crash the worker
        _fail(job, camp, _plain_error(e), traceback.format_exc())
        return
    usage = json.dumps(ctx.usage.as_dict())
    if outcome.status == "needs_you":
        payload = outcome.interrupt or {}
        with session(_db()) as s:
            s.add(Decision(campaign_id=camp.id, job_id=job.id, kind=payload.get("kind", ""),
                           payload_json=json.dumps(payload, default=str)))
            s.commit()
        _set(job, status="needs_you", usage_json=usage)
        _set(camp, status="needs_you")
        _event(camp.id, job.id, _decision_agent(payload.get("kind", "")), "needs_you",
               _decision_message(payload.get("kind", "")))
        _notify(camp, "AdTeam needs you", f"{camp.name}: {_decision_message(payload.get('kind', ''))}")
        return
    headline = (outcome.artifacts.get("analysis") or {}).get("headline", "")
    _set(job, status="done", finished=time.time(), usage_json=usage)
    _set(camp, status="done", headline=headline)
    _event(camp.id, job.id, "analyst", "done", "Your campaign is ready.", progress=1.0)
    _notify(camp, "Your campaign is ready", f"{camp.name}: open AdTeam to see the plan and results.")


def _notify(camp: Campaign, title: str, body: str) -> None:
    if camp.is_demo or camp.experiment_id:
        return  # the demo opens instantly; experiment runs report once, in Compare
    from adteam.notify import notify

    notify(get_settings(), title, body)


def _campaign_team(settings, camp: Campaign):
    """The campaign's team. A custom grouping is frozen into the campaign folder on first use, so
    editing Settings -> Team later can't change a campaign that is paused or waiting on you."""
    from adteam.agents.factory import load_team, team_for

    if camp.team_preset != "custom" or not camp.folder:
        return team_for(settings, camp.team_preset)
    f = Path(camp.folder) / "_state" / "custom_team.json"
    if f.exists():
        return load_team(settings.team_file, preset="custom", custom=json.loads(f.read_text(encoding="utf-8")))
    team = team_for(settings, "custom")
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(settings.custom_team or {}, indent=2), encoding="utf-8")
    return team


def _decision_agent(kind: str) -> str:
    return {"approve_brief": "account_director", "pick_concept": "creative_director"}.get(kind, "account_director")


def _decision_message(kind: str) -> str:
    return {
        "approve_brief": "The Account Director needs you to check the brief.",
        "pick_concept": "The Creative Director needs you to pick a concept.",
    }.get(kind, "The team needs a decision from you.")


def note_worker_crash(crashes: dict[str, int], exitcode: int | None, *, give_up: bool = False) -> None:
    """The worker process died (the API process calls this). Without it, its job says 'running' forever.

    The first crash of a job is left for the next worker to resume from its checkpoint. A second
    crash at the same job stops it with an error, so one bad step can't crash-loop unseen. With
    ``give_up`` no worker will come back, so waiting jobs get an error too.
    """
    plain = ("AdTeam's background worker stopped unexpectedly at this step. Your progress is saved. "
             "Press Retry. If it happens again, restart AdTeam and send the diagnostic info from Settings.")
    states = ["running", "queued"] if give_up else ["running"]
    with session(_db()) as s:
        for j in s.exec(select(Job).where(col(Job.status).in_(states))).all():
            crashes[j.id] = crashes.get(j.id, 0) + 1
            if not give_up and crashes[j.id] < MAX_JOB_CRASHES:
                s.add(Event(campaign_id=j.campaign_id, job_id=j.id, agent="account_director", status="working",
                            message="The background worker stopped unexpectedly. Restarting it and carrying on."))
                continue
            log.error("job %s stopped after a worker crash (exit code %s)", j.id, exitcode)
            j.status, j.finished, j.error_plain = "error", time.time(), plain
            j.error_detail = f"worker process exit code {exitcode}"
            s.add(j)
            if j.kind == "run" and (c := s.get(Campaign, j.campaign_id)):
                c.status = "error"
                s.add(c)
            s.add(Event(campaign_id=j.campaign_id, job_id=j.id, agent="account_director", status="error", message=plain))
        s.commit()


def _plain_error(e: Exception) -> str:
    text = str(e).lower()
    if "connect" in text or "connection refused" in text or "11434" in text:
        return "The AI engine isn't running. Start it from Home, then press Retry."
    if "not found" in text and "model" in text:
        return "The AI model isn't downloaded yet. Open Setup to download it, then press Retry."
    if "memory" in text:
        return "The computer ran out of memory. Close other apps or pick the Speed preset, then press Retry."
    return "Something went wrong while the team was working. Press Retry; your progress is saved."


def _fail(job: Job, camp: Campaign, plain: str, detail: str) -> None:
    log.error("job %s failed: %s", job.id, detail)
    _set(job, status="error", finished=time.time(), error_plain=plain, error_detail=detail[-8000:])
    _set(camp, status="error")
    _event(camp.id, job.id, "account_director", "error", plain)
    _notify(camp, "A campaign stopped", f"{camp.name}: {plain}")


def _event(cid: str, jid: str, agent: str, status: str, msg: str, progress: float | None = None) -> None:
    with session(_db()) as s:
        s.add(Event(campaign_id=cid, job_id=jid, agent=agent, status=status, message=msg, progress=progress))
        s.commit()


def main(stop_flag=None) -> None:
    logging.basicConfig(level=logging.INFO)
    settings = get_settings()
    settings.ensure_dirs()
    from adteam import secrets
    from adteam.maintenance import setup_logging

    setup_logging(settings, "worker")
    secrets.apply_to_env(settings.app_data_dir)  # cloud keys typed into Settings
    recover_stale_jobs()
    log.info("worker started (pid %s)", os.getpid())
    parent = os.getppid()
    while not (stop_flag and stop_flag.is_set()):
        if stop_flag is not None and not _alive(parent):
            log.info("the app closed; worker stops")  # never linger as an orphan
            return
        job = next_job()
        if job is None:
            time.sleep(POLL_SECONDS)
            continue
        try:
            secrets.apply_to_env(settings.app_data_dir)  # keys may have changed in Settings
            run_job(job)
        except Exception:  # noqa: BLE001
            log.exception("worker loop error")
            time.sleep(1)


def _alive(pid: int) -> bool:
    import psutil

    return psutil.pid_exists(pid)


def process_entry(env: dict[str, str], stop_flag=None) -> None:
    """Entry point for multiprocessing (spawn): copy the parent's settings env first."""
    os.environ.update(env)
    from adteam.config import get_settings as gs

    gs.cache_clear()
    main(stop_flag)
