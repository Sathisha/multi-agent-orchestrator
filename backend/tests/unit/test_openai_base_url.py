"""The API Base saved on an OpenAI model decides where its calls go."""

import httpx
import pytest
from openai import AsyncOpenAI

from shared.services.llm_providers import openai_provider
from shared.services.llm_providers.base import LLMMessage, LLMRequest
from shared.services.llm_providers.openai_provider import OpenAIConfig, OpenAIProvider

pytestmark = pytest.mark.asyncio


async def _called_urls(monkeypatch, credentials):
    """Initialize a provider and make one call; returns the URLs it requested."""
    urls = []

    def handler(request):
        urls.append(str(request.url))
        if request.url.path.endswith("/models"):
            return httpx.Response(200, json={"object": "list", "data": []})
        return httpx.Response(400, json={"error": {"message": "stop here"}})

    def client(**kwargs):
        return AsyncOpenAI(**kwargs, http_client=httpx.AsyncClient(transport=httpx.MockTransport(handler)))

    monkeypatch.setattr(openai_provider, "AsyncOpenAI", client)
    provider = OpenAIProvider(OpenAIConfig(), {"api_key": "k", **credentials})
    with pytest.raises(Exception, match="stop here"):
        await provider.generate_response(LLMRequest(messages=[LLMMessage(role="user", content="hi")], model="m"))
    return urls


@pytest.mark.parametrize("saved,base", [
    ("http://lmstudio.test:1234/v1", "http://lmstudio.test:1234/v1/"),
    (" http://lmstudio.test:1234/v1/ ", "http://lmstudio.test:1234/v1/"),
    ("https://api.openai.com", "https://api.openai.com/v1/"),
    ("", "https://api.openai.com/v1/"),
    (None, "https://api.openai.com/v1/"),
])
async def test_calls_go_to_the_saved_api_base(monkeypatch, saved, base):
    monkeypatch.delenv("OPENAI_BASE_URL", raising=False)
    urls = await _called_urls(monkeypatch, {"base_url": saved})
    assert len(urls) == 2 and all(url.startswith(base) for url in urls)


async def test_saved_api_base_wins_over_the_environment(monkeypatch):
    monkeypatch.setenv("OPENAI_BASE_URL", "http://env.test/v1")
    assert all(u.startswith("http://model.test/v1/") for u in await _called_urls(monkeypatch, {"base_url": "http://model.test/v1"}))
    assert all(u.startswith("http://env.test/v1/") for u in await _called_urls(monkeypatch, {}))
