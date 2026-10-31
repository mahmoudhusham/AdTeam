"""The demo campaign: a finished sample campaign that opens instantly (§9.2.1).

It is generated with the deterministic fake team (no AI model needed, ~2 seconds), so users
can explore every screen before their first real run. It is clearly marked as a demo.
"""

from __future__ import annotations

import uuid

from sqlmodel import select

from adteam.campaign import new_campaign_dir
from adteam.config import Settings, project_root
from adteam.product import load_product
from adteam.storage import Campaign, Job, session


def ensure_demo(settings: Settings) -> Campaign:
    with session(settings.db_path) as s:
        existing = s.exec(select(Campaign).where(Campaign.is_demo == True)).first()  # noqa: E712
        if existing and existing.status == "done":
            return existing
        if existing:
            s.delete(existing)
            s.commit()
    product = load_product(project_root() / "examples" / "glowbrew.yaml")
    c = Campaign(
        name=f"{product.name} (demo)", is_demo=True, mode="autopilot", preset="speed",
        backend="fake", product_json=product.model_dump_json(), status="queued",
        folder=str(new_campaign_dir(settings.campaigns_dir, product)),
    )
    job = Job(campaign_id=c.id, thread_id=uuid.uuid4().hex, status="demo")
    with session(settings.db_path) as s:
        s.add_all([c, job])
        s.commit()
    from adteam.api.worker import run_job

    run_job(job)  # synchronous: the fake team finishes in a couple of seconds
    with session(settings.db_path) as s:
        return s.get(Campaign, c.id)
