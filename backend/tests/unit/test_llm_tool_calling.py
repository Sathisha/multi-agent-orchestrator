"""Native tool calling: provider-neutral types and their OpenAI/Azure and Anthropic mapping.

The provider tests use the real SDK clients over an httpx MockTransport, so
they check the JSON actually sent on the wire and parse a realistic
response, with no network access.
"""

import json

import httpx
import pytest
from anthropic import AsyncAnthropic
from openai import AsyncOpenAI

from shared.services.llm_providers.anthropic_provider import AnthropicConfig, AnthropicProvider
from shared.services.llm_providers.base import LLMMessage, LLMRequest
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

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.body = json.loads(request.content)
        return httpx.Response(200, json=self.response_json)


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
    provider = OpenAIProvider(OpenAIConfig(), {"api_key": "test-key"})
    provider._client = AsyncOpenAI(
        api_key="test-key", http_client=httpx.AsyncClient(transport=httpx.MockTransport(recorder))
    )
    provider._is_initialized = True
    return provider


def _anthropic_provider(recorder):
    provider = AnthropicProvider(AnthropicConfig(), {"api_key": "test-key"})
    provider._client = AsyncAnthropic(
        api_key="test-key", http_client=httpx.AsyncClient(transport=httpx.MockTransport(recorder))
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
