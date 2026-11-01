"""AdTeam's app entry point (dev launcher and the installed ``AdTeam.exe``).

Starts the local API (random free port, per-launch token) and the background worker, then
opens a native window with pywebview (Windows' built-in WebView2). If WebView2 isn't
available it falls back to the default browser.

- One copy at a time: ``<appdata>/instance.json`` holds the running copy's address, so a second
  launch just opens a window onto it.
- Closing the window doesn't stop a run (§9.1): the app keeps working in the background, shows a
  notification when the run finishes or needs you, and quits once nothing is running and no
  window has talked to it for a while.
- ``--serve-only`` runs without a window (installed-app smoke test, support).
- ``--self-check RESULT_JSON`` tests the native voice libraries and exits (installed-app smoke test).
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import threading
import time
from pathlib import Path

if not getattr(sys, "frozen", False):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

if sys.stdout is None or sys.stderr is None:
    # The installed app has no console (PyInstaller console=False): stdout/stderr are None, and
    # uvicorn's logging setup calls sys.stdout.isatty(). Send them to a log file instead.
    _logs = Path(os.environ.get("ADTEAM_APP_DATA_DIR") or Path(os.environ.get("LOCALAPPDATA", Path.home())) / "AdTeam") / "logs"
    _logs.mkdir(parents=True, exist_ok=True)
    _out = open(_logs / "console.log", "a", encoding="utf-8", buffering=1)  # noqa: SIM115
    sys.stdout = sys.stdout or _out
    sys.stderr = sys.stderr or _out

IDLE_QUIT_S = 120


def _instance_file() -> Path:
    from adteam.config import get_settings

    return get_settings().app_data_dir / "instance.json"


def _running_copy() -> str | None:
    """URL of an AdTeam that is already running for this user, if any."""
    import httpx

    f = _instance_file()
    try:
        d = json.loads(f.read_text(encoding="utf-8"))
        r = httpx.get(f"http://127.0.0.1:{d['port']}/api/health",
                      headers={"Authorization": f"Bearer {d['token']}"}, timeout=2)
        if r.status_code == 200:
            return f"http://127.0.0.1:{d['port']}/?token={d['token']}"
    except (OSError, ValueError, KeyError, httpx.HTTPError):
        pass
    return None


def _window(url: str) -> bool:
    """Show the app window; returns when it is closed. False if no window could be opened."""
    try:
        import webview

        webview.create_window("AdTeam", url, width=1366, height=860, min_size=(1024, 680))
        webview.start(private_mode=False, storage_path=str(_instance_file().parent / "webview"))
        return True
    except Exception as e:  # noqa: BLE001 - WebView2 missing or pywebview not installed
        import webbrowser

        print(f"Opening in your browser instead ({e}).")
        webbrowser.open(url)
        return False


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(prog="AdTeam")
    ap.add_argument("--serve-only", action="store_true", help="run without a window")
    ap.add_argument("--port", type=int, default=0)
    ap.add_argument("--token", default=None)
    ap.add_argument("--self-check", metavar="RESULT_JSON", help="test the voice libraries and exit")
    ap.add_argument("--self-check-sketch", action="store_true", help="also test the sketch model")
    args = ap.parse_args(argv)

    if args.self_check:
        from adteam.config import get_settings
        from adteam.maintenance import self_check

        Path(args.self_check).write_text(
            json.dumps(self_check(get_settings(), sketch=args.self_check_sketch)), encoding="utf-8")
        return

    if not args.serve_only and (url := _running_copy()):
        _window(url)  # the running copy keeps doing the work
        return

    from adteam.api.auth import new_token
    from adteam.api.server import LAST_SEEN, active_jobs, free_port, serve
    from adteam.config import get_settings

    token = args.token or new_token()
    port = args.port or free_port()
    stop = threading.Event()
    ready: dict[str, str] = {}
    t = threading.Thread(
        target=serve,
        kwargs={"port": port, "token": token, "stop_event": stop,
                "on_ready": lambda u: ready.setdefault("url", u)},
        daemon=True,
        name="adteam-api",
    )
    t.start()
    for _ in range(600):
        if "url" in ready or not t.is_alive():
            break
        time.sleep(0.05)
    url = ready.get("url") or f"http://127.0.0.1:{port}/?token={token}"
    inst = _instance_file()
    inst.write_text(json.dumps({"port": port, "token": token, "pid": os.getpid()}), encoding="utf-8")
    try:
        if args.serve_only:
            print(f"AdTeam is running at {url}", flush=True)
            while t.is_alive():
                time.sleep(1)
            return
        windowed = _window(url)
        if windowed and active_jobs():
            from adteam.notify import notify

            notify(get_settings(), "AdTeam is still working",
                   "Your campaign keeps running in the background. We'll let you know when it's done.")
        # Background mode: keep going while a run is active or a window (browser or another
        # launch) is still using us.
        LAST_SEEN[0] = time.time() if windowed else LAST_SEEN[0]
        while t.is_alive():
            if not active_jobs(waiting_too=True) and time.time() - LAST_SEEN[0] > IDLE_QUIT_S:
                break
            time.sleep(5)
    except KeyboardInterrupt:
        pass
    finally:
        stop.set()
        t.join(timeout=15)
        try:
            if json.loads(inst.read_text(encoding="utf-8")).get("pid") == os.getpid():
                inst.unlink()
        except (OSError, ValueError):
            pass


if __name__ == "__main__":
    import multiprocessing

    multiprocessing.freeze_support()
    main()
