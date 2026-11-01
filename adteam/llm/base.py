"""Provider abstraction.

Every backend exposes one method, :meth:`LLM.generate`, which returns raw text
and streams tokens to an optional callback. Structured output and retries live
in :mod:`adteam.llm.structured` so they behave the same for every provider.
"""

from __future__ import annotations

import os
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from adteam.config import Settings, Tier, TierModel

TokenCallback = Callable[[str], None]
PAID_PROVIDERS = {"anthropic", "openai_compatible"}
MAX_OUTPUT_TOKENS = 1400


class SpendCapError(RuntimeError):
    """A paid provider was requested while the spending cap is zero. Message is plain language."""


@dataclass
class Usage:
    calls: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    retries: int = 0
    seconds: float = 0.0
    _lock: threading.Lock = field(default_factory=threading.Lock, repr=False)

    def add(self, *, inp: int = 0, out: int = 0, seconds: float = 0.0) -> None:
        with self._lock:
            self.calls += 1
            self.input_tokens += inp
            self.output_tokens += out
            self.seconds += seconds

    def as_dict(self) -> dict[str, Any]:
        return {
            "calls": self.calls,
            "input_tokens": self.input_tokens,
            "output_tokens": self.output_tokens,
            "retries": self.retries,
            "seconds": round(self.seconds, 1),
        }


class LLM:
    """Base class. Subclasses implement :meth:`_generate`."""

    name: str = "base"

    def __init__(self, usage: Usage | None = None):
        self.usage = usage or Usage()

    def generate(
        self,
        *,
        system: str,
        user: str,
        json_schema: dict | None = None,
        schema_name: str | None = None,
        context: dict | None = None,
        on_token: TokenCallback | None = None,
    ) -> str:
        t0 = time.perf_counter()
        text, inp, out = self._generate(
            system=system,
            user=user,
            json_schema=json_schema,
            schema_name=schema_name,
            context=context or {},
            on_token=on_token,
        )
        self.usage.add(inp=inp, out=out, seconds=time.perf_counter() - t0)
        return text

    def _generate(self, **kw: Any) -> tuple[str, int, int]:  # pragma: no cover - abstract
        raise NotImplementedError


class LangChainLLM(LLM):
    """Ollama, Anthropic and OpenAI-compatible models through ``init_chat_model``."""

    def __init__(self, tier_model: TierModel, settings: Settings, *, num_ctx: int, usage=None):
        super().__init__(usage)
        self.tier_model = tier_model
        self.settings = settings
        self.num_ctx = num_ctx
        self.name = f"{tier_model.provider}:{tier_model.model}"

    def _chat_model(self, json_schema: dict | None):
        from langchain.chat_models import init_chat_model

        tm = self.tier_model
        temp = self.settings.temperature
        if tm.provider == "ollama":
            kw: dict[str, Any] = {
                "base_url": tm.base_url or self.settings.ollama_url,
                "temperature": temp,
                "num_ctx": self.num_ctx,
                "reasoning": False,  # thinking mode is far too slow on CPU
                "keep_alive": "10m",
                "num_predict": MAX_OUTPUT_TOKENS,  # stops a runaway reply eating minutes of CPU
            }
            if json_schema is not None:
                kw["format"] = json_schema
            return init_chat_model(tm.model, model_provider="ollama", **kw)
        if tm.provider == "anthropic":
            return init_chat_model(
                tm.model, model_provider="anthropic", temperature=temp, max_tokens=8192
            )
        if tm.provider == "openai_compatible":
            kw = {"temperature": temp}
            if tm.base_url:
                kw["base_url"] = tm.base_url
            kw["api_key"] = os.environ.get("OPENAI_API_KEY", "not-needed")
            if json_schema is not None:
                kw["model_kwargs"] = {"response_format": {"type": "json_object"}}
            return init_chat_model(tm.model, model_provider="openai", **kw)
        raise ValueError(f"Unknown provider {tm.provider!r}")

    def _generate(self, *, system, user, json_schema, schema_name, context, on_token):
        from langchain_core.messages import HumanMessage, SystemMessage

        model = self._chat_model(json_schema)
        msgs = [SystemMessage(system), HumanMessage(user)]
        parts: list[str] = []
        inp = out = 0
        for chunk in model.stream(msgs):
            piece = chunk.content if isinstance(chunk.content, str) else _flatten(chunk.content)
            if piece:
                parts.append(piece)
                if on_token:
                    on_token(piece)
            um = getattr(chunk, "usage_metadata", None)
            if um:
                inp = max(inp, um.get("input_tokens", 0))
                out = max(out, um.get("output_tokens", 0))
        text = "".join(parts)
        return text, inp, out or len(text) // 4


def _flatten(content: Any) -> str:
    if isinstance(content, list):
        return "".join(c.get("text", "") if isinstance(c, dict) else str(c) for c in content)
    return str(content or "")


def make_llm(
    settings: Settings,
    tier: Tier,
    *,
    backend: str | None = None,
    preset: str | None = None,
    usage: Usage | None = None,
) -> LLM:
    """Build the LLM for a tier. ``backend='fake'`` forces the deterministic fake."""
    if backend == "fake":
        from adteam.llm.fake import FakeLLM

        return FakeLLM(usage=usage)
    tm = settings.tier_model(tier, preset)
    if tm.provider == "fake":
        from adteam.llm.fake import FakeLLM

        return FakeLLM(usage=usage)
    if tm.provider in PAID_PROVIDERS and settings.max_spend_usd <= 0:
        # Last line of defence: the start endpoint shows the cost and needs a yes first
        # (server._check_paid_run, §3 / §9.1); a paid tier never runs while the cap is 0.
        raise SpendCapError(
            "A paid cloud AI model is selected but your spending cap is 0. Raise the cap in "
            "Settings, or switch back to the free local AI engine."
        )
    return LangChainLLM(tm, settings, num_ctx=settings.preset_obj(preset).num_ctx, usage=usage)
