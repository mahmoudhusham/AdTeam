"""Settings page (§9.2.10) and first-run extras (§9.2.1): every setting, cloud keys, team,
backup/restore, diagnostics, experiment tracker, AI-engine installer, in-app user guide."""

from __future__ import annotations

import asyncio
import json
import subprocess
import sys
import tempfile
import threading
from pathlib import Path

import httpx
from fastapi import APIRouter, Body, HTTPException, Request
from fastapi.responses import FileResponse, PlainTextResponse
from sse_starlette.sse import EventSourceResponse

from adteam import maintenance, secrets, system, tracker
from adteam.agents.factory import ROLES, AgentSpec, Team, TeamConfigError, validate_team
from adteam.config import (
    PRESETS,
    Settings,
    get_settings,
    project_root,
    save_user_settings,
    user_settings_file,
)
from adteam.video import spend

router = APIRouter()

PROVIDERS = ("ollama", "anthropic", "openai_compatible", "fake")
PAID = ("anthropic", "openai_compatible")
TEAMS = ("lean11", "full17", "custom")
VIDEO_KEYS = {"quality": ("standard", "draft", "preview"), "voice": bool, "sketches": bool,
              "cloud_voice": bool, "formats": list}
# Rough tokens per call, for the paid-model cost estimate (prompts are short digests, §conventions).
TOKENS_IN, TOKENS_OUT = 2500, 700


def public_settings(st: Settings) -> dict:
    from adteam.video.adapters.cloud_tts import TYPICAL_AD_CHARS, cost_usd

    return {
        "preset": st.preset,
        "team_preset": st.team_preset,
        "custom_team": st.custom_team,
        "max_spend_usd": st.max_spend_usd,
        "spent_usd": spend.ledger(st)["total_usd"],
        "campaigns_dir": str(st.campaigns_dir),
        "app_data_dir": str(st.app_data_dir),
        "strategic": st.tier_model("strategic").model_dump(),
        "worker": st.tier_model("worker").model_dump(),
        "strategic_override": bool(st.strategic.model),
        "worker_override": bool(st.worker.model),
        "notifications": st.notifications,
        "video": {"quality": st.video.quality, "formats": st.video.formats, "voice": st.video.voice,
                  "sketches": st.video.sketches, "cloud_voice": st.video.cloud_voice},
        "cloud_voice_usd_per_ad": round(cost_usd(st, TYPICAL_AD_CHARS), 4),
        "prices": st.cloud_prices.model_dump(),
        "keys": secrets.status(st.app_data_dir),
    }


def _saved() -> dict:
    f = user_settings_file(get_settings().app_data_dir)
    try:
        return json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}
    except (OSError, json.JSONDecodeError):
        return {}


def _check_custom(custom: dict) -> dict:
    """Validate a Settings -> Team grouping: every role covered exactly once."""
    if not isinstance(custom, dict) or not custom:
        raise HTTPException(400, "Give the custom team at least one agent.")
    from adteam.agents.factory import CODE_CAPABLE

    clean: dict = {}
    for aid, a in custom.items():
        roles = [r for r in (a.get("roles") or []) if isinstance(r, str)]
        if not roles:
            continue  # an empty agent is simply dropped
        clean[str(aid)] = {"title": str(a.get("title") or aid)[:40], "roles": roles,
                           "tier": a.get("tier") if a.get("tier") in ("strategic", "worker") else "worker",
                           "avatar": str(a.get("avatar") or "person")}
    agents = {k: AgentSpec(k, v["title"], v["roles"], v["tier"], v["avatar"]) for k, v in clean.items()}
    covered = {r for v in clean.values() for r in v["roles"]}
    code = [r for r in sorted(CODE_CAPABLE) if r not in covered]
    try:
        validate_team(Team("custom", "", agents, code))
    except TeamConfigError as e:
        raise HTTPException(400, str(e)) from e
    return clean


@router.get("/api/settings")
def get_all():
    return public_settings(get_settings())


