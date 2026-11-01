"""Hardware check, AI engine (Ollama) status/start/pull, and run-time estimates."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path

import httpx
import psutil

from adteam.config import EMBED_MODEL, PRESETS, Settings

OLLAMA_DOWNLOAD_PAGE = "https://ollama.com/download/windows"

# Seconds per LLM call on the reference machine (i5-1035G1, 8 GB), used until this computer
# has measured its own speed. Updated from the P1 benchmark runs in BUILD_LOG.md.
DEFAULT_SECONDS_PER_CALL = {"qwen3.5:2b": 71.0, "qwen3.5:4b": 157.0}


def record_speed(settings: Settings, preset: str, usage: dict) -> None:
    """Remember this computer's real seconds-per-call so later estimates are accurate."""
    from adteam.config import save_user_settings, user_settings_file

    tm = settings.tier_model("worker", preset)
    if tm.provider != "ollama" or not usage.get("calls"):
        return
    if settings.tier_model("strategic", preset).model != tm.model:
        return  # mixed models: the average can't be credited to one model
    spc = usage["seconds"] / usage["calls"]
    f = user_settings_file(settings.app_data_dir)
    old: dict = {}
    if f.exists():
        try:
            old = json.loads(f.read_text(encoding="utf-8")).get("seconds_per_call") or {}
        except (OSError, json.JSONDecodeError):
            old = {}
    prev = old.get(tm.model)
    old[tm.model] = round(spc if prev is None else 0.5 * prev + 0.5 * spc, 1)
    save_user_settings({"seconds_per_call": old})


def hardware() -> dict:
    vm = psutil.virtual_memory()
    disk = shutil.disk_usage(Path.home())
    ram_gb = vm.total / 1024**3
    cores = psutil.cpu_count(logical=False) or 1
    if ram_gb < 12 or cores <= 2:
        rec = "speed"
    elif ram_gb < 14:
        rec = "balanced"
    else:
        rec = "quality"
    return {
        "ram_gb": round(ram_gb, 1),
        "ram_free_gb": round(vm.available / 1024**3, 1),
        "cores": cores,
        "threads": psutil.cpu_count() or cores,
        "disk_free_gb": round(disk.free / 1024**3, 1),
        "os": f"{sys.platform}",
        "recommended_preset": rec,
        "reason": _reason(rec, ram_gb, cores),
    }


def _reason(rec: str, ram: float, cores: int) -> str:
    if rec == "speed":
        return f"This computer has {ram:.0f} GB of memory and {cores} cores, so the faster, smaller AI model is the best fit: a full campaign takes about half an hour."
    if rec == "balanced":
        return f"This computer has {ram:.0f} GB of memory and {cores} cores: enough for good quality at a reasonable speed."
    return f"This computer has {ram:.0f} GB of memory and {cores} cores, so it can run the highest quality setting."


def ollama_exe() -> str | None:
    found = shutil.which("ollama")
    if found:
        return found
    if sys.platform == "win32":
        p = Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Ollama" / "ollama.exe"
        if p.exists():
            return str(p)
    return None


def ollama_status(settings: Settings) -> dict:
    exe = ollama_exe()
    running, version, models = False, None, []
    try:
        r = httpx.get(f"{settings.ollama_url}/api/version", timeout=2)
        running = r.status_code == 200
        version = r.json().get("version")
        tags = httpx.get(f"{settings.ollama_url}/api/tags", timeout=5).json()
        models = [m["name"] for m in tags.get("models", [])]
    except (httpx.HTTPError, ValueError):
        pass
    needed = required_models(settings)
    have = {m.split(":latest")[0] if m.endswith(":latest") else m for m in models}
    missing = [m for m in needed if m not in have and f"{m}:latest" not in models]
    return {
        "installed": exe is not None or running,
        "running": running,
        "version": version,
        "models": models,
        "required": needed,
        "missing": missing,
        "download_page": OLLAMA_DOWNLOAD_PAGE,
    }


