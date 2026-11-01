"""Real-results import and the calibration report (§5, §9.2.7).

Reads an ads-manager CSV/Excel export, auto-detects the columns, aggregates per platform,
compares the real numbers with the simulation's P10-P90 ranges and derives measured learnings.
"""

from __future__ import annotations

import csv
import io
import re
from collections import defaultdict
from datetime import date, datetime
from pathlib import Path

from adteam.ops.tracking import RESULTS_COLUMNS

REQUIRED = ("platform", "spend", "impressions", "clicks")
NUMERIC = ("spend", "impressions", "clicks", "conversions", "revenue")

SYNONYMS: dict[str, tuple[str, ...]] = {
    "date": ("date", "day", "reporting starts", "reporting date", "report date", "start date"),
    "platform": ("platform", "channel", "network", "publisher platform", "source", "publisher"),
    "campaign": ("campaign", "campaign name"),
    "ad_set": ("ad set", "adset", "ad set name", "ad group", "ad group name", "adgroup"),
    "ad": ("ad", "ad name", "creative", "creative name", "ad id"),
    "spend": ("spend", "amount spent", "cost", "amount spent usd", "total spend", "spent"),
    "impressions": ("impressions", "impr", "impr.", "views", "reach impressions"),
    "clicks": ("clicks", "link clicks", "all clicks", "clicks all", "click"),
    "conversions": ("conversions", "purchases", "results", "leads", "sign ups", "signups", "orders",
                    "website purchases", "conv.", "actions"),
    "revenue": ("revenue", "purchase conversion value", "conversion value", "sales", "value",
                "purchase value", "total conversion value"),
}

PLATFORM_ALIASES = {
    "meta": "meta", "facebook": "meta", "fb": "meta", "instagram": "meta", "ig": "meta",
    "facebook ads": "meta", "meta ads": "meta", "tiktok": "tiktok", "tik tok": "tiktok",
    "tiktok ads": "tiktok", "youtube": "youtube", "youtube ads": "youtube", "google video": "youtube",
    "linkedin": "linkedin", "linkedin ads": "linkedin", "google": "google_search", "google ads": "google_search",
    "google search": "google_search", "google_search": "google_search", "search": "google_search",
    "x": "x", "twitter": "x", "x ads": "x", "snapchat": "snapchat", "snap": "snapchat",
}

PLATFORM_NAMES = {"meta": "Meta", "tiktok": "TikTok", "youtube": "YouTube", "linkedin": "LinkedIn",
                  "google_search": "Google Search", "x": "X", "snapchat": "Snapchat"}


class ImportError_(ValueError):  # noqa: N801 - plain-language errors for the GUI
    pass


def _clean(h: str) -> str:
    return re.sub(r"[^a-z0-9. ]+", " ", str(h).lower()).strip()


def read_table(path: Path) -> tuple[list[str], list[list]]:
    """(headers, rows) from a .csv or .xlsx file."""
    ext = path.suffix.lower()
    if ext in (".xlsx", ".xlsm"):
        try:
            import openpyxl
        except ImportError as e:  # pragma: no cover
            raise ImportError_("Excel files need an extra component. Please save the file as CSV.") from e
        wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
        ws = wb.active
        data = [list(r) for r in ws.iter_rows(values_only=True)]
        wb.close()
    elif ext in (".csv", ".tsv", ".txt"):
        raw = path.read_bytes()
        text = None
        for enc in ("utf-8-sig", "utf-16", "cp1252"):
            try:
                text = raw.decode(enc)
                break
            except UnicodeError:
                continue
        text = text or raw.decode("utf-8", errors="replace")
        try:
            dialect = csv.Sniffer().sniff(text[:4096], delimiters=",;\t|")
        except csv.Error:
            dialect = csv.excel
        data = [list(r) for r in csv.reader(io.StringIO(text), dialect)]
    else:
        raise ImportError_("Please use a CSV or Excel (.xlsx) file.")
    data = [r for r in data if any(str(c).strip() for c in r if c is not None)]
    if len(data) < 2:
        raise ImportError_("That file has no rows of results. Check that you picked the right export.")
    headers = [str(c).strip() if c is not None else "" for c in data[0]]
    return headers, data[1:]