@router.put("/api/settings")
def put_all(body: dict = Body(...)):
    st = get_settings()
    saved = _saved()
    upd: dict = {}
    if "preset" in body:
        if body["preset"] not in PRESETS:
            raise HTTPException(400, "Unknown speed preset.")
        upd["preset"] = body["preset"]
    if "team_preset" in body:
        if body["team_preset"] not in TEAMS:
            raise HTTPException(400, "Unknown team.")
        upd["team_preset"] = body["team_preset"]
    if "custom_team" in body:
        upd["custom_team"] = _check_custom(body["custom_team"])
    if "max_spend_usd" in body:
        try:
            cap = float(body["max_spend_usd"])
        except (TypeError, ValueError) as e:
            raise HTTPException(400, "The spending limit must be a number.") from e
        if cap < 0 or cap > 10_000:
            raise HTTPException(400, "Pick a spending limit between $0 and $10,000.")
        upd["max_spend_usd"] = round(cap, 2)
    if "temperature" in body:
        upd["temperature"] = min(1.5, max(0.0, float(body["temperature"])))
    if "notifications" in body:
        upd["notifications"] = bool(body["notifications"])
    if "campaigns_dir" in body:
        p = Path(str(body["campaigns_dir"])).expanduser()
        try:
            p.mkdir(parents=True, exist_ok=True)
            (p / ".adteam-write-test").write_text("ok", encoding="utf-8")
            (p / ".adteam-write-test").unlink()
        except OSError as e:
            raise HTTPException(400, "AdTeam can't save files in that folder. Pick another one.") from e
        upd["campaigns_dir"] = str(p)
    for tier in ("strategic", "worker"):
        if tier in body:
            t = body[tier] or {}
            if t.get("provider") not in PROVIDERS:
                raise HTTPException(400, "Unknown AI engine.")
            upd[tier] = {"provider": t["provider"], "model": str(t.get("model") or "").strip(),
                         "base_url": (str(t.get("base_url")).strip() or None) if t.get("base_url") else None}
            if t["provider"] == "ollama" and upd[tier]["model"] in ("", st.preset_obj().strategic_model,
                                                                    st.preset_obj().worker_model):
                upd[tier]["model"] = ""  # follow the speed preset
    if "video" in body:
        v = {**(saved.get("video") or {})}
        for k, rule in VIDEO_KEYS.items():
            if k not in body["video"]:
                continue
            val = body["video"][k]
            if rule is bool:
                v[k] = bool(val)
            elif rule is list:
                fm = [f for f in val if f in ("9:16", "1:1", "16:9")]
                if not fm:
                    raise HTTPException(400, "Pick at least one video shape.")
                v[k] = fm
            elif val in rule:
                v[k] = val
        upd["video"] = v
    return public_settings(save_user_settings(upd))


@router.put("/api/settings/keys")
def put_keys(body: dict = Body(...)):
    st = get_settings()
    for name, value in body.items():
        if name not in secrets.KEYS:
            raise HTTPException(400, "Unknown key.")
        secrets.set_key(st.app_data_dir, name, str(value or ""))
    return public_settings(st)


@router.get("/api/team/roles")
def team_roles():
    return {"roles": list(ROLES)}


# --- paid-model cost (used by /start) -------------------------------------------------


def paid_run_estimate(st: Settings, preset: str) -> float:
    """Money one run on a paid cloud model may cost (0 when every tier is local)."""
    cp = st.cloud_prices
    calls = system.calls_per_tier(preset)
    usd = 0.0
    for tier, n in calls.items():
        if st.tier_model(tier, preset).provider in PAID:  # type: ignore[arg-type]
            usd += n * (TOKENS_IN * cp.llm_input_usd_per_mtok + TOKENS_OUT * cp.llm_output_usd_per_mtok) / 1e6
    return round(usd, 2)


# --- backup / restore / diagnostics / tracker ------------------------------------------


@router.get("/api/backup")
def backup(campaigns: bool = True):
    st = get_settings()
    out = maintenance.make_backup(st, maintenance.default_backup_path(st), campaigns=campaigns)
    return FileResponse(out, media_type="application/zip", filename=out.name)


@router.put("/api/restore")
async def restore(request: Request):
    st = get_settings()
    with tempfile.NamedTemporaryFile(suffix=".zip", delete=False, dir=st.app_data_dir) as fh:
        async for chunk in request.stream():
            fh.write(chunk)
        tmp = Path(fh.name)
    try:
        return {"ok": True, **maintenance.restore_backup(st, tmp)}
    except maintenance.BackupError as e:
        raise HTTPException(400, str(e)) from e
    finally:
        tmp.unlink(missing_ok=True)


@router.get("/api/diagnostics")
def diagnostics():
    return PlainTextResponse(maintenance.diagnostics(get_settings()))


@router.get("/api/tracker/runs")
def tracker_runs():
    return {"runs": tracker.runs(get_settings().app_data_dir),
            "full_ui": tracker.full_ui_available()}


