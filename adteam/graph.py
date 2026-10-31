"""LangGraph assembly (§3).

The graph is generated, not hand-wired: :data:`PIPELINE` lists the process steps by *role*
(plus code steps and human checkpoints), and :func:`build_graph` maps each role to whichever
agent covers it in the active team (team.yaml). Consecutive steps owned by the same agent
become one node, unless a review loop needs to jump to one of them.

- **Fan-out**: a :class:`Parallel` block runs its branches in parallel (or one after another
  when the preset says ``parallel: false``, better on CPU).
- **Review loops**: a step with ``gate_back`` reads its own verdict; on "revise" the graph
  jumps back to that step, at most ``max_review_rounds`` times, so every loop ends.
- **Out-of-line steps** (``LOOP_STEPS``) only run when a review loop sends work to them.
- **Human checkpoints** are LangGraph interrupts, skipped on autopilot.
"""

from __future__ import annotations

import operator
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Annotated, Any, Literal, TypedDict

from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt

from adteam.agents.roles import CODE_HANDLERS, HANDLERS
from adteam.agents.schemas import Brief
from adteam.runtime import RunContext


def merge(a: dict | None, b: dict | None) -> dict:
    return {**(a or {}), **(b or {})}


class CampaignState(TypedDict, total=False):
    product: dict
    artifacts: Annotated[dict, merge]
    decisions: Annotated[dict, merge]
    gates: Annotated[dict, merge]
    gate_rounds: Annotated[dict, merge]
    return_to: str  # node to come back to after a loop step
    return_gate: str  # the gate step whose feedback the loop step should act on
    completed: Annotated[list, operator.add]
    concept_rounds: int


@dataclass(frozen=True)
class Step:
    id: str
    kind: Literal["role", "code", "checkpoint"]
    role: str | None = None
    task: str = ""  # "" = the role's main task
    gate_back: str | None = None  # review gate: on "revise", jump back to this step id

    @property
    def key(self) -> str:
        return f"{self.role}:{self.task}" if self.task else (self.role or self.id)


@dataclass(frozen=True)
class Parallel:
    branches: tuple[tuple[Step, ...], ...]


def R(role: str, task: str = "", *, id: str | None = None, gate_back: str | None = None) -> Step:
    return Step(id or (f"{role}_{task}" if task else role), "role", role, task, gate_back)


PIPELINE: list[Step | Parallel] = [
    R("account_director"),
    Step("approve_brief", "checkpoint"),
    R("researcher"),
    R("product_marketing"),
    R("strategist"),
    R("critic", "strategy", gate_back="strategist"),
    R("creative_director"),
    R("critic", "concepts", gate_back="creative_director"),
    Step("pick_concept", "checkpoint"),
    Parallel((
        (R("copywriter"), R("social_media"), R("art_director"), R("video_producer")),
        (R("media_planner"),),
        (R("partnerships"), R("pr")),
    )),
    R("creative_director", "review", gate_back="copywriter_revise"),
    R("marketing_ops"),
    R("compliance", gate_back="copywriter_revise"),
    Step("simulator", "code"),
    R("analyst"),
    R("retrospective"),
    Step("report", "code"),
]

# Steps that only run when a review gate sends work back to them; afterwards the graph
# returns to the gate that asked.
LOOP_STEPS: list[Step] = [R("copywriter", "revise")]


def code_steps() -> dict[str, Callable[[RunContext, dict], dict]]:
    from adteam.report.build import report_step
    from adteam.sim.step import simulator_step

    return {"simulator": simulator_step, "report": report_step}


def pipeline_roles(pipeline: list[Step | Parallel] | None = None) -> set[str]:
    out: set[str] = set()
    for item in pipeline or PIPELINE:
        steps = [s for b in item.branches for s in b] if isinstance(item, Parallel) else [item]
        out.update(s.role for s in steps if s.role)
    return out


@dataclass
class Node:
    name: str
    kind: str  # role | code | checkpoint | coderole
    agent_id: str | None
    steps: list[Step] = field(default_factory=list)


def _jump_targets(pipeline: list[Step | Parallel]) -> set[str]:
    t = {"creative_director"}  # pick_concept's "another round"
    for item in pipeline:
        steps = [s for b in item.branches for s in b] if isinstance(item, Parallel) else [item]
        t.update(s.gate_back for s in steps if s.gate_back)
    return t


