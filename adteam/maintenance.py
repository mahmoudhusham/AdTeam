"""Settings -> Data: backup and restore, and "Copy diagnostic info" for support (§9.2.10).

A backup is one ZIP: the databases (copied with SQLite's online backup, so a running app is
fine), settings, learnings, learned priors, the spend ledger, and optionally every campaign
folder. Downloaded add-on models and cloud keys are left out: models can be downloaded again,
and keys are encrypted for this Windows user only.
"""

from __future__ import annotations

import json
import platform
import re
import sqlite3
import sys
import tempfile
import time
import zipfile
from pathlib import Path

from sqlmodel import col, select

from adteam.config import Settings, get_settings
from adteam.storage import Campaign, Job, session

VERSION = "1.0.0"
DATABASES = ("adteam.db", "checkpoints.db", "mlflow.db")
FILES = ("settings.json", "learnings.jsonl", "priors_learned.json", "spend.json")
MANIFEST = "adteam-backup.json"


class BackupError(ValueError):
    """Plain-language problem with a backup file."""


def _sqlite_copy(src: Path, dst: Path) -> None:
    with sqlite3.connect(src) as a, sqlite3.connect(dst) as b:
        a.backup(b)
    b.close()
    a.close()


def make_backup(settings: Settings, out: Path, *, campaigns: bool = True) -> Path:
    app = settings.app_data_dir
    out.parent.mkdir(parents=True, exist_ok=True)
    names: list[str] = []
    with tempfile.TemporaryDirectory() as td, zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for name in DATABASES:
            if (app / name).exists():
                tmp = Path(td) / name
                _sqlite_copy(app / name, tmp)
                z.write(tmp, f"appdata/{name}")
                names.append(name)
        for name in FILES:
            if (app / name).exists():
                z.write(app / name, f"appdata/{name}")
                names.append(name)
        n_camps = 0
        if campaigns and settings.campaigns_dir.exists():
            for d in sorted(p for p in settings.campaigns_dir.iterdir() if p.is_dir()):
                if d.name.lower() == "backups":
                    continue
                n_camps += 1
                for f in d.rglob("*"):
                    if f.is_file():
                        z.write(f, "campaigns/" + f.relative_to(settings.campaigns_dir).as_posix())
        z.writestr(MANIFEST, json.dumps({
            "app": "AdTeam", "version": VERSION, "created": time.time(),
            "files": names, "campaign_folders": n_camps,
        }, indent=2))
    return out


def _busy(settings: Settings) -> bool:
    with session(settings.db_path) as s:
        return s.exec(select(Job).where(col(Job.status).in_(["running", "queued"]))).first() is not None


def restore_backup(settings: Settings, zip_path: Path) -> dict:
    """Put a backup back. Campaign folders that already exist are kept as they are."""
    try:
        z = zipfile.ZipFile(zip_path)
    except zipfile.BadZipFile as e:
        raise BackupError("That file isn't an AdTeam backup (it isn't a ZIP file).") from e
    with z:
        try:
            manifest = json.loads(z.read(MANIFEST))
        except (KeyError, ValueError) as e:
            raise BackupError("That ZIP file isn't an AdTeam backup.") from e
        if manifest.get("app") != "AdTeam":
            raise BackupError("That ZIP file isn't an AdTeam backup.")
        if _busy(settings):
            raise BackupError("A campaign is running. Wait for it to finish (or pause it), then restore.")
        app, camps = settings.app_data_dir, settings.campaigns_dir
        restored, skipped = 0, 0
        with tempfile.TemporaryDirectory() as td:
            for info in z.infolist():
                name = info.filename
                if info.is_dir() or name == MANIFEST:
                    continue
                parts = Path(name).parts
                if ".." in parts or Path(name).is_absolute() or ":" in name:
                    raise BackupError("That backup file is damaged.")
                if parts[0] == "appdata" and len(parts) == 2 and parts[1] in DATABASES:
                    tmp = Path(td) / parts[1]
                    tmp.write_bytes(z.read(info))
                    _sqlite_copy(tmp, app / parts[1])
                elif parts[0] == "appdata" and len(parts) == 2 and parts[1] in FILES:
                    (app / parts[1]).write_bytes(z.read(info))
                elif parts[0] == "campaigns" and len(parts) >= 3:
                    dest = camps.joinpath(*parts[1:])
                    if (camps / parts[1]).exists() and not (Path(td) / "new" / parts[1]).exists():
                        skipped += 1
                        continue
                    (Path(td) / "new" / parts[1]).mkdir(parents=True, exist_ok=True)
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    dest.write_bytes(z.read(info))
                    restored += 1
    get_settings.cache_clear()
    settings = get_settings()
    _repoint_folders(settings)
    return {"files": manifest.get("files", []), "campaign_files": restored,
            "kept_existing": skipped > 0}


def _repoint_folders(settings: Settings) -> None:
    """A backup from another computer/folder: point campaigns at their restored folder."""
    with session(settings.db_path) as s:
        for c in s.exec(select(Campaign)).all():
            if c.folder and Path(c.folder).parent != settings.campaigns_dir:
                here = settings.campaigns_dir / Path(c.folder).name
                if here.exists():
                    c.folder = str(here)
                    s.add(c)
        s.commit()


# --- diagnostics ------------------------------------------------------------------------

_SECRET = re.compile(r"(token=|Bearer |sk-|key[\"']?\s*[:=]\s*[\"']?)[A-Za-z0-9_\-.:]{6,}", re.I)