@router.post("/api/tracker/open-full")
def tracker_open_full():
    url = tracker.open_full_ui(get_settings().app_data_dir)
    if not url:
        raise HTTPException(404, "The full MLflow tracker isn't installed. The list here shows the same runs.")
    return {"url": url}


# --- AI engine installer (first run) --------------------------------------------------


def _installer_path(st: Settings) -> Path:
    return st.app_data_dir / "downloads" / "OllamaSetup.exe"


@router.get("/api/ollama/installer-info")
def installer_info():
    st = get_settings()
    size = 0
    try:
        r = httpx.head(st.ollama_installer_url, follow_redirects=True, timeout=10)
        size = int(r.headers.get("content-length") or 0)
    except (httpx.HTTPError, ValueError):
        pass
    return {"url": st.ollama_installer_url, "size_mb": round(size / 1e6) if size else None}


def _signed_by_ollama(exe: Path) -> bool:
    """Only open an installer with a valid Authenticode signature from Ollama (Windows)."""
    if sys.platform != "win32":
        return False
    ps = (f"$s = Get-AuthenticodeSignature -LiteralPath '{exe}'; "
          "if ($s.Status -eq 'Valid' -and $s.SignerCertificate.Subject -match 'Ollama') { 'ok' }")
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", ps],
                           capture_output=True, text=True, timeout=60,
                           creationflags=subprocess.CREATE_NO_WINDOW)  # type: ignore[attr-defined]
    except (OSError, subprocess.SubprocessError):
        return False
    return r.stdout.strip() == "ok"


@router.get("/api/ollama/install")
async def install_ollama():
    """Download the official Ollama installer (after the user agreed in the GUI) and open it."""
    st = get_settings()
    dest = _installer_path(st)
    queue: asyncio.Queue = asyncio.Queue()
    loop = asyncio.get_running_loop()

    def put(d: dict) -> None:
        loop.call_soon_threadsafe(queue.put_nowait, d)

    def work():
        try:
            dest.parent.mkdir(parents=True, exist_ok=True)
            part = dest.with_suffix(".part")
            with httpx.stream("GET", st.ollama_installer_url, follow_redirects=True,
                              timeout=httpx.Timeout(30, read=300)) as r:
                r.raise_for_status()
                total = int(r.headers.get("content-length") or 0)
                got, last = 0, -1.0
                with part.open("wb") as fh:
                    for chunk in r.iter_bytes(1 << 20):
                        fh.write(chunk)
                        got += len(chunk)
                        pct = got / total if total else 0
                        if pct - last >= 0.01:
                            last = pct
                            put({"status": "downloading", "completed": got, "total": total,
                                 "percent": round(100 * pct, 1) if total else None})
            part.replace(dest)
            launched = False
            if st.ollama_installer_launch and not _signed_by_ollama(dest):
                dest.unlink(missing_ok=True)
                put({"status": "error", "done": True, "detail": "signature check failed",
                     "message": "The downloaded installer isn't signed by Ollama, so AdTeam deleted it. "
                                "Use the download page instead."})
                return
            if st.ollama_installer_launch:
                flags = subprocess.DETACHED_PROCESS if sys.platform == "win32" else 0  # type: ignore[attr-defined]
                subprocess.Popen([str(dest)], creationflags=flags, close_fds=True)
                launched = True
            put({"status": "success", "done": True, "launched": launched, "path": str(dest)})
        except Exception as e:  # noqa: BLE001
            put({"status": "error", "done": True, "detail": str(e),
                 "message": "The download stopped. Check your internet connection and try again."})

    threading.Thread(target=work, daemon=True).start()

    async def gen():
        while True:
            d = await queue.get()
            yield {"data": json.dumps(d)}
            if d.get("done"):
                break

    return EventSourceResponse(gen())


# --- in-app user guide -----------------------------------------------------------------


@router.get("/api/help/guide")
def guide():
    f = project_root() / "docs" / "USER_GUIDE.md"
    if not f.exists():
        raise HTTPException(404, "The user guide isn't included in this copy of AdTeam.")
    return PlainTextResponse(f.read_text(encoding="utf-8"))


@router.get("/api/help/image/{name}")
def guide_image(name: str):
    if "/" in name or "\\" in name or ".." in name or not name.endswith(".png"):
        raise HTTPException(404, "No such picture.")
    for d in (project_root() / "docs" / "guide", project_root() / "docs" / "screenshots"):
        if (d / name).is_file():
            return FileResponse(d / name, media_type="image/png")
    raise HTTPException(404, "No such picture.")
