"""LangGraph assembly (§3).

The graph is generated, not hand-wired: :data:`PIPELINE` lists the process
steps by *role*, and :func:`build_graph` maps each role to whichever agent
covers it in the active team (team.yaml). Consecutive steps owned by the same
agent become one node. Human checkpoints are LangGraph interrupts.
"""

from __future__ import annotations

import operator
from collections.abc import Callable
from dataclasses import dataclass
from typing import Annotated, Any, Literal, TypedDict

from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt

from adteam.agents.roles import HANDLERS
from adteam.agents.schemas import Brief
from adteam.runtime import RunContext


def merge(a: dict | None, b: dict | None) -> dict:
    return {**(a or {}), **(b or {})}


class CampaignState(TypedDict, total=False):
    product: dict
    artifacts: Annotated[dict, merge]
    decisions: Annotated[dict, merge]
    completed: Annotated[list, operator.add]
    concept_rounds: int


@dataclass(frozen=True)
class Step:
    id: str
    kind: Literal["role", "code", "checkpoint"]
    role: str | None = None


PIPELINE: list[Step] = [
    Step("account_director", "role", "account_director"),
    Step("approve_brief", "checkpoint"),
    Step("researcher", "role", "researcher"),
    Step("product_marketing", "role", "product_marketing"),
    Step("strategist", "role", "strategist"),
    Step("creative_director", "role", "creative_director"),
    Step("pick_concept", "checkpoint"),
    Step("copywriter", "role", "copywriter"),
    Step("media_planner", "role", "media_planner"),
    Step("simulator", "code"),
    Step("analyst", "role", "analyst"),
    Step("report", "code"),
]


def code_steps() -> dict[str, Callable[[RunContext, dict], dict]]:
    from adteam.report.markdown import report_step
    from adteam.sim.step import simulator_step

    return {"simulator": simulator_step, "report": report_step}


@dataclass
class Node:
    name: str
    kind: str
    agent_id: str | None
    steps: list[Step]


def plan_nodes(ctx: RunContext, pipeline: list[Step] | None = None) -> list[Node]:
    """Group pipeline steps into graph nodes for the active team."""
    nodes: list[Node] = []
    counts: dict[str, int] = {}
    for step in pipeline or PIPELINE:
        if step.kind == "role":
            agent = ctx.team.agent_for(step.role or "")
            if agent is None:  # a code role (marketing_ops/video_producer) - handled as code later
                continue
            if nodes and nodes[-1].kind == "role" and nodes[-1].agent_id == agent.id:
                nodes[-1].steps.append(step)
                continue
            counts[agent.id] = counts.get(agent.id, 0) + 1
            name = agent.id if counts[agent.id] == 1 else f"{agent.id}_{counts[agent.id]}"
            nodes.append(Node(name, "role", agent.id, [step]))
        else:
            nodes.append(Node(step.id, step.kind, None, [step]))
    return nodes


def build_graph(ctx: RunContext, checkpointer: Any = None, pipeline: list[Step] | None = None):
    nodes = plan_nodes(ctx, pipeline)
    total = len(nodes)
    g = StateGraph(CampaignState)
    codes = code_steps()
    cd_node = next((n.name for n in nodes if any(s.role == "creative_director" for s in n.steps)), None)

    for i, node in enumerate(nodes):
        frac = (i + 1) / total
        if node.kind == "role":
            g.add_node(node.name, _agent_node(ctx, node, frac))
        elif node.kind == "code":
            g.add_node(node.name, _code_node(ctx, node, codes[node.name], frac))
        else:
            g.add_node(node.name, _checkpoint_node(ctx, node.name))

    g.add_edge(START, nodes[0].name)
    for a, b in zip(nodes, nodes[1:], strict=False):
        if a.name == "pick_concept" and cd_node:
            g.add_conditional_edges(a.name, _concept_router(ctx, cd_node, b.name), [cd_node, b.name])
        else:
            g.add_edge(a.name, b.name)
    g.add_edge(nodes[-1].name, END)
    return g.compile(checkpointer=checkpointer)


def _agent_node(ctx: RunContext, node: Node, frac: float):
    agent = ctx.team.agents[node.agent_id or ""]

    def run(state: CampaignState) -> dict:
        merged = dict(state.get("artifacts") or {})
        updates: dict = {}
        for step in node.steps:
            out = HANDLERS[step.role or ""](ctx, agent, {**state, "artifacts": merged})
            merged.update(out)
            updates.update(out)
        ctx.say(agent, "done", f"The {agent.title} is done", progress=frac)
        return {"artifacts": updates, "completed": [s.id for s in node.steps]}

    return run


def _code_node(ctx: RunContext, node: Node, fn, frac: float):
    def run(state: CampaignState) -> dict:
        out = fn(ctx, state)
        ctx.say(node.name, "done", f"{node.name.title()} finished", progress=frac)
        return {"artifacts": out, "completed": [node.name]}

    return run


def _checkpoint_node(ctx: RunContext, name: str):
    def approve_brief(state: CampaignState) -> dict:
        if ctx.mode == "autopilot":
            return {"decisions": {name: {"auto": True}}}
        answer = interrupt({"kind": name, "brief": state["artifacts"]["brief"]}) or {}
        upd: dict = {}
        if answer.get("brief"):
            brief = Brief.model_validate(answer["brief"])
            from adteam import outputs

            outputs.write_brief(ctx.campaign_dir, brief)
            upd = {"brief": brief.model_dump()}
        return {"artifacts": upd, "decisions": {name: answer}}

    def pick_concept(state: CampaignState) -> dict | Command:
        if ctx.mode == "autopilot":
            return {"decisions": {name: {"auto": True}}}
        c = state["artifacts"]["concepts"]
        rounds = state.get("concept_rounds", 0)
        left = max(ctx.preset_obj.max_review_rounds - rounds, 0)
        answer = interrupt({"kind": name, "concepts": c, "rounds_left": left}) or {}
        if answer.get("another_round"):
            return {"decisions": {name: answer}, "concept_rounds": rounds + 1}
        idx = int(answer.get("chosen_index", c.get("chosen_index", 0)))
        idx = idx if 0 <= idx < len(c["concepts"]) else 0
        c = {**c, "chosen_index": idx}
        from adteam import outputs
        from adteam.agents.schemas import Concepts

        outputs.write_concepts(ctx.campaign_dir, Concepts.model_validate(c))
        return {"artifacts": {"concepts": c}, "decisions": {name: answer}}

    return {"approve_brief": approve_brief, "pick_concept": pick_concept}[name]


def _concept_router(ctx: RunContext, cd_node: str, next_node: str):
    def route(state: CampaignState) -> str:
        d = (state.get("decisions") or {}).get("pick_concept") or {}
        if not d.get("another_round"):
            return next_node
        if state.get("concept_rounds", 0) <= ctx.preset_obj.max_review_rounds:
            return cd_node
        ctx.say("creative_director", "done",
                "No more concept rounds are left on this speed setting, so the team is going "
                "ahead with the Creative Director's recommended concept.")
        return next_node

    return route
