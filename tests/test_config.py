import json

import pytest

from adteam.config import TierModel, get_settings, save_user_settings, user_settings_file
from adteam.llm import make_llm
from adteam.llm.base import SpendCapError


def test_env_overrides_one_key_of_saved_block(monkeypatch):
    s = get_settings()
    f = user_settings_file(s.app_data_dir)
    f.write_text(json.dumps({"strategic": {"provider": "ollama", "model": "qwen3.5:4b"},
                             "preset": "quality"}))
    monkeypatch.setenv("ADTEAM_STRATEGIC__PROVIDER", "fake")
    get_settings.cache_clear()
    s = get_settings()
    assert s.strategic.provider == "fake"  # env wins
    assert s.strategic.model == "qwen3.5:4b"  # rest of the saved block kept
    assert s.preset == "quality"


def test_corrupt_settings_file_is_ignored():
    s = get_settings()
    user_settings_file(s.app_data_dir).write_text("{not json")
    get_settings.cache_clear()
    assert get_settings().preset == "balanced"


def test_save_user_settings_roundtrip():
    assert save_user_settings({"preset": "speed"}).preset == "speed"


def test_paid_provider_refused_when_cap_is_zero():
    s = get_settings().model_copy(update={"strategic": TierModel(provider="anthropic", model="x")})
    with pytest.raises(SpendCapError, match="spending cap"):
        make_llm(s, "strategic")


def test_custom_team_starts_from_default():
    from adteam.agents.factory import load_team

    assert len(load_team(preset="custom").agents) == 11
