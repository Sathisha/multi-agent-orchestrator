"""Native tool calling: provider-neutral types and their OpenAI/Azure and Anthropic mapping.

The provider tests use the real SDK clients over an httpx MockTransport, so
they check the JSON actually sent on the wire and parse a realistic
response, with no network access.
"""

import json
from types import SimpleNamespace
from unittest.mock import AsyncMock

import httpx
import httpx2
import pytest
from anthropic import AsyncAnthropic
from openai import AsyncOpenAI

from shared.services.llm_providers.anthropic_provider import AnthropicConfig, AnthropicProvider
from shared.services.llm_providers.base import LLMMessage, LLMRequest, LLMToolsNotSupportedError
from shared.services.llm_providers.openai_provider import OpenAIConfig, OpenAIProvider
from shared.services.llm_providers.tools import (
    ToolCall,
    ToolDefinition,
    to_anthropic_messages,
    to_openai_messages,
)

WEATHER = ToolDefinition(
    name="get_weather",
    description="Current weather for a city",
    input_schema={
        "type": "object",
        "properties": {"city": {"type": "string"}},
        "required": ["city"],
    },
)


def _conversation_with_tool_result():
    return [
        LLMMessage(role="system", content="You are helpful."),
        LLMMessage(role="user", content="Weather in Paris and Pune?"),
        LLMMessage(
            role="assistant",
            content="",
            tool_calls=[
                ToolCall(id="call_1", name="get_weather", arguments={"city": "Paris"}),
                ToolCall(id="call_2", name="get_weather", arguments={"city": "Pune"}),
            ],
        ),
        LLMMessage(role="tool", tool_call_id="call_1", content="12C, cloudy"),
        LLMMessage(role="tool", tool_call_id="call_2", content="31C, sunny"),
    ]


class _Recorder:
    """httpx transport that records the request body and returns a canned response."""

    def __init__(self, response_json):
        self.response_json = response_json
        self.body = None

    def __call__(self, request):
        self.body = json.loads(request.content)
        # The Anthropic SDK is built on httpx2, the others on httpx
        library = httpx2 if isinstance(request, httpx2.Request) else httpx
        return library.Response(200, json=self.response_json)


# ---------------------------------------------------------------- types


class TestToolDefinition:
    def test_accepts_openai_style_dict(self):
        request = LLMRequest(
            messages=[LLMMessage(role="user", content="hi")],
            model="m",
            tools=[{"type": "function", "function": {"name": "f", "description": "d", "parameters": {"type": "object"}}}],
        )
        assert request.tools == [ToolDefinition(name="f", description="d", input_schema={"type": "object"})]

    def test_accepts_anthropic_style_dict(self):
        request = LLMRequest(
            messages=[LLMMessage(role="user", content="hi")],
            model="m",
            tools=[{"name": "f", "description": "d", "input_schema": {"type": "object"}}],
        )
        assert request.tools[0].input_schema == {"type": "object"}

    def test_rejects_unknown_tool_choice(self):
        with pytest.raises(ValueError):
            LLMRequest(messages=[LLMMessage(role="user", content="hi")], model="m", tool_choice="sometimes")

    def test_request_without_tools_is_unchanged(self):
        request = LLMRequest(messages=[LLMMessage(role="user", content="hi")], model="m")
        assert request.tools is None and request.tool_choice is None


# ---------------------------------------------------------------- message mapping


class TestMessageMapping:
    def test_openai_messages(self):
        out = to_openai_messages(_conversation_with_tool_result())
        assert out[0] == {"role": "system", "content": "You are helpful."}
        assert out[2]["content"] is None
        assert out[2]["tool_calls"][0] == {
            "id": "call_1",
            "type": "function",
            "function": {"name": "get_weather", "arguments": '{"city": "Paris"}'},
        }
        assert out[3] == {"role": "tool", "tool_call_id": "call_1", "content": "12C, cloudy"}
        assert out[4]["tool_call_id"] == "call_2"

    def test_anthropic_messages_group_tool_results_in_one_user_turn(self):
        system, out = to_anthropic_messages(_conversation_with_tool_result())
        assert system == "You are helpful."
        assert [m["role"] for m in out] == ["user", "assistant", "user"]
        assert out[1]["content"] == [
            {"type": "tool_use", "id": "call_1", "name": "get_weather", "input": {"city": "Paris"}},
            {"type": "tool_use", "id": "call_2", "name": "get_weather", "input": {"city": "Pune"}},
        ]
        assert out[2]["content"] == [
            {"type": "tool_result", "tool_use_id": "call_1", "content": "12C, cloudy"},
            {"type": "tool_result", "tool_use_id": "call_2", "content": "31C, sunny"},
        ]

    def test_anthropic_plain_conversation_unchanged(self):
        system, out = to_anthropic_messages(
            [LLMMessage(role="user", content="a"), LLMMessage(role="assistant", content="b")]
        )
        assert system is None
        assert out == [{"role": "user", "content": "a"}, {"role": "assistant", "content": "b"}]


