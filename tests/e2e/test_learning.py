"""P5 GUI journey: add real results, calibration, learnings library, compare, blind A/B, team experiment."""

from __future__ import annotations

import csv
import io
import re
import time

import httpx
import pytest
from playwright.sync_api import Page, expect

from tests.e2e.conftest import TOKEN, shot

pytestmark = pytest.mark.e2e
T = 20_000
HDR = {"Authorization": f"Bearer {TOKEN}"}
PRODUCT = {
    "name": "Shiftly", "one_liner": "Shift scheduling in minutes", "description": "Scheduling for hourly teams.",
    "category": "B2B SaaS - workforce scheduling", "target_markets": [{"country": "GB", "cities": []}],
    "budget": {"amount": 4000, "currency": "USD"}, "flight": {"start": "2027-01-11", "end": "2027-02-09"},
    "brand_voice": "Clear and calm", "who_buys": "Café and clinic managers",
}


def _wait(url: str, check, timeout=240):
    end = time.time() + timeout
    while time.time() < end:
        r = httpx.get(url, headers=HDR, timeout=10).json()
        if check(r):
            return r
        time.sleep(1)
    raise AssertionError(f"timed out waiting on {url}")


def _done_campaign(app_url: str) -> dict:
    c = httpx.post(f"{app_url}/api/campaigns", headers=HDR, json={"product": PRODUCT}).json()
    httpx.post(f"{app_url}/api/campaigns/{c['id']}/start", headers=HDR,
               json={"mode": "autopilot", "preset": "speed", "backend": "fake"})
    _wait(f"{app_url}/api/campaigns/{c['id']}", lambda r: r["status"] == "done")
    return c


def _results_csv(app_url: str, cid: str) -> bytes:
    sim = httpx.get(f"{app_url}/api/campaigns/{cid}/artifacts", headers=HDR).json()["simulation"]
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["Day", "Network", "Amount spent", "Impressions", "Link clicks", "Purchases"])
    for plat, ch in sim["channels"].items():
        imp = 30000
        clicks = round(imp * ch["ctr"]["p50"] * 1.8)  # clearly better than the simulation expected
        w.writerow(["2027-01-11", plat, 120, imp, clicks, max(1, round(clicks * 0.05))])
    return buf.getvalue().encode()


def test_real_results_and_learnings(page: Page, app_url: str):
    page.set_viewport_size({"width": 1366, "height": 768})
    c = _done_campaign(app_url)
    httpx.post(f"{app_url}/api/system/first-run-done", headers=HDR)
    page.goto(f"{app_url}/campaign/{c['id']}/real?token={TOKEN}")

    # --- add real results: drop a file, check the matched columns, import ---
    expect(page.get_by_test_id("real-drop")).to_be_visible(timeout=T)
    page.get_by_test_id("real-file").set_input_files(
        {"name": "ads-export.csv", "mimeType": "text/csv", "buffer": _results_csv(app_url, c["id"])})
    expect(page.get_by_test_id("real-mapping")).to_be_visible(timeout=T)
    expect(page.get_by_test_id("map-spend")).to_have_value("Amount spent")
    expect(page.get_by_test_id("map-clicks")).to_have_value("Link clicks")
    expect(page.get_by_test_id("real-import")).to_be_enabled()
    shot(page, "30_real_mapping")
    page.get_by_test_id("map-spend").select_option("")  # a required column is missing: no import
    expect(page.get_by_test_id("real-import")).to_be_disabled()
    page.get_by_test_id("map-spend").select_option("Amount spent")
    page.get_by_test_id("real-import").click()

    # --- "How close was the simulation?" ---
    expect(page.get_by_test_id("calibration")).to_be_visible(timeout=T)
    expect(page.get_by_test_id("cal-plain")).to_contain_text(re.compile("real numbers landed inside", re.I))
    assert page.get_by_test_id("cal-row").count() >= 2
    expect(page.get_by_test_id("real-priors")).to_contain_text(re.compile(r"Was .*now", re.S))
    expect(page.get_by_test_id("real-learned")).to_contain_text(re.compile("Validated|Refuted"))
    shot(page, "31_real_results")
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 1")

    # --- a hypothesis can only be settled once real results exist; now it can ---
    page.get_by_test_id("hyp-contradicted").first.click()
    expect(page.get_by_test_id("real-hypotheses")).to_contain_text(re.compile("No open ideas"), timeout=T)

    # --- learnings library ---
    page.goto(f"{app_url}/learnings")
    expect(page.get_by_test_id("learning-card").first).to_be_visible(timeout=T)
    expect(page.get_by_test_id("priors-section")).to_contain_text(re.compile("Benchmark .* learned", re.S))
    shot(page, "32_learnings_library")
    page.get_by_test_id("filter-status").select_option("refuted")
    expect(page.get_by_test_id("learning-status").first).to_have_text("Refuted", timeout=T)
    page.get_by_test_id("filter-status").select_option("")
    # playbook suggestion: reject it (approving would edit the real playbooks and commit)
    expect(page.get_by_test_id("proposal-card").first).to_be_visible(timeout=T)
    page.get_by_test_id("proposal-card").first.locator("summary").click()
    expect(page.get_by_test_id("proposal-card").first.locator("pre")).to_contain_text("Learned rules")
    shot(page, "33_playbook_proposal")
    page.get_by_test_id("proposal-reject").first.click()
    expect(page.get_by_test_id("proposals-section")).to_contain_text(re.compile("Earlier suggestions"), timeout=T)
    # retire one
    n = page.get_by_test_id("learning-card").count()
    page.get_by_test_id("learning-retire").first.click()
    expect(page.get_by_test_id("learning-card")).to_have_count(n - 1, timeout=T)
    # Home counts the learnings
    page.goto(f"{app_url}/")
    expect(page.get_by_test_id("learnings-count")).not_to_have_text("0", timeout=T)
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 1")

    # a second campaign in the same category cites what was learned
    c2 = _done_campaign(app_url)
    page.goto(f"{app_url}/campaign/{c2['id']}/learnings")
    expect(page.get_by_test_id("learnings-applied")).to_be_visible(timeout=T)
    expect(page.get_by_test_id("applied-list").locator("li").first).to_be_visible()
    expect(page.get_by_test_id("rejected-list").locator("li").first).to_be_visible()
    shot(page, "34_learnings_applied")


