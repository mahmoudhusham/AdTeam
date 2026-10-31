"""Re-run the deterministic checks after a human edit, a new version, or before export (§8).

The Compliance agent's judgement review is kept as it was; the code checks are always current,
so a banned word typed in by hand can never slip into an export.
"""

from __future__ import annotations

from pathlib import Path

from adteam.campaign import load_artifacts, snapshot_artifacts
from adteam.compliance.rules import run_checks
from adteam.product import Product


def refresh_compliance(folder: Path, product: Product) -> dict:
    from adteam.outputs import write_compliance

    arts = load_artifacts(folder)
    if "compliance" not in arts:
        return {}
    comp = {**arts["compliance"], "checks": run_checks(product, arts)}
    arts["compliance"] = comp
    snapshot_artifacts(folder, arts)
    write_compliance(folder, comp, product)
    return comp