# ---------------------------------------------------------------- providers on the wire


def _openai_provider(recorder):
    """On an OpenAI-compatible server, so over Chat Completions (OpenAI itself: test_current_models.py)."""
    provider = OpenAIProvider(OpenAIConfig(), {"api_key": "test-key"})
    provider._client = AsyncOpenAI(
        api_key="test-key", base_url="http://lmstudio.test/v1",
        http_client=httpx.AsyncClient(transport=httpx.MockTransport(recorder)),
    )
    provider._is_initialized = True
    return provider


def _anthropic_provider(recorder):
    provider = AnthropicProvider(AnthropicConfig(), {"api_key": "test-key"})
    provider._client = AsyncAnthropic(
        api_key="test-key", http_client=httpx2.AsyncClient(transport=httpx2.MockTransport(recorder))
    )
    provider._is_initialized = True
    return provider


OPENAI_TOOL_RESPONSE = {
    "id": "chatcmpl-1",
    "object": "chat.completion",
    "created": 1,
    "model": "gpt-4o",
    "choices": [
        {
            "index": 0,
            "finish_reason": "tool_calls",
            "message": {
                "role": "assistant",
                "content": None,
                "tool_calls": [
                    {"id": "call_9", "type": "function", "function": {"name": "get_weather", "arguments": '{"city":"Paris"}'}}
                ],
            },
        }
    ],
    "usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15},
}

ANTHROPIC_TOOL_RESPONSE = {
    "id": "msg_1",
    "type": "message",
    "role": "assistant",
    "model": "claude-sonnet-4-5",
    "stop_reason": "tool_use",
    "stop_sequence": None,
    "content": [
        {"type": "text", "text": "Let me check."},
        {"type": "tool_use", "id": "toolu_9", "name": "get_weather", "input": {"city": "Paris"}},
    ],
    "usage": {"input_tokens": 10, "output_tokens": 5},
}


@pytest.mark.asyncio
async def test_openai_sends_tools_and_parses_tool_calls():
    recorder = _Recorder(OPENAI_TOOL_RESPONSE)
    provider = _openai_provider(recorder)

    response = await provider.generate_response(
        LLMRequest(
            messages=[LLMMessage(role="user", content="Weather in Paris?")],
            model="gpt-4o",
            tools=[WEATHER],
            tool_choice="auto",
        )
    )

    assert recorder.body["tools"] == [
        {
            "type": "function",
            "function": {"name": "get_weather", "description": "Current weather for a city", "parameters": WEATHER.input_schema},
        }
    ]
    assert recorder.body["tool_choice"] == "auto"
    assert response.finish_reason == "tool_calls"
    assert response.content == ""
    assert response.tool_calls == [ToolCall(id="call_9", name="get_weather", arguments={"city": "Paris"})]