def detect_mapping(headers: list[str]) -> dict[str, str | None]:
    """Canonical column -> the file's header (best guess), or None."""
    cleaned = {h: _clean(h) for h in headers}
    mapping: dict[str, str | None] = {}
    used: set[str] = set()
    for col in RESULTS_COLUMNS:
        found = None
        for h, c in cleaned.items():  # exact match first, then a header that contains a synonym
            if h not in used and c in SYNONYMS[col]:
                found = h
                break
        if found is None:
            for h, c in cleaned.items():
                if h not in used and any(c.startswith(s) or (len(s) > 4 and s in c) for s in SYNONYMS[col]):
                    found = h
                    break
        mapping[col] = found
        if found:
            used.add(found)
    return mapping


def _num(v) -> float | None:
    if v is None or str(v).strip() in ("", "-", "--", "n/a", "N/A"):
        return None
    if isinstance(v, int | float):
        return float(v)
    s = re.sub(r"[^\d,.\-]", "", str(v))
    if not s:
        return None
    if "," in s and "." in s:
        s = s.replace(",", "") if s.rfind(".") > s.rfind(",") else s.replace(".", "").replace(",", ".")
    elif "," in s:
        s = s.replace(",", ".") if re.fullmatch(r"-?\d+,\d{1,2}", s) else s.replace(",", "")
    try:
        return float(s)
    except ValueError:
        return None


def _date(v) -> str | None:
    if isinstance(v, datetime):
        return v.date().isoformat()
    if isinstance(v, date):
        return v.isoformat()
    s = str(v or "").strip()
    for fmt in ("%Y-%m-%d", "%m/%d/%Y", "%d/%m/%Y", "%Y/%m/%d", "%d-%m-%Y", "%b %d, %Y", "%d %b %Y"):
        try:
            return datetime.strptime(s[:19] if fmt == "%Y-%m-%d" else s, fmt).date().isoformat()
        except ValueError:
            continue
    return None


def platform_key(v) -> str | None:
    s = _clean(v)
    return PLATFORM_ALIASES.get(s) or next((PLATFORM_ALIASES[k] for k in PLATFORM_ALIASES if k in s.split()), None)


def parse_rows(headers: list[str], rows: list[list], mapping: dict[str, str | None]) -> tuple[list[dict], list[str]]:
    """Normalised rows plus plain-language warnings. Raises when a required column is missing."""
    missing = [c for c in REQUIRED if not mapping.get(c)]
    if missing:
        raise ImportError_("We couldn't find the " + ", ".join(m.replace("_", " ") for m in missing)
                           + " column. Pick it in the column list and try again.")
    idx = {c: headers.index(h) for c, h in mapping.items() if h and h in headers}
    out: list[dict] = []
    skipped_platform: set[str] = set()
    bad = 0
    for r in rows:
        def cell(c: str, r=r):
            i = idx.get(c)
            return r[i] if i is not None and i < len(r) else None

        plat = platform_key(cell("platform"))
        if plat is None:
            skipped_platform.add(str(cell("platform") or "(blank)"))
            continue
        row = {"platform": plat, "date": _date(cell("date")) if "date" in idx else None,
               "campaign": str(cell("campaign") or ""), "ad_set": str(cell("ad_set") or ""),
               "ad": str(cell("ad") or "")}
        for c in NUMERIC:
            row[c] = _num(cell(c)) or 0.0
        if row["impressions"] < 0 or row["spend"] < 0 or row["clicks"] > row["impressions"] > 0:
            bad += 1
            continue
        out.append(row)
    warnings = []
    if skipped_platform:
        warnings.append("Rows for platforms we don't track were skipped: " + ", ".join(sorted(skipped_platform)[:5]) + ".")
    if bad:
        warnings.append(f"{bad} row(s) had impossible numbers (for example more clicks than views) and were skipped.")
    if not out:
        raise ImportError_("None of the rows could be read. Check the platform names and numbers.")
    return out, warnings


