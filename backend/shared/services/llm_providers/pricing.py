"""Published model prices, for the cost of a run and its cost budget.

USD per 1M tokens, standard tier, from the providers' own pricing pages:

* OpenAI: https://developers.openai.com/api/docs/pricing
* Anthropic: https://platform.claude.com/docs/en/about-claude/pricing
* Google: https://ai.google.dev/gemini-api/docs/pricing

Checked on 2026-12-22. When a price changes, edit the row; when a provider
announces a change for a date, put it in ``later``. A model that is not listed
has no known price: its cost is None ("cost unknown") and a run with a cost
budget refuses to use it, so leave a model out rather than guess. Costs are
estimates: batch, priority, regional and negotiated rates are not covered.
"""

import re
from dataclasses import dataclass
from datetime import date, datetime, timezone
from typing import Dict, Optional, Tuple


@dataclass(frozen=True)
class ModelPrice:
    input: float
    output: float
    cached_input: Optional[float] = None  # None: cached tokens are charged as input
    cache_write: Optional[float] = None  # None: writing the cache costs the same as input
    long_prompt_over: Optional[int] = None  # prompts above this many tokens use ``long_prompt``
    long_prompt: Optional["ModelPrice"] = None
    later: Tuple[Tuple[date, "ModelPrice"], ...] = ()  # announced changes, oldest first

    def on(self, day: date) -> "ModelPrice":
        price = self
        for start, changed in self.later:
            if day >= start:
                price = changed
        return price


def _openai_tiered(input: float, cached: Optional[float], output: float, cache_write: bool = False) -> ModelPrice:
    """Prompts over 272K tokens cost 2x input and 1.5x output; GPT-5.6+ bills cache writes at 1.25x input."""
    def price(input, cached, output, **kwargs):
        return ModelPrice(input, output, cached, input * 1.25 if cache_write else None, **kwargs)
    return price(
        input, cached, output, long_prompt_over=272_000,
        long_prompt=price(input * 2, None if cached is None else cached * 2, output * 1.5),
    )


OPENAI_PRICES: Dict[str, ModelPrice] = {
    "gpt-6.3-astra": _openai_tiered(8.00, 0.40, 40.00, cache_write=True),
    "gpt-6.2-astra": _openai_tiered(8.00, 0.40, 40.00, cache_write=True),
    "gpt-6-astra": _openai_tiered(10.00, 1.00, 50.00, cache_write=True),
    "gpt-6.2-sol": _openai_tiered(2.00, 0.10, 10.00, cache_write=True),
    "gpt-6.1-sol": _openai_tiered(2.00, 0.10, 10.00, cache_write=True),
    "gpt-6-sol": _openai_tiered(2.00, 0.20, 10.00, cache_write=True),
    "gpt-6.1-terra": _openai_tiered(1.00, 0.05, 5.00, cache_write=True),
    "gpt-6-luna": _openai_tiered(0.10, 0.01, 0.50, cache_write=True),
    "gpt-5.6-sol": _openai_tiered(5.00, 0.50, 30.00, cache_write=True),
    "gpt-5.6-terra": _openai_tiered(2.00, 0.20, 12.00, cache_write=True),
    "gpt-5.6-luna": _openai_tiered(0.20, 0.02, 1.20, cache_write=True),
    "gpt-5.5": _openai_tiered(5.00, 0.50, 30.00),
    "gpt-5.5-pro": _openai_tiered(30.00, None, 180.00),
    "gpt-5.4": _openai_tiered(2.50, 0.25, 15.00),
    "gpt-5.4-pro": _openai_tiered(30.00, None, 180.00),
    "gpt-5.4-mini": ModelPrice(0.75, 4.50, 0.075),
    "gpt-5.4-nano": ModelPrice(0.20, 1.25, 0.02),
    "gpt-5.2": ModelPrice(1.75, 14.00, 0.175),
    "gpt-5.2-pro": ModelPrice(21.00, 168.00),
    "gpt-5.1": ModelPrice(1.25, 10.00, 0.125),
    "gpt-4.1": ModelPrice(2.00, 8.00, 0.50),
    "gpt-4.1-mini": ModelPrice(0.40, 1.60, 0.10),
    "gpt-4o": ModelPrice(2.50, 10.00, 1.25),
    "gpt-4o-mini": ModelPrice(0.15, 0.60, 0.075),
}

