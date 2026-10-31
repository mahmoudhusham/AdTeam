import pytest
import yaml

from adteam.agents.factory import ROLES, TeamConfigError, load_team, playbooks_dir
from adteam.graph import build_graph, plan_nodes


def test_all_17_playbooks_exist():
    assert len(ROLES) == 17
    for r in ROLES:
        p = playbooks_dir() / f"{r}.md"
        assert p.exists(), r
        assert len(p.read_text(encoding="utf-8").split()) > 150


@pytest.mark.parametrize("preset,n_agents", [("lean11", 11), ("full17", 17)])
def test_presets_cover_every_role(preset, n_agents):
    team = load_team(preset=preset)
    assert len(team.agents) == n_agents
    covered = {r for a in team.agents.values() for r in a.roles} | set(team.code_roles)
    assert covered == set(ROLES)


def test_system_prompt_combines_playbooks():
    team = load_team(preset="lean11")
    planner = team.agents["planner"]
    assert "Researcher" in planner.system_prompt or "researcher" in planner.system_prompt.lower()
    assert planner.system_prompt.count("\n---\n") == 1  # two playbooks joined


@pytest.mark.parametrize("preset", ["lean11", "full17"])
def test_graph_builds_from_team(preset, glowbrew, make_ctx):
    ctx = make_ctx(glowbrew, team=preset)
    blocks, loops = plan_nodes(ctx)
    names = [n.name for blk in blocks for chain in blk for n in chain] + [n.name for n in loops]
    if preset == "lean11":
        assert "planner" in names and "researcher" not in names  # roles merged into one agent
    else:
        assert "researcher" in names and "product_marketing" in names
    g = build_graph(ctx)
    assert set(names) <= set(g.get_graph().nodes)


def test_bad_team_is_rejected(tmp_path):
    bad = {"preset": "x", "presets": {"x": {"agents": {"a": {"roles": ["copywriter"]}}}}}
    f = tmp_path / "team.yaml"
    f.write_text(yaml.safe_dump(bad))
    with pytest.raises(TeamConfigError, match="not covered"):
        load_team(f)