def aggregate(rows: list[dict]) -> dict:
    plats: dict[str, dict] = {}
    ads: dict[tuple[str, str], dict] = defaultdict(lambda: dict.fromkeys(NUMERIC, 0.0))
    for r in rows:
        p = plats.setdefault(r["platform"], {**dict.fromkeys(NUMERIC, 0.0), "dates": set(), "daily": defaultdict(
            lambda: [0.0, 0.0])})
        for c in NUMERIC:
            p[c] += r[c]
        if r["date"]:
            p["dates"].add(r["date"])
            p["daily"][r["date"]][0] += r["spend"]
            p["daily"][r["date"]][1] += r["impressions"]
        if r["ad"]:
            a = ads[(r["platform"], r["ad"])]
            for c in NUMERIC:
                a[c] += r[c]
    out = {}
    for k, p in plats.items():
        dates = sorted(p["dates"])
        out[k] = {**{c: p[c] for c in NUMERIC}, "days": len(dates) or 1, "start": dates[0] if dates else "",
                  "end": dates[-1] if dates else "",
                  "daily_cpm": [s / i * 1000 for s, i in p["daily"].values() if i >= 100 and s > 0]}
    return {"platforms": out,
            "ads": [{"platform": k[0], "ad": k[1], **v} for k, v in ads.items()],
            "rows": len(rows)}


def rates(row: dict) -> dict[str, float | None]:
    imp, clicks, conv, spend, rev = (row[c] for c in ("impressions", "clicks", "conversions", "spend", "revenue"))
    return {"ctr": clicks / imp if imp > 0 else None, "cvr": conv / clicks if clicks > 0 else None,
            "cpm": spend / imp * 1000 if imp > 0 else None, "cpa": spend / conv if conv > 0 else None,
            "roas": rev / spend if spend > 0 and rev > 0 else None}


METRIC_LABEL = {"ctr": "Click rate", "cvr": "Share of clickers who buy", "cpm": "Cost per 1,000 views",
                "cpa": "Cost per sale", "roas": "Return on ad spend"}


def _sim_range(block: dict, metric: str) -> dict | None:
    r = block.get(metric)
    if isinstance(r, dict) and "p50" in r:
        return r
    if metric == "cvr" and block.get("clicks") and block.get("conversions") and block["clicks"]["p50"] > 0:
        cl, cv = block["clicks"], block["conversions"]
        return {k: cv[k] / cl[k] for k in ("p10", "p50", "p90") if cl[k] > 0}
    if metric == "cpm" and block.get("spend") and block.get("impressions") and block["impressions"]["p50"] > 0:
        sp, im = block["spend"], block["impressions"]
        return {k: sp[k] / im[k] * 1000 for k in ("p10", "p50", "p90") if im[k] > 0}
    return None


def compare(sim: dict, agg: dict) -> dict:
    """Sim-vs-real per platform and metric (rates only: real spend rarely equals the plan)."""
    checks = []
    for plat, row in agg["platforms"].items():
        block = (sim.get("channels") or {}).get(plat)
        if not block:
            continue
        real = rates(row)
        for metric in ("ctr", "cvr", "cpm", "cpa", "roas"):
            r = _sim_range(block, metric)
            v = real.get(metric)
            if not r or v is None or len(r) < 3:
                continue
            p50 = r["p50"]
            checks.append({
                "platform": plat, "metric": metric, "label": METRIC_LABEL[metric], "real": v,
                "sim": {"p10": r["p10"], "p50": p50, "p90": r["p90"]},
                "error_pct": (v - p50) / p50 * 100 if p50 else None,
                "in_range": r["p10"] <= v <= r["p90"],
                "verdict": ("inside" if r["p10"] <= v <= r["p90"] else ("above" if v > r["p90"] else "below")),
            })
    inside = sum(1 for c in checks if c["in_range"])
    return {"checks": checks, "inside": inside, "total": len(checks), "plain": plain_calibration(checks)}


