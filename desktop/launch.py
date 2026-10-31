"""Open AdTeam in its own window (dev launcher; the installed app uses the same code in P7).

Starts the local API (random free port, per-launch token) and the background worker, then
opens a native window with pywebview (Windows' built-in WebView2). If WebView2 isn't
available it falls back to the default browser.
"""

from __future__ import annotations

import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


def main() -> None:
    from adteam.api.auth import new_token
    from adteam.api.server import free_port, serve

    token = new_token()
    port = free_port()
    ready: dict[str, str] = {}
    t = threading.Thread(
        target=serve,
        kwargs={"port": port, "token": token, "on_ready": lambda url: ready.setdefault("url", url)},
        daemon=True,
        name="adteam-api",
    )
    t.start()
    for _ in range(300):
        if "url" in ready:
            break
        time.sleep(0.05)
    url = ready.get("url") or f"http://127.0.0.1:{port}/?token={token}"
    try:
        import webview

        webview.create_window("AdTeam", url, width=1366, height=860, min_size=(1024, 680))
        webview.start()
    except Exception as e:  # noqa: BLE001 - WebView2 missing or pywebview not installed
        import webbrowser

        print(f"Opening in your browser instead ({e}).")
        webbrowser.open(url)
        try:
            while t.is_alive():
                time.sleep(1)
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    import multiprocessing

    multiprocessing.freeze_support()
    main()
