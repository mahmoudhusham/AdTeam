"""Per-run context: settings, team, LLMs per tier, the campaign folder and progress events."""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal, TypeVar

from pydantic import BaseModel

from adteam.agents.factory import AgentSpec, Team
from adteam.config import Settings, Tier
from adteam.llm import LLM, Usage, make_llm, structured_call
from adteam.product import Product

T = TypeVar("T", bound=BaseModel)
Mode = Literal["guided", "autopilot"]
Status = Literal["waiting", "working", "reviewing", "done", "needs_you", "error", "skipped"]


@dataclass
class ProgressEvent:
    """What the GUI's live view shows (§3)."""

    agent: str
    status: Status
    plain_language_message: str
    partial_text: str | None = None
    role: str | None = None
    progress: float | None = None  # 0..1 overall, when known
    ts: float = field(default_factory=time.time)

    def as_dict(self) -> dict[str, Any]:
        return {k: v for k, v in self.__dict__.items() if v is not None}


Emitter = Callable[[ProgressEvent], None]


def _noop(_: ProgressEvent) -> None:
    pass


@dataclass
class RunContext:
    settings: Settings
    team: Team
    product: Product
    campaign_dir: Path
    preset: str = "balanced"
    backend: str | None = None  # "fake" forces the fake LLM
    mode: Mode = "autopilot"
    emit: Emitter = _noop
    learn: bool = True  # False for team-experiment runs: no retrieval, nothing written to the ledger
    usage: Usage = field(default_factory=Usage)
    _llms: dict[str, LLM] = field(default_factory=dict)

    @property
    def preset_obj(self):
        return self.settings.preset_obj(self.preset)

    def llm(self, tier: Tier) -> LLM:
        if tier not in self._llms:
            self._llms[tier] = make_llm(
                self.settings, tier, backend=self.backend, preset=self.preset, usage=self.usage
            )
        return self._llms[tier]

    def learnings(self) -> list[dict]:
        """Learnings retrieved for this campaign (same list for the whole run, also after a resume)."""
        from adteam.learning.service import retrieved_for

        return retrieved_for(self)

    def say(self, agent: AgentSpec | str, status: Status, message: str, **kw: Any) -> None:
        aid = agent if isinstance(agent, str) else agent.id
        self.emit(ProgressEvent(agent=aid, status=status, plain_language_message=message, **kw))

    def ask(
        self,
        agent: AgentSpec,
        role: str,
        schema: type[T],
        user: str,
        *,
        message: str,
        context: dict | None = None,
    ) -> T:
        """One structured LLM call by ``agent`` for ``role``, with live partial text."""
        self.say(agent, "working", message, role=role)
        buf: list[str] = []
        last = [0.0]

        def on_token(t: str) -> None:
            buf.append(t)
            now = time.time()
            if now - last[0] > 0.4:  # throttle partial-text events
                last[0] = now
                self.say(agent, "working", message, role=role, partial_text="".join(buf)[-4000:])

        ctx = {"product": self.product.model_dump(mode="json"), "role": role, **(context or {})}
        return structured_call(
            self.llm(agent.tier),
            schema,
            system=agent.system_prompt,
            user=user,
            agent=agent.id,
            context=ctx,
            on_token=on_token,
            raw_dir=self.campaign_dir / "_raw",
        )
