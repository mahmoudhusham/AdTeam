"""Money spent on cloud media, checked against ``max_spend_usd`` before every paid call (§9.1)."""

from __future__ import annotations

import json
import threading
import time

from adteam.config import Settings
from adteam.llm.base import SpendCapError

_lock = threading.Lock()


def _file(settings: Settings):
    return settings.app_data_dir / "spend.json"


def ledger(settings: Settings) -> dict:
    f = _file(settings)
    try:
        return json.loads(f.read_text(encoding="utf-8")) if f.exists() else {"total_usd": 0.0, "items": []}
    except (OSError, json.JSONDecodeError):
        return {"total_usd": 0.0, "items": []}


def left(settings: Settings) -> float:
    return max(0.0, settings.max_spend_usd - ledger(settings)["total_usd"])


def check(settings: Settings, usd: float) -> None:
    if settings.max_spend_usd <= 0:
        raise SpendCapError("Cloud images and video cost money, and your spending limit is $0. "
                            "Raise the limit in Settings first if you want final versions.")
    if usd > left(settings) + 1e-9:
        raise SpendCapError(f"This would cost about ${usd:.2f}, but only ${left(settings):.2f} is "
                            f"left of your ${settings.max_spend_usd:.2f} limit.")


def record(settings: Settings, usd: float, what: str, campaign_id: str = "") -> None:
    with _lock:
        d = ledger(settings)
        d["total_usd"] = round(d["total_usd"] + usd, 4)
        d["items"].append({"t": time.time(), "usd": round(usd, 4), "what": what, "campaign": campaign_id})
        _file(settings).write_text(json.dumps(d, indent=2), encoding="utf-8")