class _Namer:
    def __init__(self):
        self.counts: dict[str, int] = {}

    def __call__(self, base: str) -> str:
        self.counts[base] = self.counts.get(base, 0) + 1
        return base if self.counts[base] == 1 else f"{base}_{self.counts[base]}"


def _group(ctx: RunContext, steps: list[Step], targets: set[str], name: _Namer) -> list[Node]:
    nodes: list[Node] = []
    for s in steps:
        if s.kind == "role":
            agent = ctx.team.agent_for(s.role or "")
            if agent is None:  # a code role in this team (marketing_ops / video_producer)
                nodes.append(Node(name(s.id), "coderole", None, [s]))
                continue
            prev = nodes[-1] if nodes else None
            mergeable = (prev is not None and prev.kind == "role" and prev.agent_id == agent.id
                         and not prev.steps[-1].gate_back and s.id not in targets and not s.gate_back)
            if mergeable:
                prev.steps.append(s)
                continue
            nodes.append(Node(name(agent.id if s.id == s.role else s.id), "role", agent.id, [s]))
        else:
            nodes.append(Node(name(s.id), s.kind, None, [s]))
    return nodes


def plan_nodes(ctx: RunContext, pipeline: list[Step | Parallel] | None = None):
    """Returns (blocks, loop_nodes). A block is a list of node chains (one chain = sequential)."""
    pipeline = pipeline or PIPELINE
    targets = _jump_targets(pipeline)
    name = _Namer()
    blocks: list[list[list[Node]]] = []
    run: list[Step] = []

    def flush():
        if run:
            for n in _group(ctx, run, targets, name):
                blocks.append([[n]])
            run.clear()

    for item in pipeline:
        if isinstance(item, Parallel):
            if ctx.preset_obj.parallel:
                flush()
                blocks.append([_group(ctx, list(b), targets, name) for b in item.branches])
            else:
                for b in item.branches:
                    run.extend(b)
        else:
            run.append(item)
    flush()
    loop_nodes = _group(ctx, LOOP_STEPS, targets | {s.id for s in LOOP_STEPS}, name)
    return blocks, loop_nodes


def build_graph(ctx: RunContext, checkpointer: Any = None, pipeline: list[Step | Parallel] | None = None):
    blocks, loop_nodes = plan_nodes(ctx, pipeline)
    all_nodes = [n for blk in blocks for chain in blk for n in chain] + loop_nodes
    step_node = {s.id: n.name for n in all_nodes for s in n.steps}
    total = len(all_nodes) - len(loop_nodes)
    g = StateGraph(CampaignState)
    codes = code_steps()
    for i, n in enumerate(all_nodes):
        frac = min((i + 1) / total, 1.0)
        if n.kind == "role":
            g.add_node(n.name, _agent_node(ctx, n, frac))
        elif n.kind == "coderole":
            g.add_node(n.name, _code_role_node(ctx, n, frac))
        elif n.kind == "code":
            g.add_node(n.name, _code_node(ctx, n, codes[n.steps[0].id], frac))
        else:
            g.add_node(n.name, _checkpoint_node(ctx, n.steps[0].id))

    entries = [[chain[0].name for chain in blk] for blk in blocks]
    exits = [[chain[-1].name for chain in blk] for blk in blocks]

    # within-chain edges (and their gates)
    def wire(src: Node, nxt: list[str]):
        gate = next((s for s in src.steps if s.gate_back), None)
        if src.steps[0].id == "pick_concept" and "creative_director" in step_node:
            back = step_node["creative_director"]
            g.add_conditional_edges(src.name, _concept_router(ctx, back, nxt), [back, *nxt])
        elif gate is not None:
            back = step_node[gate.gate_back]
            g.add_conditional_edges(src.name, _gate_router(ctx, gate.id, back, nxt), [back, *nxt])
        elif len(nxt) == 1:
            g.add_edge(src.name, nxt[0])
        else:
            for t in nxt:
                g.add_edge(src.name, t)

    g.add_edge(START, entries[0][0])
    for bi, blk in enumerate(blocks):
        for chain in blk:
            for a, b in zip(chain, chain[1:], strict=False):
                wire(a, [b.name])
        nxt = entries[bi + 1] if bi + 1 < len(blocks) else [END]
        if len(blk) > 1:  # join after a parallel block (gates are not allowed at a join)
            assert not any(s.gate_back for ch in blk for s in ch[-1].steps)
            g.add_edge(exits[bi], nxt[0])
        else:
            wire(blk[0][-1], nxt)

    for n in loop_nodes:  # back to whichever gate sent the work
        gate_nodes = sorted({step_node[s.id] for blk in blocks for ch in blk for nd in ch
                             for s in nd.steps if s.gate_back == n.steps[0].id})
        g.add_conditional_edges(n.name, _return_router(gate_nodes), gate_nodes)
    return g.compile(checkpointer=checkpointer)