def test_compare_blind_and_experiment(page: Page, app_url: str):
    page.set_viewport_size({"width": 1366, "height": 768})
    c1, c2 = _done_campaign(app_url), _done_campaign(app_url)
    httpx.post(f"{app_url}/api/system/first-run-done", headers=HDR)
    page.goto(f"{app_url}/compare?token={TOKEN}")

    # side by side
    expect(page.get_by_test_id("compare-picker")).to_be_visible(timeout=T)
    boxes = page.get_by_test_id("compare-check")
    assert boxes.count() >= 2
    boxes.nth(0).check()
    boxes.nth(1).check()
    expect(page.get_by_test_id("compare-grid")).to_be_visible(timeout=T)
    assert page.get_by_test_id("compare-grid").locator("article").count() == 2
    shot(page, "35_compare_side_by_side")
    assert c1["id"] != c2["id"]

    # start the team experiment on the test AI and wait for it
    page.get_by_test_id("compare-tab-experiment").click()
    r = httpx.post(f"{app_url}/api/experiments", headers=HDR, json={"preset": "speed", "repeats": 1, "backend": "fake"})
    assert r.status_code == 200, r.text
    eid = r.json()["id"]
    page.reload()
    page.get_by_test_id("compare-tab-experiment").click()
    expect(page.get_by_test_id("experiment-progress")).to_be_visible(timeout=T)
    _wait(f"{app_url}/api/experiments", lambda r: any(e["id"] == eid and e["finished"] for e in r["items"]), 420)
    page.reload()
    page.get_by_test_id("compare-tab-experiment").click()
    expect(page.get_by_test_id("experiment-reco")).to_contain_text(re.compile("Keep lean11"), timeout=T)
    expect(page.get_by_test_id("experiment-results")).to_contain_text("full17")
    shot(page, "36_team_experiment")
    # experiment runs stay off the Home list
    names = [x["name"] for x in httpx.get(f"{app_url}/api/campaigns", headers=HDR).json()]
    assert not any("experiment run" in n for n in names)

    # blind A/B: labels hidden until a choice is made
    page.get_by_test_id("compare-tab-blind").click()
    expect(page.get_by_test_id("blind")).to_be_visible(timeout=T)
    body = page.get_by_test_id("blind").inner_text()
    assert "lean11" not in body and "full17" not in body
    shot(page, "37_blind_ab")
    page.get_by_test_id("pick-a").click()
    expect(page.get_by_test_id("blind-reveal")).to_contain_text(re.compile("A was made by (lean11|full17)"), timeout=T)
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 1")