@pytest.mark.asyncio
async def test_openai_sends_tool_results_back():
    recorder = _Recorder({**OPENAI_TOOL_RESPONSE, "choices": [
        {"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "content": "Paris 12C, Pune 31C."}}
    ]})
    provider = _openai_provider(recorder)

    response = await provider.generate_response(
        LLMRequest(messages=_conversation_with_tool_result(), model="gpt-4o", tools=[WEATHER])
    )

    assert [m["role"] for m in recorder.body["messages"]] == ["system", "user", "assistant", "tool", "tool"]
    assert "tool_choice" not in recorder.body
    assert response.content == "Paris 12C, Pune 31C."
    assert response.tool_calls == []


@pytest.mark.asyncio
async def test_openai_without_tools_sends_no_tool_fields():
    recorder = _Recorder({**OPENAI_TOOL_RESPONSE, "choices": [
        {"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "content": "hi"}}
    ]})
    provider = _openai_provider(recorder)

    await provider.generate_response(LLMRequest(messages=[LLMMessage(role="user", content="hi")], model="gpt-4o"))

    assert "tools" not in recorder.body and "tool_choice" not in recorder.body


@pytest.mark.asyncio
async def test_anthropic_sends_tools_and_parses_tool_use():
    recorder = _Recorder(ANTHROPIC_TOOL_RESPONSE)
    provider = _anthropic_provider(recorder)

    response = await provider.generate_response(
        LLMRequest(
            messages=[LLMMessage(role="system", content="Be brief."), LLMMessage(role="user", content="Weather in Paris?")],
            model="claude-sonnet-4-5",
            tools=[WEATHER],
            tool_choice="required",
        )
    )

    assert recorder.body["system"] == "Be brief."
    assert recorder.body["tools"] == [
        {"name": "get_weather", "description": "Current weather for a city", "input_schema": WEATHER.input_schema}
    ]
    assert recorder.body["tool_choice"] == {"type": "any"}
    assert response.finish_reason == "tool_use"
    assert response.content == "Let me check."
    assert response.tool_calls == [ToolCall(id="toolu_9", name="get_weather", arguments={"city": "Paris"})]


@pytest.mark.asyncio
async def test_anthropic_sends_tool_results_back():
    recorder = _Recorder({**ANTHROPIC_TOOL_RESPONSE, "stop_reason": "end_turn",
                          "content": [{"type": "text", "text": "Paris 12C, Pune 31C."}]})
    provider = _anthropic_provider(recorder)

    response = await provider.generate_response(
        LLMRequest(messages=_conversation_with_tool_result(), model="claude-sonnet-4-5", tools=[WEATHER])
    )

    assert [m["role"] for m in recorder.body["messages"]] == ["user", "assistant", "user"]
    assert recorder.body["messages"][2]["content"][1]["tool_use_id"] == "call_2"
    assert "tool_choice" not in recorder.body
    assert response.content == "Paris 12C, Pune 31C."
    assert response.tool_calls == []


# ---------------------------------------------------------------- Ollama and Gemini

from google import genai  # noqa: E402
from google.genai import types as genai_types  # noqa: E402

from shared.services.llm_providers.google_provider import GoogleConfig, GoogleProvider  # noqa: E402
from shared.services.llm_providers.ollama_provider import OllamaConfig, OllamaProvider  # noqa: E402


class _OllamaRecorder:
    """Records every /api/chat body; can reject the first request that carries tools."""

    def __init__(self, response_json, reject_tools=False):
        self.response_json = response_json
        self.reject_tools = reject_tools
        self.bodies = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        self.bodies.append(body)
        if self.reject_tools and "tools" in body:
            return httpx.Response(400, json={"error": "registry.ollama.ai/library/gemma:2b does not support tools"})
        return httpx.Response(200, json=self.response_json)


def _ollama_provider(recorder):
    provider = OllamaProvider(OllamaConfig(), {"base_url": "http://ollama.test"})
    provider._client = httpx.AsyncClient(base_url="http://ollama.test", transport=httpx.MockTransport(recorder))
    provider._ollama_mgmt = SimpleNamespace(model_exists=AsyncMock(return_value=True))
    provider._is_initialized = True
    return provider


OLLAMA_TOOL_RESPONSE = {
    "model": "llama3.2",
    "message": {
        "role": "assistant",
        "content": "",
        "tool_calls": [{"function": {"name": "get_weather", "arguments": {"city": "Paris"}}}],
    },
    "done": True,
    "done_reason": "stop",
}


@pytest.mark.asyncio
async def test_ollama_sends_tools_and_parses_tool_calls():
    recorder = _OllamaRecorder(OLLAMA_TOOL_RESPONSE)
    provider = _ollama_provider(recorder)

    response = await provider.generate_response(
        LLMRequest(messages=[LLMMessage(role="user", content="Weather in Paris?")], model="llama3.2", tools=[WEATHER])
    )

    assert recorder.bodies[0]["tools"][0]["function"]["name"] == "get_weather"
    assert response.tool_calls == [ToolCall(id="call_0_get_weather", name="get_weather", arguments={"city": "Paris"})]


@pytest.mark.asyncio
async def test_ollama_sends_tool_results_back_by_name():
    recorder = _OllamaRecorder({**OLLAMA_TOOL_RESPONSE, "message": {"role": "assistant", "content": "Done."}})
    provider = _ollama_provider(recorder)

    response = await provider.generate_response(
        LLMRequest(messages=_conversation_with_tool_result(), model="llama3.2", tools=[WEATHER], tool_choice="none")
    )

    messages = recorder.bodies[0]["messages"]
    assert messages[2]["tool_calls"][1] == {"function": {"name": "get_weather", "arguments": {"city": "Pune"}}}
    assert messages[3] == {"role": "tool", "content": "12C, cloudy", "tool_name": "get_weather"}
    assert "tools" not in recorder.bodies[0]  # tool_choice="none": Ollama has no switch, so tools are left out
    assert response.content == "Done." and response.tool_calls == []


@pytest.mark.asyncio
async def test_ollama_model_without_tool_support_raises_tools_not_supported():
    recorder = _OllamaRecorder({**OLLAMA_TOOL_RESPONSE, "message": {"role": "assistant", "content": "No tools here."}},
                               reject_tools=True)
    provider = _ollama_provider(recorder)

    # Answering without the tools would silently drop the agent's tools; the
    # executor fails the run on this error instead.
    with pytest.raises(LLMToolsNotSupportedError):
        await provider.generate_response(
            LLMRequest(messages=[LLMMessage(role="user", content="hi")], model="gemma:2b", tools=[WEATHER])
        )
    assert ["tools" in b for b in recorder.bodies] == [True]


def _gemini_provider(response_json, bodies):
    def handler(request: httpx.Request) -> httpx.Response:
        bodies.append(json.loads(request.content))
        return httpx.Response(200, json=response_json)

    provider = GoogleProvider(GoogleConfig(), {"api_key": "test-key"})
    provider._client = genai.Client(
        api_key="test-key",
        http_options=genai_types.HttpOptions(httpx_client=httpx.Client(transport=httpx.MockTransport(handler))),
    )
    return provider


@pytest.mark.asyncio
async def test_gemini_sends_function_declarations_and_parses_calls():
    bodies = []
    provider = _gemini_provider({
        "candidates": [{
            "content": {"role": "model", "parts": [{"functionCall": {"id": "fc1", "name": "get_weather", "args": {"city": "Paris"}}}]},
            "finishReason": "STOP",
        }],
        "usageMetadata": {"promptTokenCount": 10, "candidatesTokenCount": 3, "totalTokenCount": 13},
    }, bodies)

    response = await provider.generate_response(
        LLMRequest(
            messages=[LLMMessage(role="system", content="Be brief."), LLMMessage(role="user", content="Weather in Paris?")],
            model="gemini-2.0-flash", tools=[WEATHER], tool_choice="required",
        )
    )

    body = bodies[0]
    declaration = body["tools"][0]["functionDeclarations"][0]
    assert declaration["name"] == "get_weather"
    # The SDK sends the proto field name; the API accepts it as well as camelCase.
    schema = declaration.get("parametersJsonSchema", declaration.get("parameters_json_schema"))
    assert schema == WEATHER.input_schema
    assert body["toolConfig"] == {"functionCallingConfig": {"mode": "ANY"}}
    assert body["systemInstruction"]["parts"][0]["text"] == "Be brief."
    assert response.content == ""
    assert response.tool_calls == [ToolCall(id="fc1", name="get_weather", arguments={"city": "Paris"})]
    assert response.usage.total_tokens == 13


@pytest.mark.asyncio
async def test_gemini_sends_function_responses_back():
    bodies = []
    provider = _gemini_provider({
        "candidates": [{"content": {"role": "model", "parts": [{"text": "Paris 12C, Pune 31C."}]}, "finishReason": "STOP"}],
    }, bodies)

    response = await provider.generate_response(
        LLMRequest(messages=_conversation_with_tool_result(), model="gemini-2.0-flash", tools=[WEATHER])
    )

    contents = bodies[0]["contents"]
    # Function responses go back in a user turn, after all of the model's calls.
    assert [c["role"] for c in contents] == ["user", "model", "user"]
    assert contents[1]["parts"][0]["functionCall"] == {"id": "call_1", "name": "get_weather", "args": {"city": "Paris"}}
    assert contents[2]["parts"][1]["functionResponse"] == {
        "id": "call_2", "name": "get_weather", "response": {"output": "31C, sunny"}
    }
    assert "toolConfig" not in bodies[0]
    assert response.content == "Paris 12C, Pune 31C." and response.tool_calls == []


@pytest.mark.asyncio
async def test_gemini_cost_includes_thinking_and_cached_tokens():
    provider = _gemini_provider({
        "candidates": [{"content": {"role": "model", "parts": [{"text": "4"}]}, "finishReason": "STOP"}],
        "usageMetadata": {
            "promptTokenCount": 1000, "cachedContentTokenCount": 400,
            "candidatesTokenCount": 100, "thoughtsTokenCount": 900, "totalTokenCount": 2000,
        },
    }, [])
    response = await provider.generate_response(
        LLMRequest(messages=[LLMMessage(role="user", content="2+2?")], model="gemini-2.5-flash")
    )
    assert response.usage.completion_tokens == 1000 and response.usage.total_tokens == 2000
    assert response.usage.cost == pytest.approx((600 * 0.30 + 400 * 0.03 + 1000 * 2.50) / 1_000_000)
