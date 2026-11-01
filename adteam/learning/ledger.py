"""Learnings ledger (§5): SQLite table + ``learnings.jsonl`` mirror + embedding retrieval.

The anti-circularity rule lives here, in code: a learning whose source is a simulation can only
be a ``hypothesis``, and only real evidence can move any learning to ``validated`` or ``refuted``.
"""

from __future__ import annotations

import json
import re
import time
from pathlib import Path

import numpy as np
from sqlmodel import select

from adteam.storage import Learning, session

STATUSES = ("hypothesis", "validated", "refuted", "retired")
SCOPE_KEYS = ("category", "region", "platform", "objective")


class LedgerRuleError(ValueError):
    """Raised when a change would break the anti-circularity rule."""


class VectorStore:
    """Cosine similarity over vectors kept in the ledger table (swap for sqlite-vec/Chroma later)."""

    def __init__(self, db_path: Path):
        self.db_path = db_path

    def search(self, query: np.ndarray, model: str, k: int) -> list[tuple[str, float]]:
        with session(self.db_path) as s:
            rows = s.exec(select(Learning).where(Learning.status != "retired",
                                                 Learning.embed_model == model)).all()
        scored = []
        qn = float(np.linalg.norm(query)) or 1.0
        for r in rows:
            v = np.array(json.loads(r.embedding_json or "[]"), dtype=float)
            if v.size != query.size or not v.any():
                continue
            scored.append((r.id, float(v @ query / ((np.linalg.norm(v) or 1.0) * qn))))
        scored.sort(key=lambda x: -x[1])
        return scored[:k]


