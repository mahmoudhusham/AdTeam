"""Marketing ops as code (§2.2): UTM + naming conventions, tracking plan and results template."""

from __future__ import annotations

import re
from urllib.parse import urlencode

from adteam.product import Product

UTM_SOURCE = {"meta": "facebook", "tiktok": "tiktok", "youtube": "youtube", "linkedin": "linkedin",
              "google_search": "google", "x": "twitter", "snapchat": "snapchat"}
UTM_MEDIUM = {"google_search": "cpc"}

# Columns match typical ads-manager exports (§5); the GUI import maps other names onto these.
RESULTS_COLUMNS = ["date", "platform", "campaign", "ad_set", "ad", "spend", "impressions", "clicks",
                   "conversions", "revenue"]


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:40] or "campaign"


def utm_url(base: str, source: str, medium: str, campaign: str, content: str) -> str:
    base = base or "https://example.com"
    sep = "&" if "?" in base else "?"
    return base + sep + urlencode({"utm_source": source, "utm_medium": medium,
                                   "utm_campaign": campaign, "utm_content": content})


def build_tracking_plan(product: Product, artifacts: dict, spec=None) -> dict:
    """One row per ad (platform x variant), each with its naming and UTM link."""
    campaign = slug(spec.campaign_name) if spec else f"{slug(product.name)}-{product.objective}"
    sources = {**UTM_SOURCE, **((spec.utm_source_by_platform or {}) if spec else {})}
    concept = artifacts.get("concepts") or {}
    chosen = (concept.get("concepts") or [{}])[concept.get("chosen_index", 0)] if concept else {}
    concept_slug = slug(chosen.get("title", "concept"))[:20]
    lines = {line["platform"]: line for line in (artifacts.get("media_plan") or {}).get("lines", [])}
    rows = []
    for plat, pc in (artifacts.get("copy") or {}).items():
        bucket = (lines.get(plat) or {}).get("bucket", "proven")
        ad_set = f"{campaign}_{plat}_{bucket}"
        for i, _v in enumerate(pc.get("variants", [])):
            ad = f"{ad_set}_{concept_slug}_v{i + 1}"
            medium = UTM_MEDIUM.get(plat, spec.utm_medium if spec else "paid_social")
            rows.append({
                "platform": plat, "campaign": campaign, "ad_set": ad_set, "ad": ad,
                "utm_source": sources.get(plat, plat), "utm_medium": medium,
                "utm_campaign": campaign, "utm_content": ad,
                "url": utm_url(product.landing_url, sources.get(plat, plat), medium, campaign, ad),
            })
    return {"campaign_name": campaign, "rows": rows, "results_columns": RESULTS_COLUMNS,
            "naming_rule": spec.naming_rule if spec else "<campaign>_<platform>_<bucket>_<concept>_v<n>"}
