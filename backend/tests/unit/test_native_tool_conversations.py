"""Whole native tool-calling conversations through each provider adapter.

Each test runs AgentRuntime's tool loop against a real provider adapter and
the provider's own SDK client, with HTTP answered from recorded responses in
the shape each API returns. They check what the live APIs are strict about:

- tool results go back linked to the call that asked for them;
- parallel calls are answered together, after all of the calls;
- Gemini 3+ gets each call's thought signature back (it answers HTTP 400 without);
- the last allowed step switches tools off in the provider's own way;
- "this model can't take tools" errors become LLMToolsNotSupportedError,
  which makes the executor fail the run with a clear message.
"""

import base64
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock

import httpx
import httpx2
import pytest
from anthropic import AsyncAnthropic
from google import genai
from google.genai import types as genai_types
from openai import AsyncAzureOpenAI, AsyncOpenAI

from shared.services.agent_runtime import AgentRuntime
from shared.services.llm_providers.anthropic_provider import AnthropicConfig, AnthropicProvider
from shared.services.llm_providers.azure_openai_provider import (
    AZURE_OPENAI_API_VERSION,
    AzureOpenAIConfig,
    AzureOpenAIProvider,
)
from shared.services.llm_providers.base import (
    LLMMessage,
    LLMRequest,
    LLMToolsNotSupportedError,
    is_tools_unsupported_error,
)
from shared.services.llm_providers.google_provider import GoogleConfig, GoogleProvider
from shared.services.llm_providers.ollama_provider import OllamaConfig, OllamaProvider
from shared.services.llm_providers.openai_provider import OpenAIConfig, OpenAIProvider
from shared.services.llm_providers.tools import ToolDefinition

pytestmark = pytest.mark.asyncio

WEATHER = ToolDefinition(
    name="get_weather",
    description="Current weather for a city",
    input_schema={"type": "object", "properties": {"city": {"type": "string"}}, "required": ["city"]},
)
WEATHER_BY_CITY = {"Paris": "12C, cloudy", "Pune": "31C, sunny"}
SIGNATURE = b"\x0f\x1e-gemini-thought-signature"


class Script:
    """Mock transport: answers requests in order from recorded responses and keeps the requests.

    The Anthropic SDK is built on httpx2, the others on httpx.
    """

    def __init__(self, *responses):
        self.responses = list(responses)
        self.requests = []

    @property
    def bodies(self):
        return [json.loads(r.content) for r in self.requests]

    def __call__(self, request):
        self.requests.append(request)
        status, body = self.responses.pop(0)
        library = httpx2 if isinstance(request, httpx2.Request) else httpx
        return library.Response(status, json=body)


# ------------------------------------------------------------------ recorded responses


def openai_reply(content=None, calls=()):
    message = {"role": "assistant", "content": content}
    if calls:
        message["tool_calls"] = [
            {"id": cid, "type": "function", "function": {"name": "get_weather", "arguments": json.dumps({"city": city})}}
            for cid, city in calls
        ]
    return 200, {
        "id": "chatcmpl-AbC123",
        "object": "chat.completion",
        "created": 1765290000,
        "model": "gpt-4o-2024-08-06",
        "system_fingerprint": "fp_1",
        "choices": [{"index": 0, "message": message, "logprobs": None,
                     "finish_reason": "tool_calls" if calls else "stop"}],
        "usage": {"prompt_tokens": 82, "completion_tokens": 17, "total_tokens": 99},
    }


def responses_reply(content=None, calls=()):
    output = [{"type": "reasoning", "id": "rs_1", "summary": [], "encrypted_content": "gAAA"}] if calls else []
    output += [
        {"type": "function_call", "id": f"fc_{cid}", "call_id": cid, "name": "get_weather",
         "arguments": json.dumps({"city": city}), "status": "completed"}
        for cid, city in calls
    ]
    if content:
        output.append({"type": "message", "id": "msg_1", "role": "assistant", "status": "completed",
                       "content": [{"type": "output_text", "text": content, "annotations": []}]})
    return 200, {
        "id": "resp_1", "object": "response", "created_at": 1765290000, "model": "gpt-6-luna",
        "status": "completed", "error": None, "incomplete_details": None, "output": output,
        "usage": {"input_tokens": 82, "input_tokens_details": {"cached_tokens": 0}, "output_tokens": 17,
                  "output_tokens_details": {"reasoning_tokens": 9}, "total_tokens": 99},
    }


