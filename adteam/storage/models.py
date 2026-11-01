"""SQLite tables (SQLModel). One database in the app data folder."""

from __future__ import annotations

import json
import time
import uuid
from pathlib import Path
from typing import Any

from sqlalchemy import event
from sqlmodel import Field, Session, SQLModel, create_engine


def _id() -> str:
    return uuid.uuid4().hex[:12]


class Campaign(SQLModel, table=True):
    id: str = Field(default_factory=_id, primary_key=True)
    name: str = ""
    folder: str = ""
    status: str = "draft"  # draft | queued | running | needs_you | done | error | cancelled
    is_demo: bool = False
    mode: str = "guided"  # guided | autopilot
    preset: str = "balanced"
    team_preset: str = "lean11"
    backend: str | None = None  # "fake" for demo/test runs
    product_json: str = "{}"
    headline: str = ""
    experiment_id: str = ""  # set for runs made by the team experiment (hidden from Home)
    created: float = Field(default_factory=time.time)
    updated: float = Field(default_factory=time.time)

    @property
    def product(self) -> dict[str, Any]:
        return json.loads(self.product_json or "{}")


class Job(SQLModel, table=True):
    id: str = Field(default_factory=_id, primary_key=True)
    campaign_id: str = Field(index=True)
    kind: str = "run"  # run | variant
    payload_json: str = "{}"  # extra input for small jobs (e.g. which platform needs a new version)
    status: str = "queued"  # queued | running | needs_you | done | error | cancelled
    thread_id: str = ""
    resume_json: str | None = None  # answer to the open decision, set by the API
    cancel_requested: bool = False
    pause_requested: bool = False
    error_plain: str | None = None
    error_detail: str | None = None
    usage_json: str = "{}"
    created: float = Field(default_factory=time.time)
    started: float | None = None
    finished: float | None = None
    heartbeat: float | None = None


class Event(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    campaign_id: str = Field(index=True)
    job_id: str = ""
    ts: float = Field(default_factory=time.time)
    agent: str = ""
    role: str | None = None
    status: str = ""
    message: str = ""
    partial_text: str | None = None
    progress: float | None = None


class Decision(SQLModel, table=True):
    id: str = Field(default_factory=_id, primary_key=True)
    campaign_id: str = Field(index=True)
    job_id: str = ""
    kind: str = ""  # approve_brief | pick_concept | approve_spend
    payload_json: str = "{}"
    answer_json: str | None = None
    status: str = "open"  # open | answered
    created: float = Field(default_factory=time.time)


class Learning(SQLModel, table=True):
    """The learnings ledger (§5). Mirrored to ``learnings.jsonl`` after every change."""

    id: str = Field(default_factory=_id, primary_key=True)
    statement: str = ""
    scope_json: str = "{}"  # {category, region, platform, objective}
    evidence_json: str = "[]"  # [{campaign_id, kind: sim|real, metrics, note}]
    source: str = "sim"  # sim | real
    confidence: float = 0.2
    status: str = "hypothesis"  # hypothesis | validated | refuted | retired
    embedding_json: str = "[]"
    embed_model: str = ""
    created: float = Field(default_factory=time.time)
    updated: float = Field(default_factory=time.time)


class PriorUpdate(SQLModel, table=True):
    """History of prior changes made from real results (never from simulations)."""

    id: str = Field(default_factory=_id, primary_key=True)
    campaign_id: str = Field(index=True)
    platform: str = ""
    metric: str = ""
    n: float = 0.0  # sample size behind the update
    weight: float = 1.0
    before_json: str = "{}"
    after_json: str = "{}"
    created: float = Field(default_factory=time.time)


class PlaybookProposal(SQLModel, table=True):
    id: str = Field(default_factory=_id, primary_key=True)
    campaign_id: str = Field(default="", index=True)
    role: str = ""
    plain: str = ""  # "The Copywriter will open fitness ads with a question"
    rule: str = ""  # the line added to the playbook
    reason: str = ""
    status: str = "pending"  # pending | approved | rejected
    diff: str = ""
    commit: str = ""
    created: float = Field(default_factory=time.time)
    decided: float | None = None


class Rating(SQLModel, table=True):
    """A blind A/B preference between two campaigns (§2.4, §9.2.8)."""

    id: str = Field(default_factory=_id, primary_key=True)
    experiment_id: str = Field(default="", index=True)
    product: str = ""
    left_id: str = ""
    right_id: str = ""
    chosen: str = ""  # campaign id, or "tie"
    created: float = Field(default_factory=time.time)


_engines: dict[str, Any] = {}


def get_engine(db_path: Path):
    key = str(db_path)
    if key not in _engines:
        db_path.parent.mkdir(parents=True, exist_ok=True)
        eng = create_engine(f"sqlite:///{db_path}", connect_args={"check_same_thread": False, "timeout": 30})

        @event.listens_for(eng, "connect")
        def _pragmas(conn, _):  # WAL lets the API read while the worker writes
            cur = conn.cursor()
            cur.execute("PRAGMA journal_mode=WAL")
            cur.execute("PRAGMA synchronous=NORMAL")
            cur.close()

        SQLModel.metadata.create_all(eng)
        _add_missing_columns(eng)
        _engines[key] = eng
    return _engines[key]


def _add_missing_columns(eng) -> None:
    """Tiny forward-only migration: add columns that newer versions defined (SQLite ALTER)."""
    from sqlalchemy import inspect, text

    insp = inspect(eng)
    with eng.begin() as conn:
        for table in SQLModel.metadata.sorted_tables:
            have = {c["name"] for c in insp.get_columns(table.name)}
            for col in table.columns:
                if col.name not in have:
                    ddl = col.type.compile(dialect=eng.dialect)
                    default = col.default.arg if col.default is not None and not callable(col.default.arg) else None
                    dflt = f" DEFAULT {default!r}" if isinstance(default, str | int | float) else ""
                    conn.execute(text(f'ALTER TABLE "{table.name}" ADD COLUMN "{col.name}" {ddl}{dflt}'))


def session(db_path: Path) -> Session:
    return Session(get_engine(db_path), expire_on_commit=False)
