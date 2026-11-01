"""The final report (§11): report.md, a self-contained report.html, chart PNGs, and report.pdf.

PDF approach (§9.2.6): print the HTML with **headless Microsoft Edge** (`--print-to-pdf`).
Edge ships with every Windows 10/11 install, works offline and needs no extra system
dependencies, and it renders exactly the HTML the user sees. Chrome/Chromium are used if Edge
is missing (e.g. Linux CI). WeasyPrint is avoided (GTK on Windows).
"""

from __future__ import annotations

import base64
import html
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from adteam.outputs import _w
from adteam.report.markdown import build_report
from adteam.sim.summary import KINDS, LABELS, fmt_num, v2_lines


class _Skip(Exception):
    pass


def report_step(ctx, state) -> dict:
    a = state["artifacts"]
    d = ctx.campaign_dir
    _w(d / "report.md", build_report(ctx, a))
    charts = make_charts(d, a.get("simulation") or {}, ctx.product.budget.currency)
    (d / "report.html").write_text(build_html(ctx.product, a, charts), encoding="utf-8")
    pdf = None
    try:
        pdf = html_to_pdf(d / "report.html", d / "report.pdf")
    except Exception as e:  # noqa: BLE001 - the PDF can be made later from the Export tab
        ctx.say("report", "done", f"The PDF will be made when you export ({e}).")
    run_id = None
    try:
        from adteam.experiments import log_campaign

        if ctx.backend == "fake":  # demos and tests: skip (MLflow's first-use setup takes ~30 s)
            raise _Skip

        run_id = log_campaign(ctx.settings.app_data_dir, d, ctx.product, a, preset=ctx.preset,
                              team=ctx.team.preset, mode=ctx.mode,
                              llm_name=ctx.backend or "")
    except _Skip:
        pass
    except Exception as e:  # noqa: BLE001 - the experiment log is a bonus, never a blocker
        ctx.say("report", "done", f"The experiment log was skipped ({type(e).__name__}).")
    return {"report": {"mlflow_run": run_id, "md": "report.md", "html": "report.html",
                       "pdf": "report.pdf" if pdf else None, "charts": [c.name for c in charts]}}


# --- charts ------------------------------------------------------------------------


def make_charts(d: Path, sim: dict, currency: str) -> list[Path]:
    if not sim:
        return []
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    out = d / "simulation"
    out.mkdir(parents=True, exist_ok=True)
    teal, soft = "#0f766e", "#99d5cf"
    paths = []

    s = sim["daily"]["cumulative_conversions"]
    days = sim["daily"]["day"]
    fig, ax = plt.subplots(figsize=(7, 3.2), dpi=130)
    ax.fill_between(days, s["p10"], s["p90"], color=soft, alpha=0.7, label="Could be (P10–P90)")
    ax.plot(days, s["p50"], color=teal, lw=2, label="Likely (P50)")
    ax.set_xlabel("Day of the campaign")
    ax.set_ylabel("Sales or sign-ups so far")
    ax.set_title("Simulated sales or sign-ups over time (SIMULATED)", fontsize=10)
    ax.legend(frameon=False, fontsize=8)
    ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    p = out / "fan_chart.png"
    fig.savefig(p)
    plt.close(fig)
    paths.append(p)

    ch = sim.get("channels") or {}
    if ch:
        names = list(ch)
        mid = [ch[n]["conversions"]["p50"] for n in names]
        lo = [m - ch[n]["conversions"]["p10"] for n, m in zip(names, mid, strict=False)]
        hi = [ch[n]["conversions"]["p90"] - m for n, m in zip(names, mid, strict=False)]
        fig, ax = plt.subplots(figsize=(7, 2.8), dpi=130)
        ax.barh(names, mid, xerr=[lo, hi], color=teal, ecolor="#555", capsize=4)
        ax.set_xlabel("Sales or sign-ups (likely, with range)")
        ax.set_title("By channel (SIMULATED)", fontsize=10)
        ax.spines[["top", "right"]].set_visible(False)
        fig.tight_layout()
        p = out / "channels.png"
        fig.savefig(p)
        plt.close(fig)
        paths.append(p)

    sens = sim.get("sensitivity") or []
    if sens:
        sens = sens[::-1]
        base = sens[0]["base"]
        fig, ax = plt.subplots(figsize=(7, 2.8), dpi=130)
        for i, r in enumerate(sens):
            lo, hi = sorted((r["low"], r["high"]))
            ax.barh(i, hi - lo, left=lo, color=teal if r["high"] >= r["low"] else "#b45309")
        ax.axvline(base, color="#333", lw=1)
        ax.set_yticks(range(len(sens)), [r["driver"].upper() if len(r["driver"]) <= 3 else r["driver"] for r in sens])
        ax.set_xlabel("Sales or sign-ups when each assumption is low vs high")
        ax.set_title("What moves the result most (SIMULATED)", fontsize=10)
        ax.spines[["top", "right"]].set_visible(False)
        fig.tight_layout()
        p = out / "sensitivity.png"
        fig.savefig(p)
        plt.close(fig)
        paths.append(p)
    return paths


