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
    lines += [f"- {x}" for x in v2_lines(sim, cur)]
    tops = sim.get("top_assumptions") or []
    if tops:
        lines.append("What moves the result most: " + "; ".join(a["label"] for a in tops))
    return "\n".join(lines)


def v2_lines(sim: dict, cur: str = "USD") -> list[str]:
    """Plain-language bullets for the P4 parts of a simulation (optimization, earned reach, creative)."""
    out: list[str] = []
    opt = sim.get("optimization") or {}
    if opt.get("applied"):
        d, mv = opt["decision"], opt["decision"].get("move")
        what = []
        if mv:
            what.append(f"move about {fmt_num(mv['amount'], 'money', cur)} from {mv['from']} to {mv['to']}")
        if d.get("rotate"):
            what.append("show the best-ranked ad more on " + ", ".join(d["rotate"]))
        w, wo = opt["with"]["conversions"], opt["without"]["conversions"]
        out.append(
            f"Mid-flight check on day {opt['day']}: {' and '.join(what)}. Sales or sign-ups: "
            f"{likely(w)} with the change vs {likely(wo)} without (better in {opt['better_in']:.0%} of the "
            "simulated launches)."
        )
    elif opt.get("reason"):
        out.append(f"Mid-flight check: {opt['reason']}")
    er = sim.get("earned") or {}
    if er.get("creators"):
        c = er["creators"]
        out.append(
            f"Creators ({c['count']}, fees about {fmt_num(c['fees'], 'money', cur)}, not in the ad budget): "
            f"{likely(c['reach'])} people reached, {likely(c['conversions'])} sales via their codes."
        )
    if er.get("organic"):
        o = er["organic"]
        out.append(
            f"Organic and press: {likely(o['reach'])} people reached; a small chance "
            f"({o['breakout_chance']:.1%}) of a breakout that reaches far more."
        )
    ai = sim.get("all_in") or {}
    if ai.get("conversions"):
        out.append(f"All together (ads + creators + organic): {likely(ai['conversions'])} sales or sign-ups"
                   + (f", cost per sale {likely(ai['cpa'], 'money', cur)}." if ai.get("cpa") else "."))
    cr = sim.get("creative") or {}
    pn = cr.get("panel")
    if pn:
        out.append(f"Simulated audience panel: average purchase intent {pn['mean_intent']:.1f} out of 5 "
                   f"(changes the sale rate by x{pn['cvr_mult']:.2f}).")
        for x in pn.get("objections", [])[:2]:
            out.append(f"Objection from a simulated {x['segment']} persona: \"{x['reaction']}\"")
    if (cr.get("validation") or {}).get("plain"):
        out.append(cr["validation"]["plain"])
    return out
