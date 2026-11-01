"""The P2 GUI journey, entirely in the browser, with the fake LLM and a mock Ollama."""

from __future__ import annotations

import re

import pytest
from playwright.sync_api import Page, expect

from tests.e2e.conftest import TOKEN, shot

pytestmark = pytest.mark.e2e
T = 20_000  # ms


def test_full_journey(page: Page, app_url: str):
    page.set_viewport_size({"width": 1366, "height": 768})
    page.goto(f"{app_url}/?token={TOKEN}")

    # --- first-run setup (Ollama mocked) ---
    expect(page).to_have_url(re.compile(r"/setup"), timeout=T)
    shot(page, "01_setup_welcome")
    page.get_by_test_id("setup-next").click()
    page.get_by_test_id("setup-preset-speed").click()
    shot(page, "02_setup_hardware")
    page.get_by_test_id("setup-next").click()
    expect(page.get_by_text(re.compile("running", re.I)).first).to_be_visible(timeout=T)
    shot(page, "03_setup_engine")
    page.get_by_test_id("setup-next").click()
    page.get_by_test_id("setup-download-nomic-embed-text").click()
    expect(page.get_by_test_id("setup-models-ok")).to_be_visible(timeout=T)
    shot(page, "04_setup_models")
    page.get_by_test_id("setup-next").click()
    expect(page.get_by_test_id("addon-voice-get")).to_be_visible(timeout=T)  # voice check (add-on not installed here)
    shot(page, "04a_setup_voice")
    page.get_by_test_id("setup-next").click()
    expect(page.get_by_test_id("setup-key-FAL_KEY")).to_be_visible(timeout=T)
    shot(page, "04a_setup_keys")
    page.get_by_test_id("setup-next").click()
    shot(page, "04b_setup_done")
    page.get_by_test_id("setup-finish").click()  # "Start my first campaign" opens the wizard

    # --- home (empty), then a new campaign ---
    expect(page.get_by_test_id("field-name")).to_be_visible(timeout=T)
    page.goto(f"{app_url}/")
    expect(page.get_by_test_id("new-campaign")).to_be_visible(timeout=T)
    expect(page.get_by_test_id("engine-light").first).to_be_visible()
    shot(page, "05_home_empty")
    page.get_by_test_id("new-campaign").click()

    # --- wizard ---
    expect(page.get_by_test_id("field-name")).to_be_visible(timeout=T)
    page.get_by_test_id("field-name").fill("GlowBrew")
    page.get_by_test_id("field-one_liner").fill("Café-quality cold brew at home, no mess")
    page.get_by_test_id("field-category").fill("Kitchen & coffee equipment")
    page.get_by_test_id("help-write").click()
    page.get_by_test_id("help-write-notes").fill("glass cold brew maker, steel filter, 8 servings")
    page.get_by_test_id("help-write-submit").click()
    expect(page.get_by_test_id("field-description")).not_to_have_value("", timeout=T)
    expect(page.get_by_test_id("saved-indicator")).to_be_visible(timeout=T)
    shot(page, "06_wizard_product")
    page.get_by_test_id("wizard-next").click()

    page.get_by_test_id("field-country").fill("US")
    page.get_by_test_id("field-who_buys").fill("Iced-coffee lovers aged 25-44")
    shot(page, "07_wizard_audience")
    page.get_by_test_id("wizard-next").click()

    page.get_by_test_id("not-sure").click()
    page.get_by_test_id("goal-launch").click()
    page.get_by_test_id("field-budget").fill("8000")
    shot(page, "08_wizard_goal")
    page.get_by_test_id("wizard-next").click()

    page.get_by_test_id("field-brand_voice").fill("Warm, upbeat, a little witty")
    chips = page.get_by_test_id("chips-must_not_say").locator("input")
    chips.fill("best in the world")
    chips.press("Enter")
    shot(page, "09_wizard_brand")
    page.get_by_test_id("wizard-next").click()

    page.get_by_test_id("mode-guided").click()
    page.get_by_test_id("preset-speed").click()
    expect(page.get_by_test_id("estimate")).to_contain_text(re.compile(r"minute", re.I), timeout=T)
    shot(page, "10_wizard_review")
    page.get_by_test_id("wizard-start").click()

    # --- team at work + decisions ---
    expect(page.get_by_test_id("activity-feed")).to_be_visible(timeout=T)
    expect(page.locator("[data-testid^='agent-'][data-status]").nth(5)).to_be_visible(timeout=T)
    shot(page, "11_team_at_work")
    expect(page.get_by_test_id("brief-key_message")).to_be_visible(timeout=60_000)
    shot(page, "12_decision_brief")
    page.get_by_test_id("brief-key_message").fill("Cold brew, zero fuss.")
    page.get_by_test_id("approve-brief").click()

    expect(page.get_by_test_id("concept-card-1")).to_be_visible(timeout=60_000)
    shot(page, "13_decision_concept")
    # Ask for one more round (Speed allows one), then pick from the new concepts.
    first_title = page.get_by_test_id("concept-card-0").inner_text()
    page.get_by_test_id("another-round").click()
    page.get_by_test_id("another-round-feedback").fill("Bolder, please")
    page.get_by_test_id("another-round-submit").click()
    expect(page.get_by_test_id("no-rounds-left")).to_be_visible(timeout=60_000)
    assert page.get_by_test_id("concept-card-0").inner_text() == first_title  # fake team is deterministic
    page.get_by_test_id("pick-concept-1").click()

    # --- workspace ---
    expect(page.get_by_test_id("tab-overview")).to_be_visible(timeout=90_000)
    expect(page.get_by_test_id("sim-badge").first).to_be_visible(timeout=T)
    expect(page.get_by_test_id("kpi-conversions")).to_contain_text(re.compile(r"could be", re.I))
    shot(page, "14_workspace_overview")

    page.get_by_test_id("tab-strategy").click()
    for sec in ("brief-section", "research-section", "segments-section", "messaging-section",
                "strategy-section", "critic-rounds"):
        expect(page.get_by_test_id(sec)).to_be_visible(timeout=T)
    shot(page, "14b_workspace_strategy")

    page.get_by_test_id("tab-ads").click()
    first_ad = page.locator("figure[data-testid^='ad-']").first
    expect(first_ad).to_be_visible(timeout=T)
    tid = first_ad.get_attribute("data-testid") or ""
    plat, idx = tid.split("-")[1], tid.split("-")[-1]
    shot(page, "15_workspace_ads")
    page.get_by_test_id(f"edit-{plat}-{idx}").click()
    ad = page.get_by_test_id(f"ad-{plat}-{idx}")
    ad.locator("input, textarea").nth(1).fill("The ten-second upgrade")
    page.get_by_test_id(f"save-{plat}-{idx}").click()
    expect(ad).to_contain_text("The ten-second upgrade", timeout=T)
    page.get_by_test_id(f"undo-{plat}").click()
    expect(ad).not_to_contain_text("The ten-second upgrade", timeout=T)
    # approve, and ask for another version (runs in the background worker)
    page.get_by_test_id(f"approve-{plat}-{idx}").click()
    expect(page.get_by_test_id(f"approve-{plat}-{idx}")).to_have_attribute("aria-pressed", "true", timeout=T)
    before = page.locator(f"figure[data-testid^='ad-{plat}-']").count()
    page.get_by_test_id(f"another-version-{plat}").click()
    expect(page.locator(f"figure[data-testid^='ad-{plat}-']")).to_have_count(before + 1, timeout=60_000)
    expect(page.get_by_test_id("storyboard")).to_be_visible()
    expect(page.get_by_test_id("landing-email")).to_be_visible()

    page.get_by_test_id("tab-plan").click()
    expect(page.get_by_test_id("media-timeline")).to_be_visible(timeout=T)
    expect(page.get_by_test_id("social-calendar")).to_be_visible()
    expect(page.get_by_test_id("tracking-section")).to_be_visible()
    shot(page, "17_workspace_plan")

    page.get_by_test_id("tab-partners").click()
    expect(page.get_by_test_id("partner-0")).to_be_visible(timeout=T)
    expect(page.locator("main")).to_contain_text(re.compile("never sends", re.I))
    shot(page, "18_workspace_partners")

    page.get_by_test_id("tab-pr").click()
    expect(page.get_by_test_id("pr-release")).to_be_visible(timeout=T)
    shot(page, "19_workspace_pr")

    page.get_by_test_id("tab-results").click()
    expect(page.get_by_test_id("fan-chart")).to_be_visible(timeout=T)
    expect(page.get_by_test_id("sim-badge").first).to_be_visible()
    shot(page, "20_workspace_results")
    # what-if: moving a slider re-runs the estimate straight away
    before = page.get_by_test_id("results-kpi-conversions").inner_text()
    page.get_by_test_id("whatif-budget").fill(str(int(page.get_by_test_id("whatif-budget").get_attribute("max")) // 3 * 2))
    expect(page.get_by_test_id("whatif-active")).to_be_visible(timeout=5_000)
    expect(page.get_by_test_id("results-kpi-conversions")).not_to_have_text(before, timeout=5_000)
    expect(page.get_by_test_id("optimization")).to_be_visible()
    expect(page.get_by_test_id("ranker-validation")).to_contain_text(re.compile("ranker|headline", re.I))
    page.get_by_role("button", name=re.compile("Back to the plan", re.I)).click()

    page.get_by_test_id("tab-learnings").click()
    expect(page.get_by_test_id("learnings-hypotheses")).to_be_visible(timeout=T)
    shot(page, "20b_workspace_learnings")

    # export is blocked until every flagged compliance item is ticked
    page.get_by_test_id("tab-compliance").click()
    expect(page.locator("[data-testid^='compliance-item-']").first).to_be_visible(timeout=T)
    shot(page, "21_workspace_compliance")
    ticks = page.locator("[data-testid^='tick-']")
    n_ticks = ticks.count()
    assert n_ticks > 0, "the fake team makes one unsourced claim, so there is something to tick"
    if n_ticks:
        page.get_by_test_id("tab-export").click()
        expect(page.get_by_test_id("export-blocked")).to_be_visible(timeout=T)
        page.get_by_test_id("tab-compliance").click()
        for i in range(n_ticks):  # the box updates once the server has saved the tick
            ticks.nth(i).click()
            expect(ticks.nth(i)).to_be_checked(timeout=T)

    page.get_by_test_id("tab-export").click()
    expect(page.get_by_test_id("export-zip")).to_be_enabled(timeout=T)
    shot(page, "22_workspace_export")
    with page.expect_download(timeout=60_000) as dl:
        page.get_by_test_id("export-zip").click()
    assert dl.value.suggested_filename.endswith(".zip")
    from adteam.report.build import find_browser

    if find_browser():
        with page.expect_download(timeout=90_000) as dl:
            page.get_by_test_id("export-pdf").click()
        assert dl.value.suggested_filename.endswith(".pdf")

    page.get_by_role("link", name=re.compile("home", re.I)).first.click()
    expect(page.locator("[data-testid^='campaign-card-']").first).to_be_visible(timeout=T)
    shot(page, "16_home_with_campaign")


SCREENS = [
    ("home", "/"),
    ("glossary", "/glossary"),
    ("learnings_library", "/learnings"),
    ("compare", "/compare"),
    ("settings", "/settings"),
    ("help", "/help"),
    ("tracker", "/settings/tracker"),
]


@pytest.mark.parametrize("w,h", [(1366, 768), (1920, 1080)])
@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_screenshots_all_sizes(browser, app_url: str, w: int, h: int, scheme: str):
    """Capture every screen at both sizes, light and dark, for visual QA."""
    import httpx

    ctx = browser.new_context(viewport={"width": w, "height": h}, color_scheme=scheme)
    page = ctx.new_page()
    hdr = {"Authorization": f"Bearer {TOKEN}"}
    httpx.post(f"{app_url}/api/system/first-run-done", headers=hdr)
    demo = httpx.post(f"{app_url}/api/demo", headers=hdr, timeout=60).json()
    draft = httpx.post(f"{app_url}/api/campaigns", headers=hdr, json={"product": {"name": "Shiftly"}}).json()
    page.goto(f"{app_url}/?token={TOKEN}")
    screens = SCREENS + [
        ("setup", "/setup"),
        ("wizard", f"/new/{draft['id']}"),
        ("overview", f"/campaign/{demo['id']}/overview"),
        ("ads", f"/campaign/{demo['id']}/ads"),
        ("plan", f"/campaign/{demo['id']}/plan"),
        ("partners", f"/campaign/{demo['id']}/partners"),
        ("results", f"/campaign/{demo['id']}/results"),
        ("real_results", f"/campaign/{demo['id']}/real"),
        ("pr", f"/campaign/{demo['id']}/pr"),
        ("learnings", f"/campaign/{demo['id']}/learnings"),
        ("strategy", f"/campaign/{demo['id']}/strategy"),
        ("compliance", f"/campaign/{demo['id']}/compliance"),
        ("export", f"/campaign/{demo['id']}/export"),
    ]
    for name, path in screens:
        page.goto(f"{app_url}{path}")
        page.wait_for_load_state("networkidle")
        page.wait_for_timeout(400)
        assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 1"), \
            f"{name} scrolls horizontally at {w}x{h}"
        shot(page, f"all_{name}")
    ctx.close()