def plain_calibration(checks: list[dict]) -> str:
    if not checks:
        return ("The real results didn't overlap with anything the simulation predicted, so there is "
                "nothing to compare yet.")
    inside = [c for c in checks if c["in_range"]]
    off = sorted((c for c in checks if not c["in_range"]), key=lambda c: -abs(c["error_pct"] or 0))
    s = f"{len(inside)} of {len(checks)} real numbers landed inside the range the simulation gave. "
    if off:
        c = off[0]
        s += (f"The biggest miss: {PLATFORM_NAMES.get(c['platform'], c['platform'])} "
              f"{c['label'].lower()} came in {c['verdict']} the range ({abs(c['error_pct'] or 0):.0f}% "
              f"{'higher' if (c['error_pct'] or 0) > 0 else 'lower'} than the likely value). ")
    else:
        s += "Everything fell inside the range. "
    return s + "The simulator's starting numbers were updated from these results."


def ranker_check(agg: dict, sim: dict, tracking_rows: list[dict]) -> list[dict]:
    """Did the AI ranking pick the ad that really got the best click rate (per platform)?"""
    ranking = ((sim.get("creative") or {}).get("ranking")) or {}
    by_ad = {(r["platform"], r["ad"]): r for r in agg.get("ads", [])}
    out = []
    for plat, rk in ranking.items():
        order = rk.get("order") or []
        variants: dict[int, float] = {}
        for tr in tracking_rows:
            if tr.get("platform") != plat:
                continue
            m = re.search(r"_v(\d+)$", tr.get("ad", ""))
            a = by_ad.get((plat, tr.get("ad", "")))
            if m and a and a["impressions"] >= 500:
                variants[int(m.group(1)) - 1] = a["clicks"] / a["impressions"]
        if len(variants) >= 2 and order:
            best_real = max(variants, key=lambda i: variants[i])
            pred = next((i for i in order if i in variants), None)
            out.append({"platform": plat, "predicted": pred, "actual_best": best_real,
                        "hit": pred == best_real, "ads": len(variants)})
    return out


def derive_learnings(agg: dict, comparison: dict, ranker: list[dict], product, campaign_id: str) -> list[dict]:
    """Measured, validated statements (source: real). Plain facts, each with its numbers as evidence."""
    from adteam.learning.ledger import scope_for

    out = []
    for c in comparison["checks"]:
        if c["metric"] not in ("ctr", "cvr", "cpm"):
            continue
        row = agg["platforms"][c["platform"]]
        n = row["impressions"] if c["metric"] != "cvr" else row["clicks"]
        if n < (5000 if c["metric"] != "cvr" else 100):
            continue
        name = PLATFORM_NAMES.get(c["platform"], c["platform"])
        v, s = c["real"], c["sim"]
        fmt = (lambda x: f"{x:.2%}") if c["metric"] != "cpm" else (lambda x: f"{x:,.2f} {product.budget.currency}")
        out.append({
            "statement": (f"On {name}, a {product.category} campaign measured {c['label'].lower()} of {fmt(v)} "
                          f"(the simulation expected {fmt(s['p10'])} to {fmt(s['p90'])})."),
            "scope": scope_for(product, c["platform"]),
            "evidence": [{"campaign_id": campaign_id, "kind": "real", "auto": True, "n": n,
                          "metrics": {c["metric"]: v, "sim_p10": s["p10"], "sim_p90": s["p90"]}}],
            "confidence": min(0.95, 0.5 + 0.45 * n / (n + 50000)),
        })
    for r in ranker:
        name = PLATFORM_NAMES.get(r["platform"], r["platform"])
        out.append({
            "statement": (f"On {name}, the AI ad ranking " + ("picked" if r["hit"] else "did not pick")
                          + f" the ad that really got the best click rate (one campaign, {r['ads']} ads compared)."),
            "scope": scope_for(product, r["platform"]),
            "evidence": [{"campaign_id": campaign_id, "kind": "real", "auto": True,
                          "metrics": {"hit": r["hit"], "ads": r["ads"]}}],
            "confidence": 0.3,
            "status": "validated" if r["hit"] else "refuted",
        })
    return out
