import pytest

from adteam.agents.schemas import SCHEMAS, Brief
from adteam.llm import AgentOutputError, extract_json, structured_call
from adteam.llm.fake import FakeLLM
from adteam.llm.structured import schema_hint


def test_extract_json_tolerates_fences_and_chatter():
    assert extract_json('```json\n{"a": 1}\n```') == {"a": 1}
    assert extract_json('Sure! Here it is: {"a": {"b": "}"}} thanks') == {"a": {"b": "}"}}
    with pytest.raises(ValueError):
        extract_json('{"a": 1')


@pytest.mark.parametrize("name", sorted(SCHEMAS))
def test_fake_outputs_are_schema_valid(name, glowbrew):
    llm = FakeLLM()
    out = structured_call(llm, SCHEMAS[name], system="s", user="u", agent="t",
                          context={"product": glowbrew.model_dump(mode="json")})
    assert out.rationale


def test_retry_with_error_then_succeeds(glowbrew):
    llm = FakeLLM(bad_replies=2)
    out = structured_call(llm, Brief, system="s", user="u", agent="t",
                          context={"product": glowbrew.model_dump(mode="json")})
    assert isinstance(out, Brief)
    assert llm.usage.retries == 2 and llm.usage.calls == 3


def test_fails_loudly_and_saves_raw(tmp_path):
    llm = FakeLLM(bad_replies=5)
    with pytest.raises(AgentOutputError) as e:
        structured_call(llm, Brief, system="s", user="u", agent="account_director", raw_dir=tmp_path)
    assert "couldn't produce a usable answer" in e.value.plain
    assert e.value.raw_path and e.value.raw_path.exists()


def test_schema_hint_is_compact():
    h = schema_hint(Brief)
    assert '"kpis": [{' in h and len(h) < 2500


def test_percent_shares_are_accepted_as_fractions():
    from adteam.agents.schemas import BudgetSlice

    assert BudgetSlice(bucket="proven", share=70, what="x").share == 0.7
    assert BudgetSlice(bucket="proven", share="20%", what="x").share == 0.2
    assert BudgetSlice(bucket="proven", share=0.1, what="x").share == 0.1
