"""GUI end-to-end fixtures: a real AdTeam server (fake LLM) + a mock Ollama."""

from __future__ import annotations

import contextlib
import json
import os
import socket
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import httpx
import pytest

ROOT = Path(__file__).resolve().parents[2]
SHOTS = ROOT / "docs" / "screenshots"
TOKEN = "e2e-token"


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class MockOllama(BaseHTTPRequestHandler):
    models: list[str] = []

    def log_message(self, *a):
        pass

    def _json(self, obj, code=200):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/api/version":
            return self._json({"version": "0.40.13-mock"})
        if self.path == "/api/tags":
            return self._json({"models": [{"name": m} for m in MockOllama.models]})
        return self._json({}, 404)

    def do_POST(self):
        n = int(self.headers.get("Content-Length") or 0)
        body = json.loads(self.rfile.read(n) or b"{}")
        if self.path == "/api/pull":
            self.send_response(200)
            self.send_header("Content-Type", "application/x-ndjson")
            self.end_headers()
            total = 274_000_000
            for i in range(0, 11):
                line = {"status": "pulling", "digest": "sha256:abc", "total": total, "completed": total * i // 10}
                self.wfile.write((json.dumps(line) + "\n").encode())
                self.wfile.flush()
                time.sleep(0.08)
            self.wfile.write(b'{"status":"success"}\n')
            MockOllama.models.append(body.get("model", ""))
            return None
        return self._json({}, 404)


@pytest.fixture(scope="session")
def mock_ollama():
    port = _free_port()
    MockOllama.models = []
    srv = ThreadingHTTPServer(("127.0.0.1", port), MockOllama)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{port}"
    srv.shutdown()


@pytest.fixture(scope="session")
def app_url(tmp_path_factory, mock_ollama):
    exe = os.environ.get("ADTEAM_E2E_EXE")  # the installed AdTeam.exe (scripts/installed_smoke.py)
    if not exe and not (ROOT / "frontend" / "dist" / "index.html").exists():
        pytest.skip("Frontend not built (run the frontend build first).")
    tmp = tmp_path_factory.mktemp("e2e")
    port = _free_port()
    env = {
        **os.environ,
        "ADTEAM_APP_DATA_DIR": str(tmp / "appdata"),
        "ADTEAM_CAMPAIGNS_DIR": str(tmp / "campaigns"),
        "ADTEAM_STRATEGIC__PROVIDER": "fake",
        "ADTEAM_WORKER__PROVIDER": "fake",
        "ADTEAM_OLLAMA_URL": mock_ollama,
        "ADTEAM_FAKE_DELAY": "0.25",
        "ADTEAM_VIDEO__QUALITY": "preview",
        "ADTEAM_NOTIFICATIONS": "false",
        "ADTEAM_OLLAMA_INSTALLER_LAUNCH": "false",
        "ADTEAM_LEARN_FROM_FAKE": "1",  # lets the fake team fill the ledger so the learning screens have content
        "PYTHONUNBUFFERED": "1",
    }
    code = f"from adteam.api.server import serve; serve(port={port}, token={TOKEN!r})"
    cmd = ([exe, "--serve-only", "--port", str(port), "--token", TOKEN] if exe
           else [sys.executable, "-c", code])
    proc = subprocess.Popen(cmd, cwd=ROOT, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    base = f"http://127.0.0.1:{port}"
    for _ in range(900 if exe else 300):
        try:
            if httpx.get(f"{base}/api/health", headers={"Authorization": f"Bearer {TOKEN}"}, timeout=1).status_code == 200:
                break
        except httpx.HTTPError:
            pass
        if proc.poll() is not None:
            raise RuntimeError(proc.stdout.read().decode(errors="replace"))
        time.sleep(0.1)
    else:
        raise RuntimeError("AdTeam did not start in time")
    yield base
    proc.terminate()
    try:
        proc.wait(timeout=10)
    except subprocess.TimeoutExpired:
        proc.kill()


@pytest.fixture(scope="session")
def browser_type_launch_args(browser_type_launch_args):
    return {**browser_type_launch_args, "args": ["--force-device-scale-factor=1"]}


def shot(page, name: str, *, full_page: bool = True) -> Path:
    SHOTS.mkdir(parents=True, exist_ok=True)
    vp = page.viewport_size or {"width": 0, "height": 0}
    scheme = page.evaluate("matchMedia('(prefers-color-scheme: dark)').matches") and "dark" or "light"
    path = SHOTS / f"{name}_{vp['width']}x{vp['height']}_{scheme}.png"
    # Let transient toasts and "Checking..." states settle so captures show the real screen.
    with contextlib.suppress(Exception):  # capture anyway
        page.wait_for_function(
            "!document.querySelector('[data-testid=toast], [role=status].toast') && "
            "!/Checking/.test(document.querySelector('[data-testid=engine-light]')?.textContent || '')",
            timeout=8000,
        )
    # A sticky header lands mid-image in full-page captures; unstick it while capturing.
    page.add_style_tag(content="header{position:static !important}")
    page.screenshot(path=str(path), full_page=full_page)
    return path