def anthropic_reply(text=None, calls=()):
    content = [{"type": "text", "text": text}] if text else []
    content += [{"type": "tool_use", "id": cid, "name": "get_weather", "input": {"city": city}} for cid, city in calls]
    return 200, {
        "id": "msg_01XFDUDYJgAACzvnptvVoYEL",
        "type": "message",
        "role": "assistant",
        "model": "claude-sonnet-4-5-20250929",
        "content": content,
        "stop_reason": "tool_use" if calls else "end_turn",
        "stop_sequence": None,
        "usage": {"input_tokens": 410, "output_tokens": 61},
    }


def gemini_reply(text=None, calls=()):
    parts = [{"text": text}] if text else []
    for i, (cid, city) in enumerate(calls):
        part = {"functionCall": {"id": cid, "name": "get_weather", "args": {"city": city}}}
        if i == 0:  # Gemini 3+ signs the first call of a step only
            part["thoughtSignature"] = base64.b64encode(SIGNATURE).decode()
        parts.append(part)
    return 200, {
        "candidates": [{"content": {"role": "model", "parts": parts}, "finishReason": "STOP", "index": 0}],
        "usageMetadata": {"promptTokenCount": 70, "candidatesTokenCount": 12, "totalTokenCount": 82},
        "modelVersion": "gemini-3-flash",
    }


def ollama_reply(content="", calls=()):
    message = {"role": "assistant", "content": content}
    if calls:  # Ollama sends no call ids
        message["tool_calls"] = [{"function": {"name": "get_weather", "arguments": {"city": city}}} for _, city in calls]
    return 200, {
        "model": "llama3.2", "created_at": "2026-12-09T10:00:00Z", "message": message,
        "done": True, "done_reason": "stop", "eval_count": 20,
    }


# ------------------------------------------------------------------ providers on a script


def openai_provider(script, base_url="https://api.openai.com/v1"):
    provider = OpenAIProvider(OpenAIConfig(), {"api_key": "sk-test"})
    provider._client = AsyncOpenAI(api_key="sk-test", max_retries=0, base_url=base_url,
                                   http_client=httpx.AsyncClient(transport=httpx.MockTransport(script)))
    provider._is_initialized = True
    return provider


def compatible_provider(script):
    return openai_provider(script, base_url="http://lmstudio.test/v1")


def azure_provider(script):
    provider = AzureOpenAIProvider(AzureOpenAIConfig(), {"api_key": "az-test", "endpoint": "https://res.openai.azure.com"})
    provider._client = AsyncAzureOpenAI(
        api_key="az-test", azure_endpoint="https://res.openai.azure.com", api_version=provider.api_version,
        max_retries=0, http_client=httpx.AsyncClient(transport=httpx.MockTransport(script)),
    )
    provider._is_initialized = True
    return provider


def anthropic_provider(script):
    provider = AnthropicProvider(AnthropicConfig(), {"api_key": "sk-ant-test"})
    provider._client = AsyncAnthropic(api_key="sk-ant-test", max_retries=0,
                                      http_client=httpx2.AsyncClient(transport=httpx2.MockTransport(script)))
    provider._is_initialized = True
    return provider


def gemini_provider(script):
    provider = GoogleProvider(GoogleConfig(), {"api_key": "g-test"})
    provider._client = genai.Client(
        api_key="g-test",
        http_options=genai_types.HttpOptions(httpx_client=httpx.Client(transport=httpx.MockTransport(script))),
    )
    return provider


def ollama_provider(script):
    provider = OllamaProvider(OllamaConfig(), {"base_url": "http://ollama.test"})
    provider._client = httpx.AsyncClient(base_url="http://ollama.test", transport=httpx.MockTransport(script))
    provider._ollama_mgmt = SimpleNamespace(model_exists=AsyncMock(return_value=True))
    provider._is_initialized = True
    return provider


PROVIDERS = {
    "openai": (openai_provider, responses_reply, "gpt-6-luna"),
    "openai-compatible": (compatible_provider, openai_reply, "gemma-4-12b"),
    "azure-openai": (azure_provider, openai_reply, "gpt-4o-deployment"),
    "anthropic": (anthropic_provider, anthropic_reply, "claude-sonnet-4-5"),
    "google": (gemini_provider, gemini_reply, "gemini-3-flash"),
    "ollama": (ollama_provider, ollama_reply, "llama3.2"),
}