# --- HTML --------------------------------------------------------------------------------

CSS = """
body{font-family:"Segoe UI",system-ui,sans-serif;color:#1c2526;margin:0;background:#fff;line-height:1.5}
main{max-width:860px;margin:0 auto;padding:32px 28px}
h1{font-size:26px;margin:0 0 4px} h2{font-size:18px;margin:28px 0 8px;color:#0f4f4a;border-bottom:1px solid #dfe5e4;padding-bottom:4px}
h3{font-size:15px;margin:14px 0 4px}
.badge{display:inline-block;background:#fdf3e1;color:#8a4b05;border:1px solid #f0d3a2;border-radius:6px;padding:2px 8px;font-size:11px;font-weight:700;letter-spacing:.04em}
.lead{font-size:18px;font-weight:600;margin:10px 0}
table{border-collapse:collapse;width:100%;font-size:13px;margin:6px 0}
th,td{border:1px solid #dfe5e4;padding:6px 8px;text-align:left;vertical-align:top}
th{background:#f3f6f5}
.card{border:1px solid #dfe5e4;border-radius:10px;padding:12px 14px;margin:8px 0;page-break-inside:avoid}
.muted{color:#5b6766;font-size:12px}
img{max-width:100%}
.ad{display:inline-block;width:240px;vertical-align:top;margin:0 10px 10px 0;border:3px solid #c9d2d1;border-radius:18px;padding:10px;font-size:12px}
.ad b{display:block;margin-bottom:4px}
footer{margin-top:32px;font-size:11px;color:#5b6766}
@media print{main{padding:0} h2{page-break-after:avoid}}
"""


def e(x) -> str:
    return html.escape(str(x or ""))


def _ul(items) -> str:
    return "<ul>" + "".join(f"<li>{e(i)}</li>" for i in items or []) + "</ul>" if items else "<p class=muted>None.</p>"


def _img(p: Path) -> str:
    return f'<img alt="{e(p.stem)}" src="data:image/png;base64,{base64.b64encode(p.read_bytes()).decode()}">'


def _video_html(v: dict) -> str:
    from html import escape as e

    if v.get("status") != "rendered":
        return f"<p class=muted>Video: {e(v.get('error') or 'not made yet')}</p>"
    voice = {"kokoro": "local voiceover", "piper": "local voiceover (Piper)", "cloud": "cloud voiceover (paid)", "captions_only_language": "captions only (no local voice for this language)",
             "captions_only_no_voice": "captions only (voice add-on not installed)"}.get(v.get("voice_mode"), "")
    tag = " · SKETCH, NOT FINAL" if v.get("sketch") else ""
    files = ", ".join(x["path"] for x in v.get("videos", []))
    return f"<p>Video: {v.get('duration_s', 0):.0f} s, {voice}{tag}. Files: {e(files)}</p>"


