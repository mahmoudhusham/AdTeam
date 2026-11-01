"""Settings -> "Open experiment tracker" (§5, §9.2.10).

The app ships ``mlflow-skinny`` (no web UI), so the tracker opens as an in-app page that reads
the local MLflow store. If the full ``mlflow`` package is installed (developers), the real MLflow
UI is started on a free local port instead.
"""

from __future__ import annotations

import importlib.util
import socket
import subprocess
import sys
from pathlib import Path

from adteam.experiments import EXPERIMENT, tracking_uri

_ui: dict = {}


def runs(app_data_dir: Path, limit: int = 100) -> list[dict]:
    if not (app_data_dir / "mlflow.db").exists():
        return []
    try:
        from mlflow.tracking import MlflowClient
    except ImportError:
        return []
    client = MlflowClient(tracking_uri=tracking_uri(app_data_dir))
    exp = client.get_experiment_by_name(EXPERIMENT)
    if not exp:
        return []
    out = []
    for r in client.search_runs([exp.experiment_id], max_results=limit,
                                order_by=["attributes.start_time DESC"]):
        out.append({
            "run_id": r.info.run_id, "name": r.info.run_name, "start": (r.info.start_time or 0) / 1000,
            "status": r.info.status, "params": dict(r.data.params), "tags": {
                k: v for k, v in r.data.tags.items() if not k.startswith("mlflow.")},
            "metrics": {k: round(v, 4) for k, v in sorted(r.data.metrics.items())},
        })
    return out


def full_ui_available() -> bool:
    return (not getattr(sys, "frozen", False) and importlib.util.find_spec("flask") is not None
            and importlib.util.find_spec("mlflow.server") is not None)


def open_full_ui(app_data_dir: Path) -> str | None:
    """Start ``mlflow ui`` once (developers only) and return its URL."""
    if not full_ui_available():
        return None
    p = _ui.get("proc")
    if p is not None and p.poll() is None:
        return _ui["url"]
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0  # type: ignore[attr-defined]
    _ui["proc"] = subprocess.Popen(
        [sys.executable, "-m", "mlflow", "ui", "--backend-store-uri", tracking_uri(app_data_dir),
         "--host", "127.0.0.1", "--port", str(port)],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=flags)
    _ui["url"] = f"http://127.0.0.1:{port}"
    return _ui["url"]


def stop_full_ui() -> None:
    p = _ui.pop("proc", None)
    if p is not None and p.poll() is None:
        p.terminate()
