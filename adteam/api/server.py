"""FastAPI app: bound to 127.0.0.1 on a random free port, protected by a per-launch token."""

from __future__ import annotations

import asyncio
import json
import logging
import multiprocessing as mp
import os
import socket
import threading
import time
import webbrowser
from pathlib import Path
from typing import Any

from fastapi import Body, FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from sqlmodel import col, select
from sse_starlette.sse import EventSourceResponse

from adteam import system
from adteam.api.auth import LocalAuthMiddleware, new_token
from adteam.config import PRESETS, Settings, get_settings, project_root, save_user_settings
from adteam.storage import Campaign, Decision, Event, Job, session

log = logging.getLogger("adteam.api")
MAX_WORKER_RESTARTS = 5


def frontend_dist() -> Path:
    return project_root() / "frontend" / "dist"


def free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class PortBox:
    port: int = 0


LAST_SEEN = [time.time()]  # last API request from a window (the launcher's idle check reads it)


class _Seen:
    """Pure-ASGI: note the time of every request (SSE-safe, unlike BaseHTTPMiddleware)."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http":
            LAST_SEEN[0] = time.time()
        await self.app(scope, receive, send)


def active_jobs(waiting_too: bool = False) -> int:
    """Queued/running jobs; with ``waiting_too`` also runs waiting on a "Needs you" decision."""
    states = ["queued", "running"] + (["needs_you"] if waiting_too else [])
    with session(get_settings().db_path) as ss:
        return len(ss.exec(select(Job).where(col(Job.status).in_(states))).all())


def create_app(token: str, port_box: PortBox | None = None, *, testing: bool = False) -> FastAPI:
    box = port_box or PortBox()
    app = FastAPI(title="AdTeam", docs_url=None, redoc_url=None, openapi_url="/api/openapi.json")
    app.add_middleware(LocalAuthMiddleware, token=token, port_getter=lambda: box.port,
                       allow_test_host=testing)
    app.add_middleware(_Seen)

    def s() -> Settings:
        return get_settings()

    def db():
        return session(s().db_path)

    # --- system -----------------------------------------------------------

    @app.get("/api/health")
    def health():
        return {"ok": True, "time": time.time()}

    @app.get("/api/system")
    def sys_info():
        st = s()
        hw = system.hardware()
        return {
            "hardware": hw,
            "ollama": system.ollama_status(st),
            "settings": _public_settings(st),
            "presets": {k: p.model_dump() for k, p in PRESETS.items()},
            "first_run_done": bool(_user_flag("first_run_done")),
        }

    @app.post("/api/system/first-run-done")
    def first_run_done():
        save_user_settings({"first_run_done": True})
        return {"ok": True}

    @app.post("/api/ollama/start")
    async def ollama_start():
        if not system.start_ollama():
            raise HTTPException(404, "The AI engine isn't installed yet.")
        for _ in range(30):
            await asyncio.sleep(0.5)
            if system.ollama_status(s())["running"]:
                return {"running": True}
        return {"running": False}

    @app.get("/api/ollama/pull")
    async def ollama_pull(model: str):
        st = s()
        if model not in system.required_models(st) and model not in [
            p.strategic_model for p in PRESETS.values()
        ] + [p.worker_model for p in PRESETS.values()]:
            raise HTTPException(400, "That model isn't one AdTeam uses.")
        queue: asyncio.Queue = asyncio.Queue()
        loop = asyncio.get_running_loop()

        def work():
            try:
                for d in system.pull_model(st, model):
                    loop.call_soon_threadsafe(queue.put_nowait, d)
                loop.call_soon_threadsafe(queue.put_nowait, {"status": "success", "done": True})
            except Exception as e:  # noqa: BLE001
                loop.call_soon_threadsafe(queue.put_nowait, {
                    "status": "error", "done": True,
                    "message": "The download stopped. Check your internet connection and try again.",
                    "detail": str(e)})

        threading.Thread(target=work, daemon=True).start()

        async def gen():
            while True:
                d = await queue.get()
                yield {"data": json.dumps(d)}
                if d.get("done") or d.get("status") == "success":
                    break

        return EventSourceResponse(gen())

    @app.get("/api/team")
    def team(preset: str | None = None):
        from adteam.agents.factory import team_for
        from adteam.graph import pipeline_roles

        out = team_for(s(), preset).to_dict()
        # Agents whose roles aren't in the current process yet (later phases) are inactive.
        active_roles = pipeline_roles()
        for a in out["agents"]:
            a["active"] = any(r in active_roles for r in a["roles"])
        return out

    @app.get("/api/estimate")
    def estimate(preset: str = "balanced", backend: str | None = None):
        st = s()
        if preset not in PRESETS:
            raise HTTPException(400, "Unknown speed preset.")
        if backend == "fake":
            return {"minutes": 0.2, "low": 0.1, "high": 0.5, "calls": system.calls_per_run(preset),
                    "model": "demo", "measured": False}
        return system.estimate_minutes(st, preset, _user_flag("seconds_per_call") or {})

    # --- campaigns ---------------------------------------------------------

    @app.get("/api/campaigns")
    def list_campaigns(all: bool = False):
        with db() as ss:
            rows = ss.exec(select(Campaign).order_by(col(Campaign.updated).desc())).all()
            return [_camp_out(c) for c in rows if all or not c.experiment_id]

    @app.post("/api/campaigns")
    def create_campaign(body: dict = Body(default={})):
        from adteam.product import Product

        p = Product.model_validate(body.get("product") or {})
        st = s()
        c = Campaign(name=p.name or "Untitled campaign", product_json=p.model_dump_json(),
                     preset=st.preset, team_preset=st.team_preset)  # Settings -> Team default
        with db() as ss:
            ss.add(c)
            ss.commit()
        return _camp_out(c)

    @app.get("/api/campaigns/{cid}")
    def get_campaign(cid: str):
        with db() as ss:
            c = _get(ss, cid)
            job = _latest_job(ss, cid)
            dec = ss.exec(select(Decision).where(Decision.campaign_id == cid, Decision.status == "open")
                          .order_by(col(Decision.created).desc())).first()
            out = _camp_out(c)
            out["job"] = _job_out(job) if job else None
            out["queue_ahead"] = 0
            if job and job.status == "queued":
                # Campaigns that run before this one: the running job plus older queued jobs.
                ahead = ss.exec(select(Job).where(
                    (Job.status == "running") | ((Job.status == "queued") & (col(Job.created) < job.created))
                )).all()
                out["queue_ahead"] = len([j for j in ahead if j.id != job.id])
            out["decision"] = _dec_out(dec) if dec else None
            return out

    @app.put("/api/campaigns/{cid}")
    def autosave(cid: str, body: dict = Body(...)):
        """Autosave the wizard draft. Only drafts can change their product."""
        from adteam.product import Product

        with db() as ss:
            c = _get(ss, cid)
            if "product" in body:
                if c.status != "draft":
                    raise HTTPException(409, "This campaign has already started.")
                p = Product.model_validate(body["product"])
                c.product_json = p.model_dump_json()
                c.name = p.name or "Untitled campaign"
            for k in ("mode", "preset"):
                if k in body:
                    setattr(c, k, body[k])
            c.updated = time.time()
            ss.add(c)
            ss.commit()
            return _camp_out(c)

    @app.delete("/api/campaigns/{cid}")
    def delete_draft(cid: str):
        with db() as ss:
            c = _get(ss, cid)
            if c.status != "draft":
                raise HTTPException(409, "Only drafts can be deleted here.")
            ss.delete(c)
            ss.commit()
        return {"ok": True}

    @app.post("/api/campaigns/{cid}/start")
    def start(cid: str, body: dict = Body(default={})):
        import uuid

        from adteam.campaign import new_campaign_dir
        from adteam.product import Product

        st = s()
        with db() as ss:
            c = _get(ss, cid)
            if c.status not in ("draft", "error", "paused", "cancelled"):
                raise HTTPException(409, "This campaign is already running or finished.")
            mode = body.get("mode", c.mode)
            preset = body.get("preset", c.preset)
            if preset not in PRESETS:
                raise HTTPException(400, "Unknown speed preset.")
            c.mode, c.preset = mode, preset
            if body.get("backend") == "fake" or c.is_demo:
                c.backend = "fake"
            job = _latest_job(ss, cid)
            resuming = c.status in ("error", "paused") and job is not None
            if c.backend != "fake" and not resuming:  # a resume was already confirmed and counted
                _check_paid_run(st, preset, body.get("confirmed_usd"), c.id)
            if resuming:
                job.status, job.error_plain, job.pause_requested = "queued", None, False
                ss.add(job)
            else:
                p = Product.model_validate(c.product)
                c.folder = str(new_campaign_dir(st.campaigns_dir, p))
                job = Job(campaign_id=c.id, thread_id=uuid.uuid4().hex)
                ss.add(job)
            c.status = "queued"
            c.updated = time.time()
            ss.add(c)
            ss.commit()
            return {"campaign": _camp_out(c), "job": _job_out(job)}

    @app.post("/api/campaigns/{cid}/pause")
    def pause(cid: str):
        return _flag_job(cid, "pause_requested")

    @app.post("/api/campaigns/{cid}/cancel")
    def cancel(cid: str):
        return _flag_job(cid, "cancel_requested")

    def _flag_job(cid: str, flag: str):
        with db() as ss:
            job = _latest_job(ss, cid)
            if not job or job.status in ("done", "cancelled"):
                raise HTTPException(409, "Nothing is running.")
            if job.status in ("queued", "needs_you"):
                job.status = "cancelled" if flag == "cancel_requested" else "paused"
                c = _get(ss, cid)
                c.status = job.status
                ss.add(c)
            else:
                setattr(job, flag, True)
            ss.add(job)
            ss.commit()
            return _job_out(job)

    @app.get("/api/campaigns/{cid}/events")
    async def events(cid: str, request: Request, after: int = 0):
        last_id = int(request.headers.get("last-event-id") or after or 0)

        async def gen():
            nonlocal last_id
            idle = 0
            while True:
                if await request.is_disconnected():
                    break
                with db() as ss:
                    rows = ss.exec(select(Event).where(Event.campaign_id == cid, col(Event.id) > last_id)
                                   .order_by(col(Event.id)).limit(200)).all()
                for e in rows:
                    last_id = e.id or last_id
                    yield {"id": str(e.id), "event": "progress", "data": json.dumps(_ev_out(e))}
                if rows:
                    idle = 0
                else:
                    idle += 1
                    if idle % 30 == 0:
                        yield {"event": "ping", "data": "{}"}
                    await asyncio.sleep(0.3)

        return EventSourceResponse(gen())

    @app.get("/api/campaigns/{cid}/activity")
    def activity(cid: str, limit: int = 200):
        """Recent non-streaming events (for the feed on first load)."""
        with db() as ss:
            rows = ss.exec(select(Event).where(Event.campaign_id == cid, col(Event.partial_text).is_(None))
                           .order_by(col(Event.id).desc()).limit(limit)).all()
            last = ss.exec(select(Event).where(Event.campaign_id == cid).order_by(col(Event.id).desc())).first()
        return {"events": [_ev_out(e) for e in reversed(rows)], "last_id": last.id if last else 0}

    @app.post("/api/decisions/{did}")
    def answer(did: str, body: dict = Body(...)):
        with db() as ss:
            d = ss.get(Decision, did)
            if not d or d.status != "open":
                raise HTTPException(404, "This decision was already made.")
            ans = body.get("answer") or {}
            if d.kind == "approve_brief" and ans.get("brief"):
                from pydantic import ValidationError

                from adteam.agents.schemas import Brief

                try:
                    Brief.model_validate(ans["brief"])
                except ValidationError as e:
                    raise HTTPException(422, "Some brief fields are empty or invalid.") from e
            d.answer_json = json.dumps(ans)
            d.status = "answered"
            job = ss.get(Job, d.job_id)
            job.resume_json = json.dumps(ans)
            # Answering resumes the run even if it was paused while waiting for this decision.
            job.status, job.pause_requested = "queued", False
            c = _get(ss, d.campaign_id)
            c.status = "queued"
            agent = {"approve_brief": "account_director", "pick_concept": "creative_director"}.get(d.kind, "account_director")
            msg = {"approve_brief": "Thanks! You approved the brief. The team is continuing.",
                   "pick_concept": ("You asked for new ideas. The Creative Director is on it."
                                    if ans.get("another_round") else
                                    "Thanks! You picked the concept. The team is continuing.")}.get(d.kind, "Thanks! The team is continuing.")
            ss.add_all([d, job, c, Event(campaign_id=c.id, job_id=job.id, agent=agent,
                                         status="done", message=msg)])
            ss.commit()
            return {"ok": True}

    @app.get("/api/campaigns/{cid}/artifacts")
    def artifacts(cid: str):
        from adteam.campaign import load_artifacts

        with db() as ss:
            c = _get(ss, cid)
        if not c.folder:
            return {}
        from adteam.api.workspace import workspace_extras

        return {**load_artifacts(Path(c.folder)), **workspace_extras(Path(c.folder))}

    @app.put("/api/campaigns/{cid}/copy/{platform}")
    def edit_copy(cid: str, platform: str, body: dict = Body(...)):
        """Inline copy edit. Keeps every previous version so edits can be undone."""
        from adteam.agents.schemas import PlatformCopy
        from adteam.campaign import load_artifacts, snapshot_artifacts
        from adteam.outputs import write_copy, write_json

        with db() as ss:
            c = _get(ss, cid)
        if not c.folder:
            raise HTTPException(409, "Start the campaign first; there is no ad copy yet.")
        folder = Path(c.folder)
        arts = load_artifacts(folder)
        cur = (arts.get("copy") or {}).get(platform)
        if not cur:
            raise HTTPException(404, "No copy for that platform.")
        hist_file = folder / "_state" / f"copy_history_{platform}.json"
        hist = json.loads(hist_file.read_text(encoding="utf-8")) if hist_file.exists() else []
        if body.get("undo"):
            if not hist:
                raise HTTPException(409, "Nothing to undo.")
            new = hist.pop()
        else:
            new = {**cur, "variants": body.get("variants", cur["variants"])}
            hist.append(cur)
        pc = PlatformCopy.model_validate(new)
        write_json(hist_file, hist[-50:])
        arts.setdefault("copy", {})[platform] = pc.model_dump()
        snapshot_artifacts(folder, arts)
        write_copy(folder, pc)
        from adteam.compliance.refresh import refresh_compliance
        from adteam.product import Product

        refresh_compliance(folder, Product.model_validate(c.product))
        return {"copy": pc.model_dump(), "can_undo": bool(hist)}

    @app.post("/api/assist/describe")
    def help_me_write(body: dict = Body(...)):
        """'Help me write this': turn rough notes into a product description."""
        from adteam.llm import make_llm

        notes = (body.get("notes") or "").strip()
        name = (body.get("name") or "").strip()
        if not notes:
            raise HTTPException(400, "Write a few rough notes first.")
        fake = body.get("backend") == "fake" or s().tier_model("worker").provider == "fake"
        backend = "fake" if fake else None
        if backend == "fake":
            return {"description": f"{name or 'This product'}: {notes[0].upper() + notes[1:]}."
                    .replace("..", ".")}
        llm = make_llm(s(), "worker", backend=backend)
        try:
            text = llm.generate(
                system="You write clear, honest product descriptions for marketing briefs. "
                       "Never invent facts, numbers, awards or reviews.",
                user=f"Product name: {name}\nRough notes: {notes}\n\nWrite a 3-4 sentence product "
                     "description using only these facts. Plain text, no headings.",
            )
        except Exception as e:  # noqa: BLE001
            raise HTTPException(503, "The AI engine isn't running. Start it from Home, then try again.") from e
        return {"description": text.strip()}

    @app.post("/api/demo")
    def make_demo():
        """Create (or reopen) the pre-generated sample campaign."""
        from adteam.demo import ensure_demo

        return _camp_out(ensure_demo(s()))

    @app.get("/api/campaigns/{cid}/file")
    def campaign_file(cid: str, path: str):
        with db() as ss:
            c = _get(ss, cid)
        if not c.folder:
            raise HTTPException(404, "File not found.")
        base = Path(c.folder).resolve()
        target = (base / path).resolve()
        if base not in target.parents or not target.is_file():
            raise HTTPException(404, "File not found.")
        return FileResponse(target)

    @app.exception_handler(Exception)
    async def plain_errors(request: Request, exc: Exception):
        log.exception("unhandled error")
        return JSONResponse({"error": "Something went wrong. Please try again."}, status_code=500)

    from adteam.api.workspace import router as workspace_router

    app.include_router(workspace_router)
    from adteam.api.learning_api import router as learning_router

    app.include_router(learning_router)
    from adteam.api.video_api import router as video_router

    app.include_router(video_router)
    from adteam.api.settings_api import router as settings_router

    app.include_router(settings_router)

    # --- static frontend -----------------------------------------------------

    dist = frontend_dist()

    @app.get("/{full_path:path}")
    def spa(full_path: str):
        if full_path.startswith("api/"):
            raise HTTPException(404, "Not found")
        f = (dist / full_path).resolve() if full_path else None
        if f and dist.resolve() in f.parents and f.is_file():
            return FileResponse(f)
        index = dist / "index.html"
        if index.exists():
            return FileResponse(index, headers={"Cache-Control": "no-store"})
        return JSONResponse({"error": "The app interface hasn't been built yet."}, status_code=503)

    return app


# --- helpers ------------------------------------------------------------------


def _user_flag(key: str) -> Any:
    from adteam.config import user_settings_file

    f = user_settings_file(get_settings().app_data_dir)
    if not f.exists():
        return None
    try:
        return json.loads(f.read_text(encoding="utf-8")).get(key)
    except (OSError, json.JSONDecodeError):
        return None


def _public_settings(st: Settings) -> dict:
    from adteam.api.settings_api import public_settings

    return public_settings(st)


def _check_paid_run(st: Settings, preset: str, confirmed: Any, cid: str) -> None:
    """§3/§9.1: a run on a paid cloud model shows its cost and needs a yes, even on autopilot."""
    from adteam.api.settings_api import paid_run_estimate
    from adteam.video import spend

    usd = paid_run_estimate(st, preset)
    if usd <= 0:
        return
    if st.max_spend_usd <= 0:
        raise HTTPException(409, "A paid cloud AI model is selected but your spending limit is $0. "
                                 "Raise the limit in Settings, or switch back to the free local AI engine.")
    if usd > spend.left(st) + 1e-9:
        raise HTTPException(409, f"This run would cost about ${usd:.2f}, but only "
                                 f"${spend.left(st):.2f} is left of your ${st.max_spend_usd:.2f} limit.")
    try:
        ok = confirmed is not None and float(confirmed) + 1e-9 >= usd
    except (TypeError, ValueError):
        ok = False
    if not ok:
        raise HTTPException(402, {"needs_confirmation": True, "usd": usd,
                                  "left_usd": round(spend.left(st), 2),
                                  "message": f"This run uses a paid cloud AI model and may cost about ${usd:.2f}."})
    spend.record(st, usd, "cloud AI model run (estimate)", cid)


def _get(ss, cid: str) -> Campaign:
    c = ss.get(Campaign, cid)
    if not c:
        raise HTTPException(404, "That campaign doesn't exist any more.")
    return c


def _latest_job(ss, cid: str) -> Job | None:
    return ss.exec(select(Job).where(Job.campaign_id == cid).order_by(col(Job.created).desc())).first()


def _camp_out(c: Campaign) -> dict:
    return {
        "id": c.id, "name": c.name, "status": c.status, "mode": c.mode, "preset": c.preset,
        "team_preset": c.team_preset, "is_demo": c.is_demo, "headline": c.headline,
        "created": c.created, "updated": c.updated, "product": c.product, "folder": c.folder,
        "experiment_id": c.experiment_id,
    }


def _job_out(j: Job) -> dict:
    return {
        "id": j.id, "status": j.status, "error": j.error_plain, "created": j.created,
        "started": j.started, "finished": j.finished, "usage": json.loads(j.usage_json or "{}"),
    }


def _dec_out(d: Decision) -> dict:
    return {"id": d.id, "kind": d.kind, "payload": json.loads(d.payload_json), "status": d.status}


def _ev_out(e: Event) -> dict:
    return {"id": e.id, "ts": e.ts, "agent": e.agent, "role": e.role, "status": e.status,
            "message": e.message, "partial_text": e.partial_text, "progress": e.progress}


# --- process management ----------------------------------------------------------


def start_worker() -> tuple[mp.Process, Any]:
    ctx = mp.get_context("spawn")
    stop = ctx.Event()
    env = {k: v for k, v in os.environ.items() if k.startswith("ADTEAM_")}
    from adteam.api.worker import process_entry

    p = ctx.Process(target=process_entry, args=(env, stop), daemon=True, name="adteam-worker")
    p.start()
    return p, stop


def watch_worker(holder: list, stopping: threading.Event, start=start_worker, interval: float = 2.0) -> None:
    """Restart the worker if its process dies, and tell the job it was running.

    A native crash (a bad DLL, out of memory in a model) kills the process with no exception, so
    nothing inside the worker can report it. ``holder`` is the live [process, stop flag].
    """
    from adteam.api.worker import note_worker_crash

    crashes: dict[str, int] = {}
    restarts = 0
    while not stopping.wait(interval):
        if holder[0].is_alive():
            continue
        code = holder[0].exitcode
        log.error("the worker process died (exit code %s, restart %s)", code, restarts + 1)
        give_up = restarts >= MAX_WORKER_RESTARTS
        note_worker_crash(crashes, code, give_up=give_up)
        if give_up:
            return
        restarts += 1
        holder[:] = start()


def serve(port: int = 0, open_browser: bool = False, token: str | None = None,
          on_ready=None, with_worker: bool = True, stop_event: threading.Event | None = None) -> None:
    """Run the API (blocking). ``on_ready(url)`` is called once it is listening."""
    import uvicorn

    token = token or new_token()
    from adteam import secrets
    from adteam.maintenance import setup_logging

    st = get_settings()
    setup_logging(st, "app")
    secrets.apply_to_env(st.app_data_dir)
    box = PortBox()
    box.port = port or free_port()
    app = create_app(token, box)
    url = f"http://127.0.0.1:{box.port}/?token={token}"
    holder: list = []
    stopping = threading.Event()
    watcher = None
    if with_worker:
        holder[:] = start_worker()
        watcher = threading.Thread(target=watch_worker, args=(holder, stopping), daemon=True, name="adteam-watch")
        watcher.start()
    config = uvicorn.Config(app, host="127.0.0.1", port=box.port, log_level="warning")
    server = uvicorn.Server(config)

    def ready_watch():
        while not server.started:
            time.sleep(0.05)
        print(f"AdTeam is running at {url}", flush=True)
        if on_ready:
            on_ready(url)
        elif open_browser:
            webbrowser.open(url)

    threading.Thread(target=ready_watch, daemon=True).start()
    if stop_event is not None:
        def stop_watch():
            stop_event.wait()
            server.should_exit = True

        threading.Thread(target=stop_watch, daemon=True).start()
    try:
        server.run()
    finally:
        stopping.set()
        if watcher is not None:
            watcher.join(timeout=5)
        if holder:
            holder[1].set()
            holder[0].join(timeout=5)