# The adapter never asks for prompt caching, so Anthropic's cache prices are not listed.
ANTHROPIC_PRICES: Dict[str, ModelPrice] = {
    "claude-fable-5-2": ModelPrice(8.00, 40.00),
    "claude-mythos-5-2": ModelPrice(8.00, 40.00),
    "claude-fable-5-1": ModelPrice(10.00, 50.00),
    "claude-mythos-5-1": ModelPrice(10.00, 50.00),
    "claude-fable-5": ModelPrice(10.00, 50.00),
    "claude-mythos-5": ModelPrice(10.00, 50.00),
    "claude-opus-5-6": ModelPrice(4.00, 20.00),
    "claude-opus-5-5": ModelPrice(4.00, 20.00),
    "claude-opus-5": ModelPrice(5.00, 25.00),
    "claude-opus-4-8": ModelPrice(5.00, 25.00),
    "claude-opus-4-7": ModelPrice(5.00, 25.00),
    "claude-opus-4-6": ModelPrice(5.00, 25.00),
    "claude-opus-4-5": ModelPrice(5.00, 25.00),
    "claude-opus-4-1": ModelPrice(15.00, 75.00),
    "claude-opus-4-0": ModelPrice(15.00, 75.00),
    "claude-opus-4": ModelPrice(15.00, 75.00),
    "claude-sonnet-5-6": ModelPrice(2.00, 10.00),
    "claude-sonnet-5-5": ModelPrice(2.00, 10.00),
    "claude-sonnet-5": ModelPrice(2.00, 10.00),
    "claude-sonnet-4-6": ModelPrice(3.00, 15.00),
    "claude-sonnet-4-5": ModelPrice(3.00, 15.00),
    "claude-sonnet-4-0": ModelPrice(3.00, 15.00),
    "claude-sonnet-4": ModelPrice(3.00, 15.00),
    "claude-haiku-5-5": ModelPrice(
        0.10, 0.50, long_prompt_over=100_000, long_prompt=ModelPrice(0.50, 2.50),
    ),
    "claude-haiku-4-5": ModelPrice(1.00, 5.00),
}

_GEMINI_FLASH = ModelPrice(
    0.75, 3.75, 0.075, later=((date(2027, 1, 1), ModelPrice(1.50, 7.50, 0.15)),),
)

# Text, image and video input; audio input costs more on some models.
GOOGLE_PRICES: Dict[str, ModelPrice] = {
    "gemini-4-argon": ModelPrice(4.00, 20.00, 0.20),
    "gemini-3.8-flash": _GEMINI_FLASH,
    "gemini-3.6-flash": _GEMINI_FLASH,
    "gemini-3.5-flash-lite": ModelPrice(0.30, 2.50, 0.03),
    "gemini-3.1-pro-preview": ModelPrice(
        2.00, 12.00, 0.20, long_prompt_over=200_000, long_prompt=ModelPrice(4.00, 18.00, 0.40),
    ),
    "gemini-3.1-flash-lite": ModelPrice(0.25, 1.50, 0.025),
    "gemini-3-flash-preview": ModelPrice(0.50, 3.00, 0.05),
    "gemini-2.5-pro": ModelPrice(
        1.25, 10.00, 0.125, long_prompt_over=200_000, long_prompt=ModelPrice(2.50, 15.00, 0.25),
    ),
    "gemini-2.5-flash": ModelPrice(0.30, 2.50, 0.03),
    "gemini-2.5-flash-lite": ModelPrice(0.10, 0.40, 0.01),
}

_PRICES = {"openai": OPENAI_PRICES, "anthropic": ANTHROPIC_PRICES, "google": GOOGLE_PRICES}

# Dated snapshots cost the same as the model: gpt-4o-2024-11-20, claude-haiku-4-5-20251001.
_SNAPSHOT = re.compile(r"-(\d{4}-\d{2}-\d{2}|\d{8}|latest)$")


def find_price(provider: str, model: str) -> Optional[ModelPrice]:
    """The listed price for a model or a dated snapshot of it, or None.

    Names must match exactly: "gpt-4o-audio" is not priced as "gpt-4o".
    """
    prices = _PRICES.get(provider, {})
    name = (model or "").strip().lower().removeprefix("models/")
    return prices.get(name) or prices.get(_SNAPSHOT.sub("", name))


def has_known_cost(provider: str, model: str) -> bool:
    """Whether calls to this model report a cost (Ollama models run locally and cost nothing)."""
    return provider == "ollama" or find_price(provider, model) is not None


def call_cost(provider: str, model: str, prompt_tokens: int, completion_tokens: int,
              cached_tokens: int = 0, cache_write_tokens: int = 0,
              day: Optional[date] = None) -> Optional[float]:
    """Cost of one call in USD, or None if the model has no known price.

    ``prompt_tokens`` is the whole prompt, including the cached and cache-write
    tokens; ``completion_tokens`` includes reasoning tokens.
    """
    price = find_price(provider, model)
    if price is None:
        return None
    price = price.on(day or datetime.now(timezone.utc).date())
    if price.long_prompt is not None and prompt_tokens > price.long_prompt_over:
        price = price.long_prompt
    cached_rate = price.input if price.cached_input is None else price.cached_input
    write_rate = price.input if price.cache_write is None else price.cache_write
    plain_tokens = max(prompt_tokens - cached_tokens - cache_write_tokens, 0)
    return (
        plain_tokens * price.input
        + cached_tokens * cached_rate
        + cache_write_tokens * write_rate
        + completion_tokens * price.output
    ) / 1_000_000
