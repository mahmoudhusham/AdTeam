"""P7 GUI journey: Settings (team default, spending confirmation, keys, video, backup, diagnostics,
tracker), Help (tour, simulation page, user guide), photo drop in the wizard."""

from __future__ import annotations

import re

import httpx
import pytest
from playwright.sync_api import Page, expect

from tests.e2e.conftest import ROOT, TOKEN, shot

pytestmark = pytest.mark.e2e
T = 20_000
HDR = {"Authorization": f"Bearer {TOKEN}"}


def test_settings_page(page: Page, app_url: str, tmp_path):
    httpx.post(f"{app_url}/api/system/first-run-done", headers=HDR)
    page.set_viewport_size({"width": 1366, "height": 768})
    page.goto(f"{app_url}/settings?token={TOKEN}")
    expect(page.get_by_role("heading", name="Settings", exact=True)).to_be_visible(timeout=T)
    shot(page, "50_settings")

    # Team: switch the default to full17, check new campaigns use it, then back to lean11.
    page.get_by_test_id("settings-team-full17").click()
    expect(page.get_by_test_id("settings-team-full17")).to_have_attribute("aria-checked", "true", timeout=T)
    expect(page.get_by_test_id("settings-team-agents").locator("li")).to_have_count(17, timeout=T)
    c = httpx.post(f"{app_url}/api/campaigns", headers=HDR, json={"product": {"name": "x"}}).json()
    assert c["team_preset"] == "full17"
    httpx.delete(f"{app_url}/api/campaigns/{c['id']}", headers=HDR)
    page.get_by_test_id("settings-team-custom").click()
    expect(page.get_by_test_id("custom-team-dialog")).to_be_visible(timeout=T)
    shot(page, "51_settings_custom_team", full_page=False)
    page.get_by_test_id("custom-team-save").click()  # starts from the lean grouping: valid as is
    expect(page.get_by_test_id("settings-team-custom")).to_have_attribute("aria-checked", "true", timeout=T)
    page.get_by_test_id("settings-team-lean11").click()
    expect(page.get_by_test_id("settings-team-lean11")).to_have_attribute("aria-checked", "true", timeout=T)

    # Spending: raising the limit asks first, with the amount.
    page.get_by_test_id("settings-cap").fill("2")
    page.get_by_test_id("settings-cap-save").click()
    expect(page.get_by_test_id("settings-cap-confirm")).to_contain_text("$2.00")
    page.get_by_test_id("settings-cap-yes").click()
    page.wait_for_timeout(500)
    assert httpx.get(f"{app_url}/api/settings", headers=HDR).json()["max_spend_usd"] == 2
    page.get_by_test_id("settings-cap").fill("0")
    page.get_by_test_id("settings-cap-save").click()  # lowering doesn't ask
    page.wait_for_timeout(500)
    assert httpx.get(f"{app_url}/api/settings", headers=HDR).json()["max_spend_usd"] == 0

    # Keys: saved, never shown again.
    page.get_by_test_id("settings-key-FAL_KEY").fill("fal-e2e-key-123")
    page.get_by_test_id("settings-key-FAL_KEY-save").click()
    expect(page.get_by_test_id("settings-key-FAL_KEY-set")).to_be_visible(timeout=T)
    assert "fal-e2e-key" not in httpx.get(f"{app_url}/api/settings", headers=HDR).text
    httpx.put(f"{app_url}/api/settings/keys", headers=HDR, json={"FAL_KEY": ""})

    # Video: one shape off and on again.
    page.get_by_test_id("settings-format-16x9").uncheck()
    page.wait_for_timeout(500)
    assert "16:9" not in httpx.get(f"{app_url}/api/settings", headers=HDR).json()["video"]["formats"]
    page.get_by_test_id("settings-format-16x9").check()

    # Diagnostics: shown, no token inside.
    page.get_by_test_id("settings-diagnostics").click()
    expect(page.get_by_test_id("settings-diagnostics-text")).to_contain_text("AdTeam", timeout=T)
    assert TOKEN not in page.get_by_test_id("settings-diagnostics-text").inner_text()
    shot(page, "52_settings_diagnostics", full_page=False)
    page.keyboard.press("Escape")

    # Backup downloads a ZIP.
    with page.expect_download(timeout=60_000) as dl:
        page.get_by_test_id("settings-backup").click()
    out = tmp_path / "backup.zip"
    dl.value.save_as(out)
    assert out.read_bytes()[:2] == b"PK"

    # Restore asks first, then brings it back.
    page.get_by_test_id("settings-restore-file").set_input_files(str(out))
    expect(page.get_by_test_id("settings-restore-confirm")).to_be_visible(timeout=T)
    page.get_by_test_id("settings-restore-yes").click()
    expect(page.get_by_text(re.compile("Restored"))).to_be_visible(timeout=60_000)

    # Experiment tracker page.
    page.get_by_test_id("settings-open-tracker").click()
    expect(page.get_by_role("heading", name="Experiment tracker")).to_be_visible(timeout=T)
    shot(page, "53_tracker")


def test_help_page_tour_and_guide(page: Page, app_url: str):
    httpx.post(f"{app_url}/api/system/first-run-done", headers=HDR)
    page.set_viewport_size({"width": 1366, "height": 768})
    page.goto(f"{app_url}/help?token={TOKEN}")
    expect(page.get_by_test_id("help-simulation")).to_contain_text("how much should I trust it", timeout=T)
    expect(page.get_by_test_id("help-guide").locator("h2").first).to_be_visible(timeout=T)
    shot(page, "54_help")
    page.get_by_test_id("help-tour").click()
    for _ in range(6):
        page.get_by_test_id("tour-next").click()
    shot(page, "55_help_tour", full_page=False)
    page.get_by_test_id("tour-done").click()
    expect(page).to_have_url(re.compile(r"/learnings"), timeout=T)
    # "How sure is this?" points at the simulation page.
    page.goto(f"{app_url}/help#simulation")
    expect(page.get_by_test_id("help-simulation")).to_be_in_viewport(timeout=T)


def test_wizard_photo_drop(page: Page, app_url: str):
    httpx.post(f"{app_url}/api/system/first-run-done", headers=HDR)
    c = httpx.post(f"{app_url}/api/campaigns", headers=HDR, json={"product": {"name": "GlowBrew"}}).json()
    page.set_viewport_size({"width": 1366, "height": 768})
    page.goto(f"{app_url}/new/{c['id']}?token={TOKEN}")
    photo = next((ROOT / "docs" / "screenshots").glob("*.png"))
    page.get_by_test_id("photo-input").set_input_files(str(photo))
    expect(page.get_by_test_id("photo-count")).to_contain_text("1 photo", timeout=T)
    page.wait_for_timeout(2500)  # autosave
    imgs = httpx.get(f"{app_url}/api/campaigns/{c['id']}", headers=HDR).json()["product"]["assets"]["product_images"]
    assert len(imgs) == 1
