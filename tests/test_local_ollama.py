"""Real-model smoke test against local Ollama. Run with: uv run pytest -m local"""

import pytest

from adteam.agents.schemas import Brief
from adteam.config import TierModel
from adteam.llm import structured_call
from adteam.llm.base import LangChainLLM

pytestmark = pytest.mark.local


def test_local_model_returns_valid_brief(settings, glowbrew):
    tm = TierModel(provider="ollama", model=settings.preset_obj("speed").worker_model)
    llm = LangChainLLM(tm, settings, num_ctx=4096)
    tokens = []
    brief = structured_call(
        llm, Brief, system="You are an account director at a marketing agency.",
        user=f"Write a short campaign brief.\n\n{glowbrew.digest()}", agent="account_director",
        on_token=tokens.append,
    )
    assert brief.kpis and brief.objective
    assert tokens, "expected streamed tokens"
