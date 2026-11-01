"""Build agent specs from team.yaml + playbooks (§2.3). No agent wiring is hard-coded."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import yaml

from adteam.config import Tier, project_root

ROLES: tuple[str, ...] = (
    "account_director", "researcher", "product_marketing", "strategist", "creative_director",
    "copywriter", "art_director", "video_producer", "media_planner", "social_media",
    "partnerships", "pr", "marketing_ops", "compliance", "critic", "analyst", "retrospective",
)  # fmt: skip

# Roles that may run as plain code instead of an LLM agent.
CODE_CAPABLE = {"marketing_ops", "video_producer"}


class TeamConfigError(ValueError):
    pass


@dataclass
class AgentSpec:
    id: str
    title: str
    roles: list[str]
    tier: Tier
    avatar: str = "person"
    system_prompt: str = ""

    def covers(self, role: str) -> bool:
        return role in self.roles


@dataclass
class Team:
    preset: str
    description: str
    agents: dict[str, AgentSpec]
    code_roles: list[str] = field(default_factory=list)

    def agent_for(self, role: str) -> AgentSpec | None:
        for a in self.agents.values():
            if a.covers(role):
                return a
        return None

    def to_dict(self) -> dict:
        return {
            "preset": self.preset,
            "description": self.description,
            "agents": [
                {"id": a.id, "title": a.title, "roles": a.roles, "tier": a.tier, "avatar": a.avatar}
                for a in self.agents.values()
            ],
            "code_roles": self.code_roles,
        }


def playbooks_dir() -> Path:
    return project_root() / "playbooks"


def load_playbook(role: str, folder: Path | None = None) -> str:
    p = (folder or playbooks_dir()) / f"{role}.md"
    return p.read_text(encoding="utf-8").strip() if p.exists() else f"# {role}\n(No playbook yet.)"


def build_system_prompt(title: str, roles: list[str], folder: Path | None = None) -> str:
    role_names = ", ".join(r.replace("_", " ") for r in roles)
    head = (
        f"You are the {title} on AdTeam, an AI marketing team. You cover these roles: "
        f"{role_names}. Follow your playbook(s) below. Be specific and practical. "
        "Write plain English a non-marketer understands. Be brief: each text field is one or "
        "two short sentences, each list has 2-4 items. Never invent facts, prices, statistics, "
        "reviews or quotes; write [NEEDS SOURCE] instead."
    )
    return head + "\n\n" + "\n\n---\n\n".join(load_playbook(r, folder) for r in roles)


def load_team(
    path: Path | None = None, preset: str | None = None, playbook_folder: Path | None = None,
    custom: dict | None = None,
) -> Team:
    """``custom`` = the grouping saved in Settings -> Team ({agent_id: {title, roles, tier}})."""
    path = path or (project_root() / "team.yaml")
    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    name = preset or raw.get("preset", "lean11")
    presets = raw.get("presets") or {}
    if name not in presets:
        raise TeamConfigError(f"Team preset {name!r} is not defined in {path.name}.")
    cfg = presets[name] or {}
    if name == "custom" and custom:
        cfg = {**cfg, "agents": custom, "code_roles": [
            r for r in sorted(CODE_CAPABLE) if not any(r in (a.get("roles") or []) for a in custom.values())]}
    if name == "custom" and not (cfg.get("agents") or {}):
        # Nothing customised yet: start from the default grouping.
        cfg = {**(presets.get("lean11") or {}), "description": cfg.get("description", "")}
    agents: dict[str, AgentSpec] = {}
    for aid, a in (cfg.get("agents") or {}).items():
        agents[aid] = AgentSpec(
            id=aid,
            title=a.get("title", aid.replace("_", " ").title()),
            roles=list(a.get("roles") or []),
            tier=a.get("tier", "worker"),
            avatar=a.get("avatar", "person"),
        )
    code_roles = list(cfg.get("code_roles") or [])
    team = Team(name, cfg.get("description", ""), agents, code_roles)
    validate_team(team)
    for a in agents.values():
        a.system_prompt = build_system_prompt(a.title, a.roles, playbook_folder)
    return team


def team_for(settings, preset: str | None = None) -> Team:
    """The team a campaign runs with: ``preset`` (stored on the campaign) or the Settings default."""
    return load_team(settings.team_file, preset=preset or settings.team_preset,
                     custom=settings.custom_team)


def validate_team(team: Team) -> None:
    seen: dict[str, str] = {}
    for a in team.agents.values():
        if not a.roles:
            raise TeamConfigError(f"Agent {a.id!r} covers no roles.")
        if a.tier not in ("strategic", "worker"):
            raise TeamConfigError(f"Agent {a.id!r} has unknown tier {a.tier!r}.")
        for r in a.roles:
            if r not in ROLES:
                raise TeamConfigError(f"Agent {a.id!r} lists unknown role {r!r}.")
            if r in seen:
                raise TeamConfigError(f"Role {r!r} is covered by both {seen[r]!r} and {a.id!r}.")
            seen[r] = a.id
    for r in team.code_roles:
        if r not in CODE_CAPABLE:
            raise TeamConfigError(f"Role {r!r} cannot run as plain code.")
        if r in seen:
            raise TeamConfigError(f"Role {r!r} is both an agent role and a code role.")
        seen[r] = "code"
    missing = [r for r in ROLES if r not in seen]
    if missing:
        raise TeamConfigError("These roles are not covered by any agent: " + ", ".join(missing))