async def run_loop(name, script, max_steps=5):
    make, _, model = PROVIDERS[name]
    provider = make(script)
    ran = []

    async def call_model(messages, tools, tool_choice):
        return await provider.generate_response(
            LLMRequest(messages=messages, model=model, tools=tools, tool_choice=tool_choice, max_tokens=256)
        )

    async def run_tool(tool, arguments):
        ran.append((tool, arguments))
        return {"status": "success", "output": WEATHER_BY_CITY[arguments["city"]]}

    async def screen(text, call):
        return text

    result = await AgentRuntime(max_steps=max_steps).run_tool_loop(
        [LLMMessage(role="system", content="Answer briefly."), LLMMessage(role="user", content="Weather in Paris and Pune?")],
        [WEATHER], call_model, run_tool, screen,
    )
    return result, ran


def tool_result(city):
    return json.dumps({"status": "success", "output": WEATHER_BY_CITY[city]})


# ------------------------------------------------------------------ full conversations


@pytest.mark.parametrize("name", PROVIDERS)
async def test_parallel_calls_round_trip(name):
    _, reply, _ = PROVIDERS[name]
    script = Script(
        reply(calls=[("call_a", "Paris"), ("call_b", "Pune")]),
        reply("Paris is 12C and cloudy; Pune is 31C and sunny."),
    )

    result, ran = await run_loop(name, script)

    assert ran == [("get_weather", {"city": "Paris"}), ("get_weather", {"city": "Pune"})]
    assert result.response.content == "Paris is 12C and cloudy; Pune is 31C and sunny."
    assert result.steps == 2 and len(script.requests) == 2
    assert result.usage.total_tokens > 0
    CHECK_SECOND_REQUEST[name](script.bodies[1], result)


def _check_responses(body, result):
    system, user, reasoning, *calls, paris, pune = body["input"]
    assert (system["role"], user["role"]) == ("system", "user")
    # The reasoning goes back unchanged, ahead of the calls it led to.
    assert reasoning == {"type": "reasoning", "id": "rs_1", "summary": [], "encrypted_content": "gAAA"}
    assert [(c["type"], c["call_id"]) for c in calls] == [("function_call", "call_a"), ("function_call", "call_b")]
    assert paris == {"type": "function_call_output", "call_id": "call_a", "output": tool_result("Paris")}
    assert pune == {"type": "function_call_output", "call_id": "call_b", "output": tool_result("Pune")}
    assert body["tools"][0]["name"] == "get_weather"


def _check_openai(body, result):
    roles = [m["role"] for m in body["messages"]]
    assert roles == ["system", "user", "assistant", "tool", "tool"]
    assistant = body["messages"][2]
    assert assistant["content"] is None
    assert [c["id"] for c in assistant["tool_calls"]] == ["call_a", "call_b"]
    assert json.loads(assistant["tool_calls"][0]["function"]["arguments"]) == {"city": "Paris"}
    assert body["messages"][3] == {"role": "tool", "tool_call_id": "call_a", "content": tool_result("Paris")}
    assert body["messages"][4] == {"role": "tool", "tool_call_id": "call_b", "content": tool_result("Pune")}
    assert body["tools"][0]["function"]["name"] == "get_weather"


def _check_anthropic(body, result):
    assert body["system"] == "Answer briefly."
    assert [m["role"] for m in body["messages"]] == ["user", "assistant", "user"]
    assert body["messages"][1]["content"] == [
        {"type": "tool_use", "id": "call_a", "name": "get_weather", "input": {"city": "Paris"}},
        {"type": "tool_use", "id": "call_b", "name": "get_weather", "input": {"city": "Pune"}},
    ]
    # Both results in the one user turn that follows, as the API requires.
    assert body["messages"][2]["content"] == [
        {"type": "tool_result", "tool_use_id": "call_a", "content": tool_result("Paris")},
        {"type": "tool_result", "tool_use_id": "call_b", "content": tool_result("Pune")},
    ]


def _check_gemini(body, result):
    contents = body["contents"]
    assert [c["role"] for c in contents] == ["user", "model", "user"]
    calls = contents[1]["parts"]
    assert [p["functionCall"]["id"] for p in calls] == ["call_a", "call_b"]
    # The signature goes back unchanged on the part it came with, and only there.
    assert base64.b64decode(calls[0]["thoughtSignature"]) == SIGNATURE
    assert "thoughtSignature" not in calls[1]
    responses = [p["functionResponse"] for p in contents[2]["parts"]]
    assert [(r["id"], r["name"]) for r in responses] == [("call_a", "get_weather"), ("call_b", "get_weather")]
    assert responses[0]["response"] == {"status": "success", "output": "12C, cloudy"}
    assert body["systemInstruction"]["parts"][0]["text"] == "Answer briefly."