def _norm(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", text.lower()).strip()


def out(r: Learning) -> dict:
    return {"id": r.id, "statement": r.statement, "scope": json.loads(r.scope_json or "{}"),
            "evidence": json.loads(r.evidence_json or "[]"), "source": r.source,
            "confidence": r.confidence, "status": r.status, "created": r.created, "updated": r.updated}


def has_real_evidence(evidence: list[dict]) -> bool:
    return any(e.get("kind") == "real" for e in evidence)


def _embed_text(statement: str, scope: dict) -> str:
    return f"{statement} {' '.join(str(scope.get(k, '')) for k in SCOPE_KEYS)}".strip()


def write_jsonl(db_path: Path) -> Path:
    """Mirror the table to ``learnings.jsonl`` next to the database (human-readable, diffable)."""
    with session(db_path) as s:
        rows = s.exec(select(Learning).order_by(Learning.created)).all()
    p = db_path.parent / "learnings.jsonl"
    p.write_text("".join(json.dumps(out(r), ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    return p


def add_learning(db_path: Path, statement: str, *, scope: dict | None = None,
                 evidence: list[dict] | None = None, source: str = "sim", status: str = "hypothesis",
                 confidence: float | None = None, embedder=None) -> dict:
    statement = statement.strip()
    if not statement:
        raise LedgerRuleError("A learning needs a statement.")
    evidence = evidence or []
    if source == "sim":
        if status in ("validated", "refuted"):
            raise LedgerRuleError("Simulated results can never validate or refute a learning.")
        status = "hypothesis"
    elif status in ("validated", "refuted") and not has_real_evidence(evidence):
        raise LedgerRuleError("A learning needs real results as evidence to be validated or refuted.")
    scope = {k: str(v) for k, v in (scope or {}).items() if k in SCOPE_KEYS and v}
    with session(db_path) as s:
        for r in s.exec(select(Learning).where(Learning.status != "retired")).all():
            if _norm(r.statement) == _norm(statement) and (json.loads(r.scope_json or "{}") == scope):
                old = json.loads(r.evidence_json or "[]")
                have = {(e.get("campaign_id"), e.get("kind")) for e in old}
                r.evidence_json = json.dumps(old + [e for e in evidence
                                                    if (e.get("campaign_id"), e.get("kind")) not in have])
                r.updated = time.time()
                s.add(r)
                s.commit()
                write_jsonl(db_path)
                return out(r)
        row = Learning(statement=statement, scope_json=json.dumps(scope), evidence_json=json.dumps(evidence),
                       source=source, status=status,
                       confidence=confidence if confidence is not None else (0.2 if source == "sim" else 0.6))
        if embedder is not None:
            try:
                row.embedding_json = json.dumps(embedder.embed([_embed_text(statement, scope)])[0].tolist())
                row.embed_model = embedder.name
            except Exception:  # noqa: BLE001 - re-embedded lazily at retrieval time
                pass
        s.add(row)
        s.commit()
    write_jsonl(db_path)
    return out(row)


def set_status(db_path: Path, learning_id: str, status: str, *, real_evidence: dict | None = None) -> dict:
    """Move a learning to validated/refuted (needs real evidence) or back to hypothesis/retired."""
    if status not in STATUSES:
        raise LedgerRuleError("Unknown status.")
    with session(db_path) as s:
        r = s.get(Learning, learning_id)
        if r is None:
            raise KeyError(learning_id)
        ev = json.loads(r.evidence_json or "[]")
        if real_evidence:
            ev.append({**real_evidence, "kind": "real"})
        if status in ("validated", "refuted"):
            if not has_real_evidence(ev):
                raise LedgerRuleError("Only imported real results can validate or refute a learning.")
            r.source = "real"
            r.confidence = max(r.confidence, 0.6)
        r.status, r.evidence_json, r.updated = status, json.dumps(ev), time.time()
        s.add(r)
        s.commit()
    write_jsonl(db_path)
    return out(r)


def edit_learning(db_path: Path, learning_id: str, *, statement: str | None = None,
                  scope: dict | None = None) -> dict:
    with session(db_path) as s:
        r = s.get(Learning, learning_id)
        if r is None:
            raise KeyError(learning_id)
        if statement is not None and statement.strip():
            r.statement = statement.strip()
            r.embed_model, r.embedding_json = "", "[]"  # re-embedded on next retrieval
        if scope is not None:
            r.scope_json = json.dumps({k: str(v) for k, v in scope.items() if k in SCOPE_KEYS and v})
            r.embed_model, r.embedding_json = "", "[]"
        r.updated = time.time()
        s.add(r)
        s.commit()
    write_jsonl(db_path)
    return out(r)


def list_learnings(db_path: Path, *, status: str | None = None, source: str | None = None,
                   q: str | None = None, include_retired: bool = False) -> list[dict]:
    with session(db_path) as s:
        rows = s.exec(select(Learning).order_by(Learning.created.desc())).all()  # type: ignore[attr-defined]
    res = []
    for r in rows:
        if status and r.status != status:
            continue
        if not status and not include_retired and r.status == "retired":
            continue
        if source and r.source != source:
            continue
        if q and q.lower() not in (r.statement + " " + r.scope_json).lower():
            continue
        res.append(out(r))
    return res


def count_active(db_path: Path) -> int:
    with session(db_path) as s:
        return len([r for r in s.exec(select(Learning)).all() if r.status != "retired"])


def remove_auto_real(db_path: Path, campaign_id: str) -> None:
    """Drop learnings auto-derived from this campaign's earlier import (so re-importing replaces them)."""
    with session(db_path) as s:
        for r in s.exec(select(Learning)).all():
            ev = json.loads(r.evidence_json or "[]")
            if ev and all(e.get("auto") and e.get("campaign_id") == campaign_id for e in ev):
                s.delete(r)
        s.commit()
    write_jsonl(db_path)


def ensure_embeddings(db_path: Path, embedder) -> None:
    with session(db_path) as s:
        stale = [r for r in s.exec(select(Learning).where(Learning.status != "retired")).all()
                 if r.embed_model != embedder.name]
        if not stale:
            return
        vecs = embedder.embed([_embed_text(r.statement, json.loads(r.scope_json or "{}")) for r in stale])
        for r, v in zip(stale, vecs, strict=True):
            r.embedding_json, r.embed_model = json.dumps(v.tolist()), embedder.name
            s.add(r)
        s.commit()


def query_text(product) -> str:
    audience = product.who_buys or product.one_liner
    countries = ", ".join(m.country for m in product.target_markets if m.country)
    return f"{product.category}. Audience: {audience} {countries}. Objective: {product.objective}".strip()


def retrieve(db_path: Path, product, embedder, k: int = 5) -> list[dict]:
    """Top-k learnings by embedding similarity on category + audience + objective (§5)."""
    if count_active(db_path) == 0:
        return []
    ensure_embeddings(db_path, embedder)
    q = embedder.embed([query_text(product)])[0]
    hits = VectorStore(db_path).search(q, embedder.name, k)
    byid = {x["id"]: x for x in list_learnings(db_path)}
    return [{**byid[i], "score": round(sc, 3), "ref": f"L{n}"} for n, (i, sc) in enumerate(hits, 1) if i in byid]


def scope_for(product, platform: str = "") -> dict:
    return {"category": product.category, "region": ",".join(m.country for m in product.target_markets if m.country),
            "platform": platform, "objective": product.objective}
