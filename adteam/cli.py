"""Developer CLI. End users never need this; everything is in the GUI."""

from __future__ import annotations

import time
import uuid
from pathlib import Path

import typer

from adteam.config import PRESETS, get_settings

app = typer.Typer(add_completion=False, help="AdTeam developer CLI.")


@app.command()
def run(
    product_file: Path = typer.Argument(..., exists=True, help="product.yaml"),
    llm: str = typer.Option("settings", help="'fake' for the deterministic fake LLM, 'ollama' or 'settings'."),
    preset: str = typer.Option(None, help="speed | balanced | quality"),
    team: str = typer.Option(None, help="lean11 | full17 | custom"),
    out: Path = typer.Option(None, help="Folder for campaign output (default: Documents/AdTeam)."),
    quiet: bool = typer.Option(False, help="Only print the final result."),
) -> None:
    """Run a whole campaign on autopilot and write the campaign folder."""
    from adteam.agents.factory import load_team
    from adteam.campaign import new_campaign_dir, open_checkpointer, run_campaign
    from adteam.config import TierModel
    from adteam.product import load_product
    from adteam.runtime import RunContext

    if llm not in ("fake", "ollama", "settings"):
        raise typer.BadParameter("--llm must be one of: fake, ollama, settings")
    settings = get_settings()
    if llm == "ollama":
        settings = settings.model_copy(update={
            "strategic": TierModel(provider="ollama", model=settings.strategic.model if settings.strategic.provider == "ollama" else ""),
            "worker": TierModel(provider="ollama", model=settings.worker.model if settings.worker.provider == "ollama" else ""),
        })
    preset = preset or settings.preset
    if preset not in PRESETS:
        raise typer.BadParameter(f"Unknown preset {preset!r}")
    product = load_product(product_file)
    folder = new_campaign_dir(out or settings.campaigns_dir, product)
    t0 = time.perf_counter()

    def emit(ev):
        if quiet or ev.partial_text:
            return
        typer.echo(f"[{time.perf_counter() - t0:7.1f}s] {ev.agent:>18} | {ev.status:<8} | {ev.plain_language_message}")

    ctx = RunContext(
        settings=settings,
        team=load_team(settings.team_file, preset=team),
        product=product,
        campaign_dir=folder,
        preset=preset,
        backend="fake" if llm == "fake" else None,
        mode="autopilot",
        emit=emit,
    )
    # CLI runs keep their checkpoint inside the campaign folder, not in the app's data folder.
    cp = open_checkpointer(folder / "_state" / "checkpoints.db")
    try:
        outcome = run_campaign(ctx, uuid.uuid4().hex, cp)
    finally:
        cp.conn.close()
    secs = time.perf_counter() - t0
    u = ctx.usage.as_dict()
    typer.echo(f"\nDone in {secs / 60:.1f} min ({secs:.0f}s). LLM calls: {u['calls']}, "
               f"output tokens: {u['output_tokens']}, retries: {u['retries']}.")
    typer.echo(f"Campaign folder: {folder}")
    if outcome.status != "done":
        raise typer.Exit(1)


@app.command()
def serve(port: int = 0, open_browser: bool = False) -> None:
    """Start the API + worker (developer mode). Prints the URL with its token."""
    from adteam.api.server import serve as _serve

    _serve(port=port, open_browser=open_browser)


@app.command("team")
def team_cmd(preset: str = typer.Option(None)) -> None:
    """Show how roles are grouped into agents."""
    from adteam.agents.factory import load_team

    t = load_team(get_settings().team_file, preset=preset)
    typer.echo(f"Team preset: {t.preset} ({len(t.agents)} agents)")
    for a in t.agents.values():
        typer.echo(f"  {a.title:<20} {a.tier:<9} {', '.join(a.roles)}")
    if t.code_roles:
        typer.echo(f"  (as code: {', '.join(t.code_roles)})")


if __name__ == "__main__":
    app()


@app.command("validate-ranker")
def validate_ranker(
    csv: Path = typer.Option(..., exists=True, help="Upworthy Research Archive packages CSV."),
    n: int = typer.Option(60, help="How many headline tests to sample."),
    llm: str = typer.Option("settings", help="'fake', 'ollama' or 'settings'."),
    preset: str = typer.Option("balanced", help="speed | balanced | quality (picks the model and judgements per pair)."),
) -> None:
    """Backtest the creative ranker on real headline A/B tests -> reports/validation.md (§4.3)."""
    from adteam.config import TierModel
    from adteam.llm.base import make_llm
    from adteam.sim.validate import run_validation

    if preset not in PRESETS:
        raise typer.BadParameter(f"Unknown preset {preset!r}")
    settings = get_settings()
    if llm == "ollama":
        settings = settings.model_copy(update={"strategic": TierModel(provider="ollama", model="")})
    model = make_llm(settings, "strategic", backend="fake" if llm == "fake" else None, preset=preset)
    t0 = time.perf_counter()

    def tick(i: int, total: int) -> None:
        typer.echo(f"[{time.perf_counter() - t0:7.0f}s] test {i}/{total}")

    res = run_validation(csv, model, n_tests=n, rounds=PRESETS[preset].ranker_rounds,
                         meta={"model": model.name, "preset": preset,
                               "dataset": f"Upworthy Research Archive ({csv.name})"}, on_test=tick)
    typer.echo(f"Top-1 {res['top1_accuracy']:.1%} (random {res['random_top1']:.1%}), "
               f"Kendall tau {res['kendall_tau']:.3f}. Wrote reports/validation.md")


