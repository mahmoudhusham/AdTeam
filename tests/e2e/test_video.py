"""P6 GUI journey: the video plays in the Ads tab, formats switch, make-again, add a photo,
and the cloud "final version" card shows the cost and stays blocked at a $0 spending limit."""

from __future__ import annotations

import io

import httpx
import pytest
from PIL import Image
from playwright.sync_api import Page, expect

from tests.e2e.conftest import TOKEN, shot
from tests.e2e.test_learning import HDR, _done_campaign, _wait

pytestmark = pytest.mark.e2e
T = 20_000


def _png() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (300, 400), (180, 90, 40)).save(buf, "PNG")
    return buf.getvalue()


def test_video_in_ads_tab(page: Page, app_url: str):
    page.set_viewport_size({"width": 1366, "height": 768})
    c = _done_campaign(app_url)
    httpx.post(f"{app_url}/api/system/first-run-done", headers=HDR)
    page.goto(f"{app_url}/campaign/{c['id']}/ads?token={TOKEN}")

    panel = page.get_by_test_id("video-panel")
    expect(panel).to_be_visible(timeout=T)
    player = page.get_by_test_id("video-player")
    page.wait_for_function(
        "document.querySelector('[data-testid=video-player]')?.readyState >= 1", timeout=T)
    dur = player.evaluate("v => v.duration")
    assert 15 <= dur <= 30.5
    assert player.evaluate("v => v.textTracks.length") == 1
    panel.scroll_into_view_if_needed()
    shot(page, "40_video_player", full_page=False)

    page.get_by_test_id("video-format-16x9").click()
    page.wait_for_function(
        "(() => { const v = document.querySelector('[data-testid=video-player]');"
        " return v && v.readyState >= 1 && v.videoWidth > v.videoHeight; })()", timeout=T)
    expect(page.get_by_test_id("video-addons")).to_be_visible()  # voice + sketch not installed here
    expect(page.get_by_test_id("video-sketches")).to_be_disabled()

    page.get_by_test_id("video-photo-input").set_input_files(
        {"name": "product.png", "mimeType": "image/png", "buffer": _png()})
    expect(panel).to_contain_text("1 photo added", timeout=T)
    page.get_by_test_id("video-make-again").click()
    _wait(f"{app_url}/api/campaigns/{c['id']}/artifacts",
          lambda a: set((a.get("video") or {}).get("visuals") or []) == {"photo"}, timeout=180)
    expect(page.get_by_test_id("video-make-again")).to_be_enabled(timeout=T)

    page.get_by_test_id("video-final").click()
    dlg = page.get_by_test_id("video-final-dialog")
    expect(page.get_by_test_id("video-final-cost")).to_contain_text("$", timeout=T)
    expect(page.get_by_test_id("video-final-blocked")).to_contain_text("$0")
    expect(page.get_by_test_id("video-final-confirm")).to_be_disabled()
    shot(page, "41_video_final_card", full_page=False)
    dlg.get_by_role("button", name="Cancel").click()
