"""Published model prices and the cost of a call (llm_providers/pricing.py)."""

from datetime import date
from types import SimpleNamespace

import pytest

from shared.services.llm_providers.anthropic_provider import AnthropicConfig, AnthropicProvider
from shared.services.llm_providers.openai_provider import OpenAIConfig, OpenAIProvider
from shared.services.llm_providers.pricing import call_cost, find_price, has_known_cost

M = 1_000_000


@pytest.mark.parametrize("provider,model,expected", [
    ("openai", "gpt-4o", 12.5),
    ("openai", "gpt-4o-2024-11-20", 12.5),
    ("openai", "gpt-4o-mini", 0.75),
    ("anthropic", "claude-sonnet-4-5-20250929", 18.0),
    ("anthropic", "claude-opus-4-20250514", 90.0),
    ("anthropic", "claude-opus-5-6", 24.0),
    ("google", "models/gemini-3.5-flash-lite", 2.8),
])
def test_price_per_million_tokens(provider, model, expected):
    assert call_cost(provider, model, M, M) == pytest.approx(expected)


@pytest.mark.parametrize("provider,model", [
    ("openai", "gpt-4o-audio-preview"),
    ("openai", "gemma-4-12b"),
    ("openai", "claude-opus-5-6"),
    ("azure-openai", "gpt-4o"),
    ("google", ""),
])
def test_unlisted_models_have_no_price(provider, model):
    assert find_price(provider, model) is None
    assert call_cost(provider, model, 10, 10) is None
    assert not has_known_cost(provider, model)


def test_ollama_is_free():
    assert has_known_cost("ollama", "llama3.2")


def test_long_prompts_cost_more():
    assert call_cost("openai", "gpt-6.2-sol", 272_000, 0) == pytest.approx(0.544)
    assert call_cost("openai", "gpt-6.2-sol", 300_000, 100_000) == pytest.approx(1.2 + 1.5)
    assert call_cost("anthropic", "claude-haiku-5-5", 100_000, 0) == pytest.approx(0.01)
    assert call_cost("anthropic", "claude-haiku-5-5", 200_000, 0) == pytest.approx(0.10)


def test_cached_and_cache_write_tokens():
    assert call_cost("openai", "gpt-4o", M, 0, cached_tokens=M) == pytest.approx(1.25)
    # GPT-5.6 and later bill cache writes at 1.25x input.
    assert call_cost("openai", "gpt-6-luna", 200_000, 0, cached_tokens=100_000, cache_write_tokens=100_000) \
        == pytest.approx(0.001 + 0.0125)
    # No cached price listed: charged as input.
    assert call_cost("openai", "gpt-5.2-pro", M, 0, cached_tokens=M) == pytest.approx(21.0)


def test_announced_price_change_starts_on_its_date():
    assert call_cost("google", "gemini-3.8-flash", M, M, day=date(2026, 12, 31)) == pytest.approx(4.5)
    assert call_cost("google", "gemini-3.8-flash", M, M, day=date(2027, 1, 1)) == pytest.approx(9.0)


def test_openai_provider_prices_reported_usage():
    provider = OpenAIProvider(OpenAIConfig(name="openai"), {"api_key": "k"})
    usage = SimpleNamespace(prompt_tokens=1000, completion_tokens=100,
                            prompt_tokens_details=SimpleNamespace(cached_tokens=600))
    assert provider._calculate_cost("gpt-4o", usage) == pytest.approx((400 * 2.5 + 600 * 1.25 + 100 * 10) / M)
    usage.prompt_tokens_details = None
    assert provider._calculate_cost("gpt-4o", usage) == pytest.approx((1000 * 2.5 + 100 * 10) / M)
    assert provider._calculate_cost("gpt-4o", None) is None


def test_anthropic_provider_prices_reported_usage():
    provider = AnthropicProvider(AnthropicConfig(name="anthropic"), {"api_key": "k"})
    usage = SimpleNamespace(input_tokens=1000, output_tokens=100)
    assert provider._calculate_cost("claude-sonnet-5-6", usage) == pytest.approx(0.003)