def build_html(product, a: dict, charts: list[Path]) -> str:
    cur = product.budget.currency
    sim = a.get("simulation") or {}
    t = sim.get("total") or {}
    s = a.get("strategy") or {}
    an = a.get("analysis") or {}
    b = a.get("brief") or {}
    parts = [f"<h1>{e(product.name)}: campaign report</h1>",
             '<p><span class="badge">SIMULATED</span> <span class=muted>Every number in this report '
             "is an estimate under stated assumptions, not a forecast.</span></p>",
             f'<p class="lead">{e(an.get("headline"))}</p>']

    rows = "".join(
        f"<tr><td>{e(LABELS.get(k, k).capitalize())}</td><td>{e(fmt_num(t[k]['p10'], KINDS.get(k, 'count'), cur))}</td>"
        f"<td><b>{e(fmt_num(t[k]['p50'], KINDS.get(k, 'count'), cur))}</b></td><td>{e(fmt_num(t[k]['p90'], KINDS.get(k, 'count'), cur))}</td></tr>"
        for k in ("reach", "impressions", "frequency", "clicks", "conversions", "cpa", "roas") if k in t)
    if rows:
        parts.append("<h2>Likely results <span class=badge>SIMULATED</span></h2>"
                     "<table><tr><th>Measure</th><th>Low (P10)</th><th>Likely (P50)</th><th>High (P90)</th></tr>"
                     + rows + "</table>")
        parts += [_img(p) for p in charts]
        extra = v2_lines(sim, cur)
        if extra:
            parts.append("<h3>Creators, press, mid-flight changes and how sure we are</h3>"
                         + _ul(extra))
        tops = sim.get("top_assumptions") or []
        if tops:
            parts.append("<h3>The three assumptions that move the result most</h3><ol>" + "".join(
                f"<li><b>{e(x['label'])}</b>: low ≈ {e(fmt_num(x['low']))}, high ≈ {e(fmt_num(x['high']))} sales or sign-ups</li>"
                for x in tops) + "</ol>")
        parts.append("<p class=muted>Fixed assumptions: " + e(" ".join((sim.get("meta") or {}).get("assumptions_fixed", []))) + "</p>")

    parts.append("<h2>Brief (Account Director)</h2>"
                 f"<p><b>Objective:</b> {e(b.get('objective'))}<br><b>Audience:</b> {e(b.get('audience_summary'))}"
                 f"<br><b>Key message:</b> {e(b.get('key_message'))}</p>"
                 + ("<h3>Assumptions we made</h3>" + _ul(b.get("assumptions")) if b.get("assumptions") else ""))
    r = a.get("research") or {}
    m = a.get("messaging") or {}
    parts.append("<h2>Research and messaging (Planner)</h2>"
                 f"<p>{e(r.get('market_summary'))}</p><h3>Segments</h3>"
                 + _ul([f"{x['name']}: {x['description']}" for x in r.get("segments", [])])
                 + f"<p><b>Positioning:</b> {e(m.get('positioning'))}</p><h3>Value propositions</h3>" + _ul(m.get("value_props"))
                 + "<h3>Proof points</h3>" + _ul([f"{p['claim']} ({p['source']})" for p in m.get("proof_points", [])])
                 + f"<p class=muted>{e(r.get('sources_note'))}</p>")
    crit = (a.get("reviews") or {}).get("strategy") or []
    parts.append("<h2>Strategy (Strategist, reviewed by the Critic)</h2>"
                 f"<p><b>Insight:</b> {e(s.get('insight'))}<br><b>Creative platform:</b> {e(s.get('creative_platform'))}"
                 f"<br><b>Target segment:</b> {e(s.get('target_segment'))}</p>"
                 + "<table><tr><th>Bucket</th><th>Share</th><th>What</th></tr>" + "".join(
                     f"<tr><td>{e(x['bucket'])}</td><td>{x['share']:.0%}</td><td>{e(x['what'])}</td></tr>"
                     for x in s.get("budget_logic", [])) + "</table>"
                 + (f"<p class=muted>Critic: {e(crit[-1].get('summary'))} ({len(crit)} review round(s))</p>" if crit else ""))
    c = a.get("concepts") or {}
    notes = {n["concept_index"]: n for n in c.get("critic_notes", [])}
    parts.append("<h2>Creative concepts (Creative Director + Critic)</h2>" + "".join(
        f"<div class=card><h3>{'✅ ' if i == c.get('chosen_index') else ''}{e(k['title'])}</h3><p>{e(k['idea'])}</p>"
        f"<p class=muted>Key visual: {e(k['key_visual'])} · Headline: “{e(k['sample_headline'])}”</p>"
        + (f"<p class=muted>Critic ({notes[i]['score']}/5): {e(notes[i]['strengths'])} Concerns: {e(notes[i]['concerns'])}</p>" if i in notes else "")
        + "</div>" for i, k in enumerate(c.get("concepts", []))))
    ads = "".join(
        f"<div class=ad><span class=muted>{e(plat)} · Sponsored</span><b>{e(v['hook'])}</b>{e(v['headline'])}<br>{e(v['primary_text'])}<br><i>[{e(v['cta'])}]</i></div>"
        for plat, pc in (a.get("copy") or {}).items() for v in pc.get("variants", []))
    le = a.get("landing_email") or {}
    parts.append("<h2>Ads and content (Copywriter)</h2><p class=muted>Generic previews; not the platforms' real interfaces.</p>" + ads
                 + (f"<h3>Landing page</h3><p><b>{e(le.get('landing_headline'))}</b><br>{e(le.get('landing_subhead'))}</p>{_ul(le.get('landing_bullets'))}"
                    f"<h3>Email</h3><p><b>{e(le.get('email_subject'))}</b><br>{e(le.get('email_body')).replace(chr(10), '<br>')}</p>" if le else ""))
    sc = (a.get("social_calendar") or {}).get("posts", [])
    if sc:
        parts.append("<h2>Social calendar (Social media)</h2><table><tr><th>Day</th><th>Platform</th><th>Idea</th><th>Caption</th></tr>"
                     + "".join(f"<tr><td>{p['day']}</td><td>{e(p['platform'])}</td><td>{e(p['idea'])}</td><td>{e(p['caption'])}</td></tr>" for p in sc)
                     + "</table>")
    sb = a.get("storyboard") or {}
    if sb:
        parts.append(f"<h2>Storyboard (Art Director)</h2><p><b>{e(sb.get('title'))}</b> · {e(sb.get('visual_system'))}</p>"
                     "<table><tr><th>#</th><th>Visual</th><th>Voiceover</th><th>On screen</th><th>Seconds</th></tr>"
                     + "".join(f"<tr><td>{i + 1}</td><td>{e(x['visual'])}</td><td>{e(x['voiceover'])}</td><td>{e(x['on_screen_text'])}</td><td>{x['duration_s']:g}</td></tr>"
                               for i, x in enumerate(sb.get("scenes", []))) + "</table>"
                     + f"<p class=muted>End card: {e(sb.get('end_card'))}.</p>" + _video_html(a.get("video") or {}))
    mp = a.get("media_plan") or {}
    parts.append("<h2>Media plan (Media Planner)</h2><table><tr><th>Platform</th><th>Placement</th><th>Share</th><th>Budget</th><th>Freq. cap</th><th>Why</th></tr>"
                 + "".join(f"<tr><td>{e(x['platform'])}</td><td>{e(x['placement'])}</td><td>{x['budget_share']:.0%}</td>"
                           f"<td>{e(fmt_num(product.budget.amount * x['budget_share'], 'money', cur))}</td><td>{x['frequency_cap_per_week']}/wk</td><td>{e(x['reason'])}</td></tr>"
                           for x in mp.get("lines", [])) + "</table>" + f"<p>{e(mp.get('flighting'))}</p>")
    ps = (a.get("partners") or {}).get("partners", [])
    if ps:
        parts.append("<h2>Partners and influencers (Partnerships)</h2><p class=muted>Archetypes or UNVERIFIED names. Outreach messages are drafts and are never sent.</p>"
                     + "".join(f"<div class=card><b>{e(p['name'])}</b> · {e(p['tier'])} · {e(p['fee_range'])}<br>{e(p['fit_reason'])}"
                               f"<p class=muted>Vetting: {e('; '.join(p.get('vetting', [])))}</p></div>" for p in ps))
    kit = a.get("pr_kit") or {}
    if kit:
        parts.append(f"<h2>PR (PR lead)</h2><p><b>Angle:</b> {e(kit.get('story_angle'))}</p><h3>{e(kit.get('headline'))}</h3>"
                     f"<p>{e(kit.get('press_release')).replace(chr(10), '<br>')}</p>")
    tr = a.get("tracking") or {}
    if tr:
        parts.append(f"<h2>Tracking (Marketing ops)</h2><p>Campaign name <code>{e(tr.get('campaign_name'))}</code>; "
                     f"{tr.get('rows', 0)} tracked links in tracking_plan.csv, plus a results import template.</p>")
    comp = a.get("compliance") or {}
    if comp:
        parts.append("<h2>Compliance</h2><table><tr><th>Result</th><th>Check</th><th>Detail</th></tr>" + "".join(
            f"<tr><td>{e({'pass': 'Pass', 'warn': 'Check', 'block': 'Blocked'}.get(x['status'], x['status']))}</td><td>{e(x['check'])}</td><td>{e(x['detail'])}</td></tr>"
            for x in comp.get("checks", [])) + "</table>")
    parts.append("<h2>Analysis (Analyst)</h2><h3>What should work</h3>" + _ul(an.get("what_works"))
                 + "<h3>Risks</h3>" + _ul(an.get("risks")) + "<h3>Next steps</h3>" + _ul(an.get("next_steps")))
    lr = a.get("learnings") or {}
    from adteam.outputs import _learning_lines

    parts.append("<h2>Learnings (Retrospective)</h2><h3>Applied</h3>" + _ul(_learning_lines(lr.get("applied") or []))
                 + "<h3>Considered and not used</h3>" + _ul(_learning_lines(lr.get("rejected") or []))
                 + "<h3>New hypotheses (not validated: simulations never prove anything)</h3>"
                 + _ul([h["statement"] for h in lr.get("hypotheses", [])]))
    rats = [("Account Director", b), ("Planner", r), ("Strategist", s), ("Creative Director", c),
            ("Copywriter", (next(iter((a.get('copy') or {}).values()), {}))), ("Art Director", sb),
            ("Media Planner", mp), ("Partnerships", a.get("partners") or {}), ("PR", kit),
            ("Compliance", (comp.get("review") or {})), ("Analyst", an)]
    parts.append("<h2>Why the team made these choices</h2>" + "".join(
        f"<p><b>{e(who)}.</b> {e(x.get('rationale'))}</p>" for who, x in rats if x and x.get("rationale")))
    parts.append(f"<footer>SIMULATED. Made by AdTeam on this computer. {e((sim.get('meta') or {}).get('draws', 0))} "
                 "simulated launches from public benchmark ranges; import real results to calibrate.</footer>")
    return (f"<!doctype html><html lang=en><head><meta charset=utf-8><title>{e(product.name)} campaign report</title>"
            f"<style>{CSS}</style></head><body><main>{''.join(parts)}</main></body></html>")


