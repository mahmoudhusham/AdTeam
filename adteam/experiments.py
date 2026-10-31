"""MLflow logging (§5): every finished campaign is one run in a local experiment store.

Params are the decisions and config, metrics are the P10/P50/P90 KPIs, artifacts are the report
and results. The store lives under the app data folder; nothing is sent anywhere.
"""

from __future__ import annotations

from pathlib import Path

EXPERIMENT = "adteam-campaigns"


def tracking_uri(app_data_dir: Path) -> str:
    return "sqlite:///" + (app_data_dir / "mlflow.db").as_posix()


def log_campaign(app_data_dir: Path, campaign_dir: Path, product, artifacts: dict, *,
                 preset: str, team: str, mode: str, llm_name: str = "") -> str | None:
    """Returns the MLflow run id, or None if MLflow isn't installed or the store is unusable."""
    try:
        from mlflow.tracking import MlflowClient
    except ImportError:
        return None
    uri = tracking_uri(app_data_dir)
    client = MlflowClient(tracking_uri=uri)
    exp = client.get_experiment_by_name(EXPERIMENT)
    exp_id = exp.experiment_id if exp else client.create_experiment(
        EXPERIMENT, artifact_location=(app_data_dir / "mlartifacts").as_uri())
    sim = artifacts.get("simulation") or {}
    concept = artifacts.get("concepts") or {}
    chosen = (concept.get("concepts") or [{}])[min(int(concept.get("chosen_index", 0)),
                                                  max(len(concept.get("concepts") or [{}]) - 1, 0))]
    plan = (artifacts.get("media_plan") or {}).get("lines", [])
    run = client.create_run(exp_id, run_name=f"{product.name} ({campaign_dir.name})")
    rid = run.info.run_id
    params = {
        "product": product.name, "category": product.category, "objective": product.objective,
        "budget": f"{product.budget.amount} {product.budget.currency}",
        "markets": ",".join(m.country for m in product.target_markets),
        "preset": preset, "team": team, "mode": mode, "llm": llm_name,
        "concept": chosen.get("title", ""), "tone": chosen.get("tone", ""),
        "platforms": ",".join(p["platform"] for p in plan),
        "budget_split": ",".join(f"{p['platform']}={float(p['budget_share']):.2f}" for p in plan),
        "campaign_folder": str(campaign_dir),
    }
    for k, v in params.items():
        client.log_param(rid, k, str(v)[:500])
    client.set_tag(rid, "backend", "fake" if llm_name == "fake" else "real")
    client.set_tag(rid, "simulated", "true")  # anti-circularity: sim results never become validated facts
    for scope, block in (("total", sim.get("total") or {}), ("all_in", sim.get("all_in") or {})):
        for metric, r in block.items():
            if isinstance(r, dict) and "p50" in r:
                for q in ("p10", "p50", "p90"):
                    client.log_metric(rid, f"{scope}_{metric}_{q}", float(r[q]))
    opt = sim.get("optimization") or {}
    if opt.get("applied"):
        client.log_metric(rid, "optimization_uplift_p50", float(opt["uplift"]["p50"]))
    for name in ("report.md", "report.html", "simulation/results.json"):
        f = campaign_dir / name
        if f.exists():
            client.log_artifact(rid, str(f), artifact_path=str(Path(name).parent) if "/" in name else None)
    client.set_terminated(rid)
    return rid