def _check_ollama(body, result):
    roles = [m["role"] for m in body["messages"]]
    assert roles == ["system", "user", "assistant", "tool", "tool"]
    assert body["messages"][2]["tool_calls"][1] == {"function": {"name": "get_weather", "arguments": {"city": "Pune"}}}
    assert body["messages"][3] == {"role": "tool", "content": tool_result("Paris"), "tool_name": "get_weather"}
    assert body["tools"][0]["function"]["name"] == "get_weather"
    # Ollama sends no ids; the runtime still tracks each call separately.
    assert [e["call_id"] for e in result.tool_executions] == ["call_0_get_weather", "call_1_get_weather"]


CHECK_SECOND_REQUEST = {
    "openai": _check_responses,
    "openai-compatible": _check_openai,
    "azure-openai": _check_openai,
    "anthropic": _check_anthropic,
    "google": _check_gemini,
    "ollama": _check_ollama,
}


async def test_azure_uses_an_api_version_that_has_tools():
    script = Script(openai_reply("hi"))
    await run_loop("azure-openai", script)
    url = script.requests[0].url
    assert url.path == "/openai/deployments/gpt-4o-deployment/chat/completions"
    assert url.params["api-version"] == AZURE_OPENAI_API_VERSION
    assert AZURE_OPENAI_API_VERSION >= "2024-02-01"  # first GA version with tools


# ------------------------------------------------------------------ last step: tools off


@pytest.mark.parametrize("name", PROVIDERS)
async def test_last_step_turns_tools_off(name):
    _, reply, _ = PROVIDERS[name]
    # The model keeps asking for tools; the second (last) call must forbid them.
    script = Script(reply(calls=[("call_a", "Paris")]), reply("Paris is 12C."))

    result, ran = await run_loop(name, script, max_steps=2)

    assert result.response.content == "Paris is 12C."
    assert len(ran) == 1
    body = script.bodies[1]
    if name in ("openai", "openai-compatible", "azure-openai"):
        assert body["tool_choice"] == "none"
    elif name == "anthropic":
        assert body["tool_choice"] == {"type": "none"}
    elif name == "google":
        assert body["toolConfig"] == {"functionCallingConfig": {"mode": "NONE"}}
    else:  # Ollama has no tool_choice: the tools are left out
        assert "tools" not in body


# ------------------------------------------------------------------ models without tools


UNSUPPORTED = {
    # OpenAI, for a model without function calling
    "openai": (400, {"error": {
        "message": "tools is not supported in this model. For a list of supported models, refer to "
                   "https://platform.openai.com/docs/guides/function-calling#models-supporting-function-calling.",
        "type": "invalid_request_error", "param": None, "code": None}}),
    # Azure OpenAI, with an api-version older than tools
    "azure-openai": (400, {"error": {
        "message": "Unrecognized request argument supplied: tools",
        "type": "invalid_request_error", "param": None, "code": None}}),
    "google": (400, {"error": {
        "code": 400, "message": "Function calling is not enabled for models/gemini-2.0-flash-thinking-exp",
        "status": "INVALID_ARGUMENT"}}),
    "ollama": (400, {"error": "registry.ollama.ai/library/gemma3:4b does not support tools"}),
}


@pytest.mark.parametrize("name", UNSUPPORTED)
async def test_model_without_tools_raises_tools_not_supported(name):
    make, _, model = PROVIDERS[name]
    provider = make(Script(UNSUPPORTED[name]))
    with pytest.raises(LLMToolsNotSupportedError):
        await provider.generate_response(
            LLMRequest(messages=[LLMMessage(role="user", content="hi")], model=model, tools=[WEATHER], max_tokens=64)
        )


async def test_openai_compatible_server_without_tool_parser():
    # vLLM behind an OpenAI provider with a custom base URL
    script = Script((400, {"object": "error", "type": "BadRequestError", "param": None, "code": 400,
                           "message": '"auto" tool choice requires --enable-auto-tool-choice and --tool-call-parser to be set'}))
    with pytest.raises(LLMToolsNotSupportedError):
        await compatible_provider(script).generate_response(
            LLMRequest(messages=[LLMMessage(role="user", content="hi")], model="qwen", tools=[WEATHER], tool_choice="auto")
        )


@pytest.mark.parametrize("message", [
    "Rate limit exceeded",
    "Invalid schema for function 'get_weather'",
    "connection reset",
])
def test_other_errors_are_not_tool_support_errors(message):
    assert not is_tools_unsupported_error(Exception(message))
