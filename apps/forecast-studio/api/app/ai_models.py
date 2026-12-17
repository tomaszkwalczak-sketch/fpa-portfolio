"""Which Claude model each AI feature uses, what it costs and how large a call may be (FORECAST_STUDIO.md section 6).

Prices are US dollars per million tokens, from Anthropic's pricing page on 2026-12-11. A model that is not in this table cannot be
priced, so a feature set to it stays off. The owner chose Claude Sonnet 5.5 for all three features; the environment variable
AI_MODEL_<FEATURE> changes one of them.
"""

from __future__ import annotations

import os
from dataclasses import dataclass

DEFAULT_MODEL = "claude-sonnet-5-5"


@dataclass(frozen=True)
class Feature:
    name: str  # "scenario", "commentary" or "bridge"
    max_input_tokens: int  # a larger request is never sent
    attempts: int  # 2: a rejected answer is asked for once more


FEATURES = {
    f.name: f
    for f in (
        Feature("scenario", max_input_tokens=6000, attempts=1),
        Feature("commentary", max_input_tokens=4000, attempts=2),
        Feature("bridge", max_input_tokens=3000, attempts=2),
    )
}


@dataclass(frozen=True)
class Model:
    id: str
    input_usd: float
    output_usd: float
    cache_write_usd: float
    cache_read_usd: float
    thinking: dict | None  # None: the parameter is left out (the model always thinks)
    max_tokens: dict[str, int]  # per feature; it includes thinking, so a model that always thinks needs more

    def cost(self, input_tokens: int, output_tokens: int, cache_write_tokens: int = 0, cache_read_tokens: int = 0) -> float:
        return (
            input_tokens * self.input_usd
            + output_tokens * self.output_usd
            + cache_write_tokens * self.cache_write_usd
            + cache_read_tokens * self.cache_read_usd
        ) / 1_000_000

    def worst_cost(self, feature: Feature) -> float:
        """The most one call of this feature can cost: the largest input at the dearest input price, and a full answer."""
        return self.cost(0, self.max_tokens[feature.name], cache_write_tokens=feature.max_input_tokens)


_SMALL_ANSWERS = {"scenario": 2000, "commentary": 900, "bridge": 300}

MODELS = {
    m.id: m
    for m in (
        # "between_tools" switches thinking off on Sonnet 5.5 (we send no tools, so there is nothing between them)
        Model("claude-sonnet-5-5", 2.0, 10.0, 2.50, 0.10, {"type": "between_tools"}, _SMALL_ANSWERS),
        Model("claude-opus-5-5", 4.0, 20.0, 5.0, 0.20, None, {"scenario": 3000, "commentary": 2000, "bridge": 1200}),
        Model("claude-haiku-5-5", 0.10, 0.50, 0.125, 0.01, {"type": "disabled"}, _SMALL_ANSWERS),
    )
}


def model_for(feature: str) -> Model | None:
    name = os.environ.get(f"AI_MODEL_{feature.upper()}", "").strip() or DEFAULT_MODEL
    return MODELS.get(name)