def _run_steps(ctx: RunContext, node: Node, state: CampaignState, runner) -> dict:
    merged = dict(state.get("artifacts") or {})
    updates: dict = {}
    out_state: dict = {}
    for step in node.steps:
        out = runner(step, {**state, "artifacts": merged}) or {}
        gate = out.pop("_gate", None)
        merged.update(out)
        updates.update(out)
        if gate is not None:
            rounds = dict(state.get("gate_rounds") or {})
            if gate.get("revise"):
                rounds[step.id] = rounds.get(step.id, 0) + 1
            out_state["gates"] = {step.id: gate}
            out_state["gate_rounds"] = rounds
            out_state["return_to"] = node.name
            out_state["return_gate"] = step.id
    return {"artifacts": updates, "completed": [s.id for s in node.steps], **out_state}


def _agent_node(ctx: RunContext, node: Node, frac: float):
    agent = ctx.team.agents[node.agent_id or ""]

    def run(state: CampaignState) -> dict:
        res = _run_steps(ctx, node, state, lambda st, s: HANDLERS[st.key](ctx, agent, s))
        ctx.say(agent, "done", f"{agent.title}: finished", progress=frac)
        return res

    return run


def _code_role_node(ctx: RunContext, node: Node, frac: float):
    def run(state: CampaignState) -> dict:
        res = _run_steps(ctx, node, state, lambda st, s: CODE_HANDLERS[st.role or ""](ctx, s))
        ctx.say(node.name, "done", f"{node.name.replace('_', ' ').capitalize()}: finished", progress=frac)
        return res

    return run


def _code_node(ctx: RunContext, node: Node, fn, frac: float):
    def run(state: CampaignState) -> dict:
        out = fn(ctx, state)
        ctx.say(node.name, "done", f"{node.name.title()} finished", progress=frac)
        return {"artifacts": out, "completed": [node.name]}

    return run


def _return_router(gate_nodes: list[str]):
    def route(state: CampaignState) -> str:
        r = state.get("return_to")
        return r if r in gate_nodes else gate_nodes[0]

    return route


def _gate_router(ctx: RunContext, gate_id: str, back: str, nxt: list[str]):
    def route(state: CampaignState) -> list[str] | str:
        g = (state.get("gates") or {}).get(gate_id) or {}
        rounds = (state.get("gate_rounds") or {}).get(gate_id, 0)
        if g.get("revise") and rounds <= ctx.preset_obj.max_review_rounds:
            return back
        return nxt if len(nxt) > 1 else nxt[0]

    return route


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

    def pick_concept(state: CampaignState) -> dict:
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

        outputs.write_concepts(ctx.campaign_dir, Concepts.model_validate(c), c.get("critic_notes"))
        return {"artifacts": {"concepts": c}, "decisions": {name: answer}}

    return {"approve_brief": approve_brief, "pick_concept": pick_concept}[name]


def _concept_router(ctx: RunContext, cd_node: str, nxt: list[str]):
    def route(state: CampaignState):
        d = (state.get("decisions") or {}).get("pick_concept") or {}
        if not d.get("another_round"):
            return nxt if len(nxt) > 1 else nxt[0]
        if state.get("concept_rounds", 0) <= ctx.preset_obj.max_review_rounds:
            return cd_node
        ctx.say("creative_director", "done",
                "No more concept rounds are left on this speed setting, so the team is going "
                "ahead with the Creative Director's recommended concept.")
        return nxt if len(nxt) > 1 else nxt[0]

    return route
