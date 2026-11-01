"""Run (or resume) one campaign through the graph. Used by the CLI and the job worker."""

from __future__ import annotations

import json
import sqlite3
import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.types import Command

from adteam.graph import build_graph
from adteam.outputs import slugify, write_json
from adteam.product import Product, dump_product
from adteam.runtime import RunContext


def new_campaign_dir(root: Path, product: Product) -> Path:
    base = f"{slugify(product.name)}-{datetime.now():%Y%m%d-%H%M}"
    d = root / base
    i = 2
    while d.exists():
        d = root / f"{base}-{i}"
        i += 1
    d.mkdir(parents=True)
    dump_product(product, d / "product.yaml")
    return d


def open_checkpointer(path: Path) -> SqliteSaver:
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path), check_same_thread=False, timeout=30)
    return SqliteSaver(conn)


@dataclass
class Outcome:
    status: str  # "done" | "needs_you"
    interrupt: dict | None = None
    artifacts: dict = field(default_factory=dict)
    seconds: float = 0.0


def run_campaign(
    ctx: RunContext,
    thread_id: str,
    checkpointer: Any,
    resume: Any = None,
    start: bool = True,
) -> Outcome:
    """Start the run, or continue it. ``resume`` answers the open interrupt."""
    graph = build_graph(ctx, checkpointer=checkpointer)
    config = {"configurable": {"thread_id": thread_id}, "recursion_limit": 100}
    t0 = time.perf_counter()
    if resume is not None:
        inp: Any = Command(resume=resume)
    elif start and not graph.get_state(config).next and not graph.get_state(config).values:
        inp = {"product": ctx.product.model_dump(mode="json"), "artifacts": {}, "decisions": {},
               "completed": [], "concept_rounds": 0}
    else:
        inp = None  # resume after a crash: continue from the last checkpoint
    pending = None
    for chunk in graph.stream(inp, config, stream_mode="updates"):
        if "__interrupt__" in chunk:
            intr = chunk["__interrupt__"]
            pending = intr[0].value if intr else None
        else:  # snapshot after every step so the GUI can show partial work
            snapshot_artifacts(ctx.campaign_dir, graph.get_state(config).values.get("artifacts", {}))
    state = graph.get_state(config)
    secs = time.perf_counter() - t0
    if state.next:
        if pending is None and state.tasks:
            for t in state.tasks:
                if t.interrupts:
                    pending = t.interrupts[0].value
        return Outcome("needs_you", pending, state.values.get("artifacts", {}), secs)
    arts = state.values.get("artifacts", {})
    if ctx.backend != "fake":
        from adteam.system import record_speed

        record_speed(ctx.settings, ctx.preset, ctx.usage.as_dict())
    write_json(ctx.campaign_dir / "run.json", {
        "preset": ctx.preset, "team": ctx.team.preset, "mode": ctx.mode,
        "usage": ctx.usage.as_dict(), "seconds": round(secs, 1), "llm_backend": ctx.backend or "settings",
        "finished": datetime.now().isoformat(timespec="seconds"),
    })
    return Outcome("done", None, arts, secs)


ARTIFACTS_FILE = "_state/artifacts.json"


def snapshot_artifacts(folder: Path, artifacts: dict) -> None:
    tmp = folder / "_state" / "artifacts.json.tmp"
    write_json(tmp, artifacts)
    tmp.replace(folder / ARTIFACTS_FILE)


def load_artifacts(folder: Path) -> dict:
    p = folder / ARTIFACTS_FILE
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def dumps(x: Any) -> str:
    return json.dumps(x, ensure_ascii=False, default=str)