@app.command("import-results")
def import_results(
    campaign: str = typer.Argument(..., help="Campaign id (see the app) or its folder."),
    file: Path = typer.Argument(..., exists=True, help="Ads-manager export (.csv or .xlsx)."),
) -> None:
    """Import real results: calibration report, prior updates and learnings (§5)."""
    from sqlmodel import select

    from adteam.learning import service
    from adteam.storage import Campaign, session

    st = get_settings()
    with session(st.db_path) as s:
        c = s.get(Campaign, campaign) or s.exec(select(Campaign).where(Campaign.folder == str(Path(campaign)))).first()
    if c is None:
        raise typer.BadParameter("No campaign with that id or folder.")
    res = service.run_import(st.db_path, c, file)
    typer.echo(res["comparison"]["plain"])
    typer.echo(f"Prior changes: {len(res['prior_changes'])}. New learnings: {len(res['learnings'])}.")


@app.command("experiment")
def experiment_cmd(
    teams: str = typer.Option("lean11,full17", help="Comma-separated team presets."),
    products: list[Path] = typer.Option(None, help="Product files (default: examples/*.yaml)."),  # noqa: B008
    repeats: int = typer.Option(2, help="Runs per team and product."),
    llm: str = typer.Option("settings", help="'fake', 'ollama' or 'settings'."),
    preset: str = typer.Option(None, help="speed | balanced | quality"),
    out: Path = typer.Option(None, help="Folder for the campaign output."),
) -> None:
    """Run the team experiment (lean11 vs full17) and write reports/team_experiment.md (§2.4)."""
    import uuid

    from adteam import experiment as exp
    from adteam.agents.factory import load_team
    from adteam.campaign import new_campaign_dir, open_checkpointer, run_campaign
    from adteam.config import TierModel
    from adteam.product import load_product
    from adteam.runtime import RunContext
    from adteam.storage import Campaign, session

    if llm not in ("fake", "ollama", "settings"):
        raise typer.BadParameter("--llm must be one of: fake, ollama, settings")
    settings = get_settings()
    if llm == "ollama":
        settings = settings.model_copy(update={
            "strategic": TierModel(provider="ollama", model=settings.strategic.model if settings.strategic.provider == "ollama" else ""),
            "worker": TierModel(provider="ollama", model=settings.worker.model if settings.worker.provider == "ollama" else ""),
        })
    preset = preset or settings.preset
    if preset not in PRESETS:
        raise typer.BadParameter(f"Unknown preset {preset!r}")
    team_list = [t.strip() for t in teams.split(",") if t.strip()]
    files = list(products or exp.example_products())
    eid = uuid.uuid4().hex[:8]
    total = len(files) * len(team_list) * repeats
    n = 0
    for path in files:
        product = load_product(path)
        for rep in range(1, repeats + 1):
            for team in team_list:  # alternate teams so a slow minute hits both equally
                n += 1
                folder = new_campaign_dir(out or settings.campaigns_dir, product)
                typer.echo(f"[{n}/{total}] {product.name} / {team} / run {rep}")
                ctx = RunContext(settings=settings, team=load_team(settings.team_file, preset=team),
                                 product=product, campaign_dir=folder, preset=preset,
                                 backend="fake" if llm == "fake" else None, mode="autopilot",
                                 learn=False)  # runs must not learn from each other
                cp = open_checkpointer(folder / "_state" / "checkpoints.db")
                try:
                    outcome = run_campaign(ctx, uuid.uuid4().hex, cp)
                finally:
                    cp.conn.close()
                with session(settings.db_path) as s:
                    s.add(Campaign(name=f"{product.name} (experiment run {rep})", product_json=product.model_dump_json(),
                                   folder=str(folder), status="done" if outcome.status == "done" else "error",
                                   mode="autopilot", preset=preset, team_preset=team,
                                   backend="fake" if llm == "fake" else None, experiment_id=eid,
                                   headline=(outcome.artifacts.get("analysis") or {}).get("headline", "")))
                    s.commit()
    path, data = exp.write_report(settings.db_path, eid)
    typer.echo(f"\n{data['recommendation']['text']}\nWrote {path}")


@app.command("experiment-report")
def experiment_report_cmd(experiment_id: str = typer.Option(None, help="Limit to one experiment.")) -> None:
    """Rebuild reports/team_experiment.md from the finished runs and blind ratings so far."""
    from adteam import experiment as exp

    path, data = exp.write_report(get_settings().db_path, experiment_id)
    typer.echo(f"{data['recommendation']['text']}\nWrote {path}")
