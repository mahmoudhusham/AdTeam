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
DEFAULT_SECONDS_PER_CALL = {"qwen3.5:2b": 72.0, "qwen3.5:4b": 157.0}


def record_speed(settings: Settings, preset: str, usage: dict) -> None:
    """Remember this computer's real seconds-per-call so later estimates are accurate."""
    from adteam.config import save_user_settings, user_settings_file

    tm = settings.tier_model("worker", preset)
    if tm.provider != "ollama" or not usage.get("calls"):
        return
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
    if ram_gb < 7 or cores <= 2:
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
        return f"This computer has {ram:.0f} GB of memory and {cores} cores, so the faster, smaller AI model is the best fit."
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


def calls_per_run(preset: str) -> int:
    p = PRESETS[preset]
    # brief, research, messaging, strategy, concepts, N copy platforms, media plan, analysis
    return 7 + p.copy_platforms


def estimate_minutes(settings: Settings, preset: str, measured: dict | None = None) -> dict:
    """Estimated run time on this computer, from measured speed when we have it."""
    model = settings.tier_model("worker", preset).model
    provider = settings.tier_model("worker", preset).provider
    spc = (measured or {}).get(model) or DEFAULT_SECONDS_PER_CALL.get(model, 90.0)
    if provider in ("anthropic", "openai_compatible"):
        spc = 15.0
    if provider == "fake":
        spc = 0.5
    n = calls_per_run(preset)
    mins = n * spc / 60
    return {"minutes": round(mins, 1), "low": round(mins * 0.7, 1), "high": round(mins * 1.4, 1),
            "calls": n, "model": model, "measured": bool((measured or {}).get(model))}
