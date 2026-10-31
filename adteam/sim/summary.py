"""Plain-language wording for simulated numbers: 'likely X (could be Y-Z)'."""

from __future__ import annotations

from adteam.product import Product

LABELS = {
    "impressions": "ad views",
    "reach": "people reached",
    "clicks": "clicks",
    "conversions": "sales or sign-ups",
    "cpa": "cost per sale",
    "roas": "return on ad spend",
    "frequency": "times each person sees an ad",
}


def fmt_num(x: float, kind: str = "count", currency: str = "USD") -> str:
    if kind == "money":
        return f"{x:,.2f} {currency}" if x < 100 else f"{x:,.0f} {currency}"
    if kind == "ratio":
        return f"{x:.2f}x"
    if kind == "pct":
        return f"{x:.2%}"
    if x >= 1_000_000:
        return f"{x / 1_000_000:.1f}M"
    if x >= 10_000:
        return f"{x / 1000:.0f}K"
    if x >= 10:
        return f"{x:,.0f}"
    return f"{x:.1f}"


def likely(r: dict, kind: str = "count", currency: str = "USD") -> str:
    return (
        f"likely {fmt_num(r['p50'], kind, currency)} "
        f"(could be {fmt_num(r['p10'], kind, currency)}–{fmt_num(r['p90'], kind, currency)})"
    )


KINDS = {"cpa": "money", "spend": "money", "revenue": "money", "roas": "ratio", "ctr": "pct",
         "frequency": "ratio"}


def plain_summary(sim: dict, product: Product) -> str:
    if not sim:
        return "No simulation results."
    cur = product.budget.currency
    t = sim["total"]
    lines = ["SIMULATED RESULTS (estimates under stated assumptions, not a forecast):"]
    for k in ("reach", "impressions", "clicks", "conversions", "cpa", "roas"):
        if k in t:
            lines.append(f"- {LABELS.get(k, k).capitalize()}: {likely(t[k], KINDS.get(k, 'count'), cur)}")
    for plat, m in sim.get("channels", {}).items():
        lines.append(
            f"- {plat}: {likely(m['conversions'])} sales/sign-ups, spend {fmt_num(m['spend']['p50'], 'money', cur)}"
        )
    tops = sim.get("top_assumptions") or []
    if tops:
        lines.append("What moves the result most: " + "; ".join(a["label"] for a in tops))
    return "\n".join(lines)
