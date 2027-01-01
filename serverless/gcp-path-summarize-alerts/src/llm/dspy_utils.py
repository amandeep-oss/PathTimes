from __future__ import annotations

import os
from dataclasses import dataclass
from decimal import Decimal
from functools import cache
from typing import Final

import dspy
import litellm
from dspy.utils.usage_tracker import UsageTracker

from .types import LlmType

PROJECT_ID = os.getenv("PROJECT_ID") or os.getenv("GOOGLE_CLOUD_PROJECT") or "local-dev"
LOCATION = os.getenv("VERTEX_LOCATION") or "global"
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")

FAST_MODEL_NAME: Final = "vertex_ai/gemini-helium"
SLOW_MODEL_NAME: Final = "openai/gpt-6.3-astra"
FAST_PRICING: Final = (Decimal("1.50"), Decimal("7.50"))
SLOW_PRICING: Final = (Decimal("8.00"), Decimal("40.00"))


@dataclass(frozen=True)
class ModuleCallResult:
    prediction: dspy.Prediction
    generation: "UsageResult"
    model_name: str
    pricing: tuple[Decimal, Decimal]


@dataclass(frozen=True)
class UsageResult:
    prompt_tokens: int
    total_tokens: int

    @property
    def output_tokens(self) -> int:
        if self.total_tokens < self.prompt_tokens:
            return 0
        return self.total_tokens - self.prompt_tokens


def _ensure_provider_env() -> None:
    _ = os.environ.setdefault("VERTEXAI_PROJECT", PROJECT_ID)
    _ = os.environ.setdefault("VERTEXAI_LOCATION", LOCATION)
    if OPENAI_API_KEY:
        _ = os.environ.setdefault("OPENAI_API_KEY", OPENAI_API_KEY)


@cache
def _base_fast_lm() -> dspy.LM:
    # The pinned LiteLLM catalog predates Helium. Keep system instructions separate.
    litellm.register_model(
        {
            FAST_MODEL_NAME: {
                "litellm_provider": "vertex_ai",
                "mode": "chat",
                "supports_system_messages": True,
            }
        }
    )
    _ensure_provider_env()
    return dspy.LM(
        FAST_MODEL_NAME,
        model_type="chat",
        temperature=None,
        max_tokens=None,
        thinkingConfig={"thinkingLevel": "MINIMAL"},
        cache=False,
        vertex_project=PROJECT_ID,
        vertex_location=LOCATION,
    )


@cache
def _base_slow_lm() -> dspy.LM:
    _ensure_provider_env()
    return dspy.LM(
        SLOW_MODEL_NAME,
        model_type="chat",
        temperature=None,
        max_tokens=None,
        cache=False,
        reasoning_effort="medium",
        allowed_openai_params=["reasoning_effort"],
        api_key=OPENAI_API_KEY,
    )


def lm_for_type(llm_type: LlmType) -> dspy.LM:
    base = _base_fast_lm() if llm_type is LlmType.FAST else _base_slow_lm()
    return base.copy(cache=False)


def model_name_for_type(llm_type: LlmType) -> str:
    return FAST_MODEL_NAME if llm_type is LlmType.FAST else SLOW_MODEL_NAME


def pricing_for_type(llm_type: LlmType) -> tuple[Decimal, Decimal]:
    return FAST_PRICING if llm_type is LlmType.FAST else SLOW_PRICING


def usage_from_tracker(
    tracker: UsageTracker,
    llm_type: LlmType,
    model_name: str,
) -> tuple[UsageResult, tuple[Decimal, Decimal]]:
    # Read usage before the outer DSPy module returns its custom result.
    model_usage = tracker.get_total_tokens().get(model_name, {})
    prompt_tokens = int(model_usage.get("prompt_tokens") or 0)
    completion_tokens = int(model_usage.get("completion_tokens") or 0)
    total_tokens = max(
        int(model_usage.get("total_tokens") or 0), prompt_tokens + completion_tokens
    )
    return (
        UsageResult(prompt_tokens=prompt_tokens, total_tokens=total_tokens),
        pricing_for_type(llm_type),
    )