# --- PDF ---------------------------------------------------------------------------------


def find_browser() -> str | None:
    cands = []
    if sys.platform == "win32":
        for base in (os.environ.get("PROGRAMFILES(X86)"), os.environ.get("PROGRAMFILES"), os.environ.get("LOCALAPPDATA")):
            if base:
                cands.append(Path(base) / "Microsoft" / "Edge" / "Application" / "msedge.exe")
                cands.append(Path(base) / "Google" / "Chrome" / "Application" / "chrome.exe")
    for c in cands:
        if c.exists():
            return str(c)
    for name in ("msedge", "microsoft-edge", "google-chrome", "chromium", "chromium-browser", "chrome"):
        p = shutil.which(name)
        if p:
            return p
    return None


class PdfError(RuntimeError):
    pass


def html_to_pdf(src: Path, dest: Path, timeout: int = 90) -> Path:
    dest = dest.resolve()
    exe = find_browser()
    if not exe:
        raise PdfError("Microsoft Edge wasn't found, so the PDF couldn't be made. The HTML report is still available.")
    with tempfile.TemporaryDirectory(prefix="adteam-pdf-") as profile:
        cmd = [exe, "--headless=new", "--disable-gpu", "--no-first-run", "--no-pdf-header-footer",
               f"--user-data-dir={profile}", f"--print-to-pdf={dest}", src.resolve().as_uri()]
        flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0  # type: ignore[attr-defined]
        try:
            subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=timeout,
                           creationflags=flags, check=False)
        except (subprocess.TimeoutExpired, OSError) as e:
            raise PdfError("Making the PDF took too long. Try again in a moment; the HTML report "
                           "is still available.") from e
    if not dest.exists() or dest.stat().st_size < 1000:
        raise PdfError("The PDF couldn't be made. The HTML report is still available.")
    return dest