def redact(text: str) -> str:
    text = _SECRET.sub(lambda m: m.group(1) + "[hidden]", text)
    home = str(Path.home())
    return text.replace(home, "%USERPROFILE%") if home else text


def diagnostics(settings: Settings) -> str:
    """Plain text a user can paste to support. Never contains keys or tokens."""
    from adteam import secrets, system

    hw = system.hardware()
    ol = system.ollama_status(settings)
    lines = [
        f"AdTeam {VERSION} ({'installed app' if getattr(sys, 'frozen', False) else 'developer run'})",
        f"Windows/OS: {platform.platform()}",
        f"Python: {sys.version.split()[0]}",
        f"CPU: {hw.get('cpu_name', '')} - {hw.get('cores')} cores / {hw.get('threads')} threads",
        f"Memory: {hw.get('ram_gb', 0):.1f} GB ({hw.get('ram_free_gb', 0):.1f} GB free); "
        f"disk free {hw.get('disk_free_gb', 0):.0f} GB",
        f"AI engine: installed={ol.get('installed')} running={ol.get('running')} "
        f"version={ol.get('version')}",
        f"Models: {', '.join(ol.get('models') or []) or 'none'}; missing: "
        f"{', '.join(ol.get('missing') or []) or 'none'}",
        f"Speed preset: {settings.preset}; team: {settings.team_preset}; spending cap: "
        f"${settings.max_spend_usd:.2f}",
        f"Strategic tier: {settings.tier_model('strategic').provider}/"
        f"{settings.tier_model('strategic').model}; worker tier: "
        f"{settings.tier_model('worker').provider}/{settings.tier_model('worker').model}",
        "Cloud keys set: " + (", ".join(k for k, v in secrets.status(settings.app_data_dir).items()
                                        if v["set"]) or "none"),
        f"Video: quality={settings.video.quality} formats={','.join(settings.video.formats)} "
        f"voice={settings.video.voice} sketches={settings.video.sketches}",
        f"Folders: app data {settings.app_data_dir}; campaigns {settings.campaigns_dir}",
    ]
    try:
        with session(settings.db_path) as s:
            camps = s.exec(select(Campaign)).all()
            jobs = s.exec(select(Job).order_by(col(Job.created).desc()).limit(8)).all()
        lines.append(f"Campaigns: {len(camps)}")
        for j in jobs:
            lines.append(f"  job {j.id[:8]} {j.kind} {j.status}"
                         + (f": {j.error_plain}" if j.error_plain else "")
                         + (f" | {(j.error_detail or '').strip().splitlines()[-1][:300]}"
                            if j.error_detail else ""))
    except Exception as e:  # noqa: BLE001 - diagnostics must always produce something
        lines.append(f"Database: unreadable ({type(e).__name__})")
    log = settings.logs_dir / "adteam.log"
    if log.exists():
        tail = log.read_text(encoding="utf-8", errors="replace").splitlines()[-60:]
        lines += ["", "Recent log:"] + tail
    return redact("\n".join(lines))


def self_check(settings: Settings, *, sketch: bool = False) -> dict:
    """Load the native media libraries and make real output with whatever add-ons are installed.

    A broken bundle crashes the process here, so the caller checks the exit code as well. Only
    reads the models; used by ``AdTeam.exe --self-check`` and scripts/installed_smoke.py.
    """
    import onnxruntime

    from adteam.video import tts
    from adteam.video.models import SKETCH, sketch_runtime_ok

    out = {"version": VERSION, "onnxruntime": onnxruntime.__version__, "voice": "skipped: no voice installed",
           "sketch": "skipped"}
    engine = tts.engine_for(settings, "en")
    if engine in ("kokoro", "piper"):
        v = tts.synth(settings, "This is a short voice check.", "en", 1.0, engine)
        if v.seconds <= 0:
            raise RuntimeError("the voice made no sound")
        out["voice"] = f"{engine}: {v.seconds:.1f} s"
    if sketch and SKETCH.installed(settings) and sketch_runtime_ok():
        from adteam.video import sketch as sk

        with tempfile.TemporaryDirectory() as d:
            sk.generate(settings, "a simple blue coffee cup on a table", Path(d) / "check.png")
            sk.unload()
        out["sketch"] = "ok"
    return out


def setup_logging(settings: Settings, name: str) -> None:
    """Rotating log file in <appdata>/logs (read by diagnostics)."""
    import logging
    from logging.handlers import RotatingFileHandler

    settings.logs_dir.mkdir(parents=True, exist_ok=True)
    root = logging.getLogger()
    if any(getattr(h, "_adteam", False) for h in root.handlers):
        return
    h = RotatingFileHandler(settings.logs_dir / "adteam.log", maxBytes=1_000_000, backupCount=2,
                            encoding="utf-8")
    h.setFormatter(logging.Formatter(f"%(asctime)s {name} %(levelname)s %(name)s: %(message)s"))
    h._adteam = True  # type: ignore[attr-defined]
    root.addHandler(h)
    if root.level > logging.INFO or root.level == logging.NOTSET:
        root.setLevel(logging.INFO)


def default_backup_path(settings: Settings) -> Path:
    stamp = time.strftime("%Y-%m-%d_%H%M")
    return settings.campaigns_dir / "Backups" / f"AdTeam-backup-{stamp}.zip"