def required_models(settings: Settings, preset: str | None = None) -> list[str]:
    out: list[str] = []
    for tier in ("strategic", "worker"):
        tm = settings.tier_model(tier, preset)  # type: ignore[arg-type]
        if tm.provider == "ollama" and tm.model not in out:
            out.append(tm.model)
    if settings.embed.provider == "ollama":
        out.append(settings.embed.model or EMBED_MODEL)
    return out


def start_ollama() -> bool:
    exe = ollama_exe()
    if not exe:
        return False
    flags = 0
    if sys.platform == "win32":
        flags = subprocess.CREATE_NO_WINDOW | subprocess.DETACHED_PROCESS  # type: ignore[attr-defined]
    subprocess.Popen([exe, "serve"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     stdin=subprocess.DEVNULL, creationflags=flags, close_fds=True)
    return True


def pull_model(settings: Settings, model: str) -> Iterator[dict]:
    """Stream Ollama's pull progress as {status, completed, total, percent}."""
    with httpx.stream("POST", f"{settings.ollama_url}/api/pull",
                      json={"model": model, "stream": True}, timeout=None) as r:
        for line in r.iter_lines():
            if not line:
                continue
            d = json.loads(line)
            total, done = d.get("total") or 0, d.get("completed") or 0
            d["percent"] = round(100 * done / total, 1) if total else None
            yield d


def calls_per_tier(preset: str) -> dict[str, float]:
    """Expected LLM calls per tier for one run, including the usual review-loop rounds."""
    p = PRESETS[preset]
    loops = min(p.max_review_rounds, 1)  # most runs need at most one revision per gate
    # strategic: brief, strategy (+revision), critic x2 (+re-review), concepts, asset review
    # (+re-review), analysis
    strategic = 1 + 1 + 2 + 1 + 1 + 1 + loops * 3
    # worker: research, messaging, N platforms + landing/email + social, storyboard, media,
    # partners, PR, compliance (+copy revisions and re-check)
    worker = 2 + p.copy_platforms + 2 + 1 + 1 + 2 + 1 + loops * 3
    return {"strategic": strategic, "worker": worker}


def calls_per_run(preset: str) -> int:
    return int(sum(calls_per_tier(preset).values()))


def _spc(settings: Settings, tier: str, preset: str, measured: dict) -> tuple[float, str, bool]:
    tm = settings.tier_model(tier, preset)  # type: ignore[arg-type]
    if tm.provider == "fake":
        return 0.5, "demo", False
    if tm.provider in ("anthropic", "openai_compatible"):
        return 15.0, tm.model, False
    got = measured.get(tm.model)
    return float(got or DEFAULT_SECONDS_PER_CALL.get(tm.model, 120.0)), tm.model, bool(got)


def estimate_minutes(settings: Settings, preset: str, measured: dict | None = None) -> dict:
    """Estimated run time on this computer, from measured speed when we have it."""
    measured = measured or {}
    calls = calls_per_tier(preset)
    secs = 0.0
    models, was_measured = [], True
    for tier, n in calls.items():
        spc, model, m = _spc(settings, tier, preset, measured)
        secs += n * spc
        models.append(model)
        was_measured = was_measured and m
    mins = secs / 60
    return {"minutes": round(mins, 1), "low": round(mins * 0.8, 1), "high": round(mins * 1.3, 1),
            "calls": calls_per_run(preset), "model": " + ".join(dict.fromkeys(models)),
            "measured": was_measured}


def unload_ollama(settings: Settings) -> list[str]:
    """Ask Ollama to drop every loaded model now (keep_alive 0) to free RAM for media work."""
    dropped = []
    try:
        with httpx.Client(base_url=settings.ollama_url, timeout=10) as c:
            for m in c.get("/api/ps").json().get("models", []):
                name = m.get("name") or m.get("model")
                if name:
                    c.post("/api/generate", json={"model": name, "keep_alive": 0})
                    dropped.append(name)
    except (httpx.HTTPError, ValueError):
        pass  # Ollama not running: nothing to free
    return dropped
