from __future__ import annotations

import uuid
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
EXAMPLES = ROOT / "examples"


@pytest.fixture(autouse=True)
def isolated_dirs(tmp_path, monkeypatch):
    """Every test gets its own app-data and campaigns folder."""
    monkeypatch.setenv("ADTEAM_APP_DATA_DIR", str(tmp_path / "appdata"))
    monkeypatch.setenv("ADTEAM_CAMPAIGNS_DIR", str(tmp_path / "campaigns"))
    monkeypatch.delenv("ADTEAM_FAKE_DELAY", raising=False)
    monkeypatch.setenv("ADTEAM_VIDEO__QUALITY", "preview")  # tiny videos keep the suite fast
    monkeypatch.setenv("ADTEAM_NOTIFICATIONS", "false")  # never pop real Windows toasts from tests
    monkeypatch.setenv("ADTEAM_OLLAMA_INSTALLER_LAUNCH", "false")
    from adteam.config import get_settings

    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


@pytest.fixture
def settings():
    from adteam.config import get_settings

    return get_settings()


@pytest.fixture
def glowbrew():
    from adteam.product import load_product

    return load_product(EXAMPLES / "glowbrew.yaml")


@pytest.fixture
def make_ctx(settings, tmp_path):
    from adteam.agents.factory import load_team
    from adteam.runtime import RunContext

    def _make(product, *, team=None, mode="autopilot", preset="speed", events=None):
        d = tmp_path / "campaigns" / uuid.uuid4().hex[:6]
        d.mkdir(parents=True)
        return RunContext(
            settings=settings,
            team=load_team(preset=team),
            product=product,
            campaign_dir=d,
            preset=preset,
            backend="fake",
            mode=mode,
            emit=(events.append if events is not None else (lambda e: None)),
        )

    return _make
