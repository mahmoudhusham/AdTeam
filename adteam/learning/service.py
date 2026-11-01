"""Glue for the learning loop: retrieval at campaign start, recording at the end, real-results import."""

from __future__ import annotations

import csv
import json
import re
from pathlib import Path

from adteam.campaign import load_artifacts
from adteam.learning import bayes, calibration, ledger
from adteam.outputs import write_json
from adteam.product import Product

RETRIEVED = "_state/learnings_retrieved.json"
REAL_FILE = "_state/real_results.json"
CAL_FILE = "_state/calibration.json"


def _learns(ctx) -> bool:
    """Fake-LLM runs (demo, tests) must not fill the user's ledger unless a test asks for it."""
    return ctx.learn and (ctx.backend != "fake" or ctx.settings.learn_from_fake)


# --- retrieval (start of a campaign) ---------------------------------------------------------


def retrieved_for(ctx, k: int = 5) -> list[dict]:
    """The learnings the team sees for this campaign. Computed once, then read back from the folder
    so a resumed run sees the same list."""
    if not ctx.learn:
        return []
    f = ctx.campaign_dir / RETRIEVED
    if f.exists():
        try:
            return json.loads(f.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            pass
    from adteam.llm.embed import make_embedder

    try:
        items = ledger.retrieve(ctx.settings.db_path, ctx.product, make_embedder(ctx.settings, ctx.backend), k)
    except Exception as e:  # noqa: BLE001 - embeddings down must not stop a campaign
        ctx.say("account_director", "working",
                f"Past learnings were skipped this time ({type(e).__name__}); the team starts fresh.")
        return []
    write_json(f, items)
    return items


def digest(items: list[dict]) -> str:
    """Short text for the Strategist's and Creative Director's prompts."""
    if not items:
        return ""
    lines = []
    for x in items:
        tag = {"validated": "proven by real results", "refuted": "real results say this does NOT work",
               "hypothesis": "unproven idea"}.get(x["status"], x["status"])
        lines.append(f"{x['ref']} [{tag}] {x['statement'][:220]}")
    return (
        "LEARNINGS FROM EARLIER CAMPAIGNS\n" + "\n".join(lines)
        + "\nRules: build on proven ones when they fit; never repeat refuted ones; unproven ideas may "
          "only be tried in the experimental slice (the 10% bucket). In learnings_applied and "
          "learnings_rejected write one line per learning as 'L1: why you used it' or 'L2: why you "
          "left it out'. Mention every learning above in one of the two lists."
    )


def sort_refs(texts: list[str], items: list[dict]) -> tuple[dict[str, str], list[str]]:
    """{ref: why} from lines like 'L2: because ...' plus the lines that cite no known ref."""
    refs = {x["ref"] for x in items}
    got: dict[str, str] = {}
    loose: list[str] = []
    for t in texts:
        m = re.match(r"\s*(L\d+)\b[:\-. ]*(.*)", str(t), flags=re.S)
        if m and m.group(1) in refs:
            got.setdefault(m.group(1), m.group(2).strip())
        else:
            loose.append(str(t))
    return got, loose


def applied_report(items: list[dict], applied: list[str], rejected: list[str]) -> dict:
    """Structured applied/rejected for the Learnings tab and report. Anything the team left out of
    both lists is shown as rejected with that reason, so the page is complete and honest."""
    a, loose_a = sort_refs(applied, items)
    r, loose_r = sort_refs(rejected, items)
    out = {"applied": [], "rejected": []}
    for x in items:
        base = {"ref": x["ref"], "id": x["id"], "statement": x["statement"], "status": x["status"]}
        if x["ref"] in a:
            out["applied"].append({**base, "why": a[x["ref"]]})
        else:
            out["rejected"].append({**base, "why": r.get(x["ref"]) or "The team did not give a reason."})
    out["applied"] += [{"statement": t, "why": ""} for t in loose_a if t.strip()]
    out["rejected"] += [{"statement": t, "why": ""} for t in loose_r if t.strip()]
    return out


# --- recording (end of a campaign) -----------------------------------------------------------


def campaign_record(ctx, artifacts: dict) -> dict:
    """§5 'Campaign record': brief, decisions, simulated results (real results join it on import)."""
    plan = (artifacts.get("media_plan") or {}).get("lines", [])
    concepts = artifacts.get("concepts") or {}
    chosen = (concepts.get("concepts") or [{}])[min(int(concepts.get("chosen_index", 0)),
                                                   max(len(concepts.get("concepts") or [{}]) - 1, 0))]
    sim = artifacts.get("simulation") or {}
    return {
        "product": ctx.product.model_dump(mode="json"), "brief": artifacts.get("brief"),
        "decisions": {"team_preset": ctx.team.preset, "speed_preset": ctx.preset, "mode": ctx.mode,
                      "platforms": [p["platform"] for p in plan],
                      "budget_split": {p["platform"]: p["budget_share"] for p in plan},
                      "concept": chosen.get("title"), "tone": chosen.get("tone"),
                      "hooks": [v.get("hook") for pc in (artifacts.get("copy") or {}).values()
                                for v in pc.get("variants", [])],
                      "formats": {k: pc.get("format") for k, pc in (artifacts.get("copy") or {}).items()}},
        "simulated": {"total": sim.get("total"), "all_in": sim.get("all_in")},
        "real_results": None,
    }


def record_campaign(ctx, artifacts: dict) -> dict:
    """Retrospective: write the record, add the Analyst's hypotheses and playbook proposals to the
    ledger (hypotheses only: anti-circularity), and return the structured learnings artifact."""
    from adteam.learning import playbooks

    items = retrieved_for(ctx)
    s = artifacts.get("strategy") or {}
    cd = artifacts.get("concepts") or {}
    rep = applied_report(items, list(s.get("learnings_applied", [])) + list(cd.get("learnings_applied", [])),
                         list(s.get("learnings_rejected", [])) + list(cd.get("learnings_rejected", [])))
    analysis = artifacts.get("analysis") or {}
    hyps = [h for h in analysis.get("hypotheses", []) if str(h).strip()]
    write_json(ctx.campaign_dir / "campaign_record.json", campaign_record(ctx, artifacts))
    stored: list[dict] = []
    if _learns(ctx):
        from adteam.llm.embed import make_embedder

        sim = artifacts.get("simulation") or {}
        total = (sim.get("total") or {}).get("conversions") or {}
        plats = [p["platform"] for p in (artifacts.get("media_plan") or {}).get("lines", [])]
        emb = None
        try:
            emb = make_embedder(ctx.settings, ctx.backend)
        except Exception:  # noqa: BLE001
            emb = None
        for h in hyps:
            stored.append(ledger.add_learning(
                ctx.settings.db_path, str(h), scope=ledger.scope_for(ctx.product, plats[0] if plats else ""),
                evidence=[{"campaign_id": ctx.campaign_dir.name, "kind": "sim",
                           "note": "Suggested by the Analyst from simulated results.",
                           "metrics": {"simulated_conversions_p50": total.get("p50")}}],
                source="sim", status="hypothesis", embedder=emb))
        playbooks.add_proposals(ctx.settings.db_path, ctx.campaign_dir.name, analysis.get("playbook_proposals", []))
    return {"applied": rep["applied"], "rejected": rep["rejected"],
            "hypotheses": [{"statement": h, "source": "sim", "status": "hypothesis",
                            "id": next((x["id"] for x in stored if x["statement"] == str(h).strip()), None)}
                           for h in hyps],
            "retrieved": len(items)}


# --- real results ----------------------------------------------------------------------------


def upload_path(folder: Path, suffix: str) -> Path:
    for old in (folder / "_state").glob("real_upload.*"):
        old.unlink()
    return folder / "_state" / f"real_upload{suffix}"


def preview(path: Path) -> dict:
    headers, rows = calibration.read_table(path)
    mapping = calibration.detect_mapping(headers)
    return {"headers": headers, "mapping": mapping, "rows": len(rows),
            "preview": [[("" if c is None else str(c)) for c in r[: len(headers)]] for r in rows[:8]],
            "missing": [c for c in calibration.REQUIRED if not mapping.get(c)]}


def template_csv(folder: Path) -> str:
    """The results template: one row per tracked ad, to be filled from the ads manager."""
    import io

    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(calibration.RESULTS_COLUMNS)
    tp = folder / "tracking_plan.csv"
    rows = list(csv.DictReader(tp.open(encoding="utf-8-sig"))) if tp.exists() else []
    for r in rows:
        w.writerow(["", r.get("platform", ""), r.get("campaign", ""), r.get("ad_set", ""), r.get("ad", ""),
                    "", "", "", "", ""])
    if not rows:
        w.writerow(["2027-01-11", "meta", "my-campaign", "my-ad-set", "my-ad", 120.5, 15000, 180, 6, 300])
    return buf.getvalue()


def run_import(db_path: Path, camp, file: Path, mapping: dict | None = None, *, update_priors: bool = True) -> dict:
    """Parse, compare with the simulation, update priors and derive learnings. Idempotent per campaign."""
    folder = Path(camp.folder)
    arts = load_artifacts(folder)
    sim = arts.get("simulation")
    if not sim:
        raise calibration.ImportError_("This campaign has no simulation to compare with yet.")
    headers, rows = calibration.read_table(file)
    mapping = {**calibration.detect_mapping(headers), **{k: v for k, v in (mapping or {}).items()}}
    parsed, warnings = calibration.parse_rows(headers, rows, mapping)
    agg = calibration.aggregate(parsed)
    product = Product.model_validate(camp.product)
    comparison = calibration.compare(sim, agg)
    tp = folder / "tracking_plan.csv"
    tracking = list(csv.DictReader(tp.open(encoding="utf-8-sig"))) if tp.exists() else []
    rk = calibration.ranker_check(agg, sim, tracking)
    changes: list[dict] = []
    if update_priors and not camp.is_demo:  # a demo campaign's numbers are made up
        changes = bayes.update_from_real(camp.id, agg, product, db_path=db_path)
    derived = calibration.derive_learnings(agg, comparison, rk, product, camp.id)
    ledger.remove_auto_real(db_path, camp.id)
    new = []
    for d in derived:
        if camp.is_demo:
            break
        new.append(ledger.add_learning(db_path, d["statement"], scope=d["scope"], evidence=d["evidence"],
                                       source="real", status=d.get("status", "validated"),
                                       confidence=d["confidence"]))
    result = {
        "imported": True, "rows": agg["rows"], "warnings": warnings, "mapping": mapping,
        "platforms": {k: {**{c: v[c] for c in calibration.NUMERIC}, "days": v["days"], **calibration.rates(v)}
                      for k, v in agg["platforms"].items()},
        "comparison": comparison, "ranker": rk, "prior_changes": changes, "learnings": new,
        "demo_note": ("This is the demo campaign, so nothing was learned from it." if camp.is_demo else ""),
    }
    write_json(folder / REAL_FILE, {"aggregated": {**agg, "platforms": {
        k: {kk: vv for kk, vv in v.items() if kk != "daily_cpm"} for k, v in agg["platforms"].items()}}})
    write_json(folder / CAL_FILE, result)
    rec = folder / "campaign_record.json"
    if rec.exists():
        d = json.loads(rec.read_text(encoding="utf-8"))
        d["real_results"] = {"platforms": result["platforms"], "calibration": comparison["plain"]}
        write_json(rec, d)
    return result


def load_calibration(folder: Path) -> dict | None:
    p = folder / CAL_FILE
    try:
        return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None
    except (OSError, json.JSONDecodeError):
        return None
