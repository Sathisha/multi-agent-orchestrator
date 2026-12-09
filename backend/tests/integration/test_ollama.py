"""
Integration tests against a running Ollama server.

Replaces the old test_ollama_simple/test_ollama_connection/test_ollama_api
scripts, which printed results instead of asserting them.

Set OLLAMA_BASE_URL (default http://localhost:11434). Skipped when Ollama is
not reachable or has no models. Marked `llm`: deselect with `-m "not llm"`.
"""

import asyncio
import os

import httpx
import pytest

from shared.services.llm_providers.base import LLMMessage, LLMRequest
from shared.services.llm_providers.ollama_provider import OllamaConfig, OllamaProvider

pytestmark = [pytest.mark.integration, pytest.mark.llm]

OLLAMA_BASE_URL = os.environ.get("OLLAMA_BASE_URL", "http://localhost:11434")


@pytest.fixture
async def ollama_provider():
    try:
        async with httpx.AsyncClient() as client:
            (await client.get(f"{OLLAMA_BASE_URL}/api/tags", timeout=3.0)).raise_for_status()
    except httpx.HTTPError as exc:
        pytest.skip(f"Ollama not reachable at {OLLAMA_BASE_URL}: {exc}")

    provider = OllamaProvider(
        OllamaConfig(base_url=OLLAMA_BASE_URL, timeout=30),
        {"base_url": OLLAMA_BASE_URL},
    )
    async with provider:
        yield provider


async def test_health_and_models(ollama_provider):
    health = await ollama_provider.health_check()
    assert health["status"] == "healthy", health

    models = await ollama_provider.get_available_models()
    assert isinstance(models, list)


async def test_generate_response(ollama_provider):
    models = await ollama_provider.get_available_models()
    if not models:
        pytest.skip("Ollama has no models pulled")

    request = LLMRequest(
        messages=[LLMMessage(role="user", content="Say 'Hello'")],
        model=models[0],
        temperature=0.1,
        max_tokens=10,
    )
    response = await asyncio.wait_for(ollama_provider.generate_response(request), timeout=120)
    assert response.content
    assert response.usage.total_tokens > 0
