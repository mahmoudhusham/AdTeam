"""Playbook evolution (§5): the Analyst proposes small edits; the user approves; they are committed to git."""

from __future__ import annotations

import difflib
import subprocess
import time
from pathlib import Path

from sqlmodel import select

from adteam.storage import PlaybookProposal, session

SECTION = "## Learned rules"
MAX_RULE = 300


def _dir() -> Path:
    from adteam.agents import factory

    return factory.playbooks_dir()


def out(p: PlaybookProposal) -> dict:
    return {"id": p.id, "campaign_id": p.campaign_id, "role": p.role, "plain": p.plain, "rule": p.rule,
            "reason": p.reason, "status": p.status, "diff": p.diff or preview_diff(p.role, p.rule),
            "commit": p.commit, "created": p.created, "decided": p.decided}


def roles() -> set[str]:
    return {f.stem for f in _dir().glob("*.md")}


def _apply(text: str, rule: str) -> str:
    line = f"- {rule.strip()}"
    if line in text:
        return text
    if SECTION in text:
        return text.rstrip("\n") + "\n" + line + "\n"
    return text.rstrip("\n") + f"\n\n{SECTION}\n{line}\n"


def preview_diff(role: str, rule: str) -> str:
    f = _dir() / f"{role}.md"
    if not f.exists():
        return ""
    old = f.read_text(encoding="utf-8")
    return "".join(difflib.unified_diff(old.splitlines(True), _apply(old, rule).splitlines(True),
                                        f"playbooks/{role}.md", f"playbooks/{role}.md (proposed)"))


def add_proposals(db_path: Path, campaign_id: str, proposals: list) -> list[dict]:
    """Store the Analyst's proposals (dicts or models). Unknown roles and empty rules are dropped."""
    valid = roles()
    made = []
    with session(db_path) as s:
        for p in proposals[:2]:
            d = p if isinstance(p, dict) else p.model_dump()
            role, rule = str(d.get("role", "")).strip(), str(d.get("rule", "")).strip()[:MAX_RULE]
            if role not in valid or not rule:
                continue
            if s.exec(select(PlaybookProposal).where(PlaybookProposal.role == role, PlaybookProposal.rule == rule,
                                                     PlaybookProposal.status != "rejected")).first():
                continue
            row = PlaybookProposal(campaign_id=campaign_id, role=role, rule=rule,
                                   plain=str(d.get("plain", "")).strip() or rule,
                                   reason=str(d.get("reason", "")).strip())
            s.add(row)
            made.append(row)
        s.commit()
    return [out(r) for r in made]


def list_proposals(db_path: Path, status: str | None = None) -> list[dict]:
    with session(db_path) as s:
        q = select(PlaybookProposal).order_by(PlaybookProposal.created.desc())  # type: ignore[attr-defined]
        rows = s.exec(q).all()
    return [out(r) for r in rows if not status or r.status == status]


def _git(cwd: Path, *args: str) -> str | None:
    try:
        r = subprocess.run(["git", "-C", str(cwd), *args], capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.SubprocessError):
        return None
    return r.stdout.strip() if r.returncode == 0 else None


def _commit(file: Path, message: str) -> str:
    """Commit just this file when the playbooks live in a git repository; '' when they don't."""
    top = _git(file.parent, "rev-parse", "--show-toplevel")
    if not top or Path(top).resolve() not in (file.resolve(), *file.resolve().parents):
        return ""
    if _git(file.parent, "add", "--", str(file)) is None:
        return ""
    if _git(file.parent, "commit", "-m", message, "--", str(file)) is None:
        return ""
    return _git(file.parent, "rev-parse", "--short", "HEAD") or ""


def decide(db_path: Path, proposal_id: str, approve: bool) -> dict:
    with session(db_path) as s:
        p = s.get(PlaybookProposal, proposal_id)
        if p is None:
            raise KeyError(proposal_id)
        if p.status != "pending":
            raise ValueError("This proposal was already decided.")
        if approve:
            f = _dir() / f"{p.role}.md"
            if not f.exists():
                raise ValueError("That playbook doesn't exist any more.")
            old = f.read_text(encoding="utf-8")
            p.diff = preview_diff(p.role, p.rule)
            f.write_text(_apply(old, p.rule), encoding="utf-8")
            p.commit = _commit(f, f"Playbook ({p.role}): {p.plain[:100]}\n\nApproved in AdTeam.")
        p.status = "approved" if approve else "rejected"
        p.decided = time.time()
        s.add(p)
        s.commit()
    return out(p)


__all__ = ["add_proposals", "decide", "list_proposals", "out", "roles", "preview_diff"]
