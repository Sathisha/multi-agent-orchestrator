"""What the OpenAI and Anthropic adapters send to current models, and how they read the answers.

Real SDK clients over an httpx MockTransport, so the JSON on the wire is checked.
"""

import json

import httpx
import httpx2
import pytest

from shared.services.agent_runtime import _LoopState
from shared.services.llm_providers.anthropic_provider import accepts_temperature
from shared.services.llm_providers.base import LLMError, LLMMessage, LLMRequest, LLMResponse, LLMUsage, raise_if_no_answer
from shared.services.llm_providers.openai_provider import is_reasoning_model
from shared.services.model_router import RunModels

from .test_model_router import FALLBACK, PRIMARY
from .test_native_tool_conversations import (
    WEATHER,
    Script,
    anthropic_provider,
    anthropic_reply,
    compatible_provider,
    openai_provider,
    openai_reply,
    responses_reply,
)

pytestmark = pytest.mark.asyncio


def _request(model, **kwargs):
    return LLMRequest(messages=[LLMMessage(role="user", content="hi")], model=model, temperature=0.2,
                      max_tokens=500, **kwargs)


def _with(reply, **changes):
    return 200, {**reply[1], **changes}


# ---------------------------------------------------------------- OpenAI


async def test_openai_reasoning_model_request():
    script = Script(responses_reply("hello"))
    response = await openai_provider(script).generate_response(_request("gpt-6-luna", tools=[WEATHER]))

    assert script.requests[0].url.path == "/v1/responses"
    body = script.bodies[0]
    assert body["max_output_tokens"] == 500 and "max_tokens" not in body
    assert "temperature" not in body
    assert body["store"] is False and body["include"] == ["reasoning.encrypted_content"]
    assert body["tools"][0]["strict"] is False  # else optional arguments could become required
    assert (response.content, response.finish_reason, response.usage.total_tokens) == ("hello", "stop", 99)
    assert response.usage.cost == pytest.approx((82 * 0.10 + 17 * 0.50) / 1_000_000)


async def test_openai_gpt4_still_gets_its_temperature():
    script = Script(responses_reply("hello"))
    await openai_provider(script).generate_response(_request("gpt-4o"))
    assert script.bodies[0]["temperature"] == 0.2
    assert "include" not in script.bodies[0]


async def test_openai_compatible_server_keeps_chat_completions():
    script = Script(openai_reply("hello"))
    await compatible_provider(script).generate_response(_request("gemma-4-12b"))
    assert script.requests[0].url.path == "/v1/chat/completions"
    assert script.bodies[0]["max_tokens"] == 500 and script.bodies[0]["temperature"] == 0.2


async def test_openai_output_schema_goes_in_text_format():
    schema = {"type": "object", "properties": {"a": {"type": "string"}}, "required": ["a"], "additionalProperties": False}
    script = Script(responses_reply('{"a": "b"}'))
    await openai_provider(script).generate_response(_request("gpt-6-luna", output_schema=schema))
    assert script.bodies[0]["text"] == {
        "format": {"type": "json_schema", "name": "response", "schema": schema, "strict": True}
    }


async def test_openai_cut_off_response_runs_no_calls():
    reply = _with(responses_reply(calls=[("call_a", "Paris")]), status="incomplete",
                  incomplete_details={"reason": "max_output_tokens"})
    response = await openai_provider(Script(reply)).generate_response(_request("gpt-6-luna", tools=[WEATHER]))
    assert response.tool_calls == [] and response.finish_reason == "length"


async def test_openai_failed_response_raises():
    reply = _with(responses_reply(), status="failed", error={"code": "server_error", "message": "try later"})
    with pytest.raises(LLMError, match="try later"):
        await openai_provider(Script(reply)).generate_response(_request("gpt-6-luna"))


async def test_openai_refusal():
    reply = _with(responses_reply(), output=[
        {"type": "message", "id": "m", "role": "assistant", "status": "completed",
         "content": [{"type": "refusal", "refusal": "I can't help with that."}]}])
    response = await openai_provider(Script(reply)).generate_response(_request("gpt-6-luna"))
    assert response.finish_reason == "refusal"


async def test_openai_streams_text():
    events = [
        {"type": "response.output_text.delta", "delta": "Hel", "item_id": "m", "output_index": 0, "content_index": 0},
        {"type": "response.output_text.delta", "delta": "lo", "item_id": "m", "output_index": 0, "content_index": 0},
    ]
    sse = "".join(f"event: {e['type']}\ndata: {json.dumps(e)}\n\n" for e in events)

    def handler(request):
        return httpx.Response(200, text=sse, headers={"content-type": "text/event-stream"})

    chunks = [c async for c in openai_provider(handler).stream_response(_request("gpt-6-luna"))]
    assert chunks == ["Hel", "lo"]


@pytest.mark.parametrize("model,reasons", [
    ("gpt-6-luna", True), ("gpt-5.4-mini", True), ("o3", True), ("gpt-7", True),
    ("gpt-4o", False), ("gpt-4.1-mini", False), ("gpt-3.5-turbo", False), ("ft:gpt-4o-mini:org::id", False),
])
async def test_which_openai_models_reason(model, reasons):
    assert is_reasoning_model(model) is reasons


# ---------------------------------------------------------------- Anthropic


@pytest.mark.parametrize("model,takes", [
    ("claude-opus-4-7", False), ("claude-opus-4-8", False), ("claude-sonnet-5", False),
    ("claude-sonnet-5-6", False), ("claude-haiku-5-5", False), ("claude-fable-5-2", False), ("claude-new-6", False),
    ("claude-opus-4-6", True), ("claude-sonnet-4-6", True), ("claude-haiku-4-5", True),
    ("claude-haiku-4-5-20251001", True), ("claude-opus-4-20250514", True), ("claude-3-haiku-20240307", True),
])
async def test_temperature_only_for_claude_models_that_take_it(model, takes):
    assert accepts_temperature(model) is takes
    script = Script(anthropic_reply("hello"))
    await anthropic_provider(script).generate_response(_request(model))
    assert script.bodies[0].get("temperature") == (0.2 if takes else None)
    assert script.requests[0].headers["anthropic-version"] == "2023-06-01"  # later versions reject temperature


async def test_anthropic_streams_text_with_temperature():
    message = {**anthropic_reply()[1], "stop_reason": None}
    events = [
        {"type": "message_start", "message": message},
        {"type": "content_block_start", "index": 0, "content_block": {"type": "text", "text": ""}},
        {"type": "content_block_delta", "index": 0, "delta": {"type": "text_delta", "text": "Hel"}},
        {"type": "content_block_delta", "index": 0, "delta": {"type": "text_delta", "text": "lo"}},
        {"type": "content_block_stop", "index": 0},
        {"type": "message_delta", "delta": {"stop_reason": "end_turn", "stop_sequence": None}, "usage": {"output_tokens": 2}},
        {"type": "message_stop"},
    ]
    sse = "".join(f"event: {e['type']}\ndata: {json.dumps(e)}\n\n" for e in events)
    bodies = []

    def handler(request):
        bodies.append(json.loads(request.content))
        return httpx2.Response(200, text=sse, headers={"content-type": "text/event-stream"})

    chunks = [c async for c in anthropic_provider(handler).stream_response(_request("claude-sonnet-4-6"))]
    assert chunks == ["Hel", "lo"]
    assert bodies[0]["temperature"] == 0.2


THINKING = {"type": "thinking", "thinking": "", "signature": "c2ln"}


async def test_anthropic_thinking_goes_back_with_the_tool_results():
    first = anthropic_reply(calls=[("toolu_1", "Paris")])
    first[1]["content"].insert(0, THINKING)
    script = Script(first, anthropic_reply("12C"), anthropic_reply("12C"))
    provider = anthropic_provider(script)
    response = await provider.generate_response(_request("claude-sonnet-5-6", tools=[WEATHER]))

    turn = LLMMessage(role="assistant", content=response.content, tool_calls=response.tool_calls,
                      provider_state=response.provider_state)
    # A run that waits for a tool approval is stored as JSON in between.
    turn = _LoopState.from_checkpoint(_LoopState(transcript=[turn]).to_checkpoint()).transcript[0]
    messages = [LLMMessage(role="user", content="hi"), turn,
                LLMMessage(role="tool", tool_call_id="toolu_1", content="12C")]

    await provider.generate_response(LLMRequest(messages=messages, model="claude-sonnet-5-6", tools=[WEATHER]))
    assert script.bodies[1]["messages"][1]["content"] == first[1]["content"]

    # Another model (the run's fallback) doesn't get it.
    await provider.generate_response(LLMRequest(messages=messages, model="claude-haiku-5-5", tools=[WEATHER]))
    assert [b["type"] for b in script.bodies[2]["messages"][1]["content"]] == ["tool_use"]


@pytest.mark.parametrize("stop_reason", ["max_tokens", "refusal", "schema_enforcement_failed"])
async def test_anthropic_cut_off_response_runs_no_calls(stop_reason):
    reply = _with(anthropic_reply(calls=[("toolu_1", "Paris")]), stop_reason=stop_reason)
    response = await anthropic_provider(Script(reply)).generate_response(_request("claude-sonnet-5-6", tools=[WEATHER]))
    assert response.tool_calls == [] and response.finish_reason == stop_reason


async def test_anthropic_checks_use_the_models_endpoint():
    models = 200, {"data": [
        {"type": "model", "id": i, "display_name": i, "created_at": "2026-10-07T00:00:00Z"}
        for i in ("claude-sonnet-5-6", "claude-haiku-5-5")
    ], "has_more": False, "first_id": None, "last_id": None}
    script = Script(models, models, models)
    provider = anthropic_provider(script)

    assert await provider.validate_credentials() is True
    assert await provider.get_available_models() == ["claude-haiku-5-5", "claude-sonnet-5-6"]
    health = await provider.health_check()
    assert (health["status"], health["available_models"]) == ("healthy", 2)
    assert {(r.method, r.url.path) for r in script.requests} == {("GET", "/v1/models")}


async def test_anthropic_bad_key_is_not_valid():
    script = Script((401, {"type": "error", "error": {"type": "authentication_error", "message": "invalid x-api-key"}}))
    assert await anthropic_provider(script).validate_credentials() is False


# ---------------------------------------------------------------- no answer


def _response(content="", finish_reason="stop", tokens=500):
    return LLMResponse(content=content, model="m", usage=LLMUsage(total_tokens=tokens, cost=0.001),
                       finish_reason=finish_reason, response_time_ms=1, provider="p")


@pytest.mark.parametrize("content,finish_reason,error", [
    ("", "length", "raise it"), ("", "max_tokens", "raise it"), ("partial", "refusal", "declined"),
    ("cut off here", "max_tokens", None), ("", "stop", None),
])
async def test_raise_if_no_answer(content, finish_reason, error):
    if error is None:
        raise_if_no_answer(_response(content, finish_reason))
    else:
        with pytest.raises(LLMError, match=error):
            raise_if_no_answer(_response(content, finish_reason))


async def test_run_without_an_answer_moves_to_the_fallback_and_counts_both_calls():
    class Service:
        async def generate(self, messages, config, **kwargs):
            return _response(finish_reason="max_tokens") if config.model == PRIMARY.model else _response("hello")

    models = RunModels(Service(), FALLBACK, {})
    assert (await models.generate([], PRIMARY)).content == "hello"
    assert models.used_tokens == 1000 and models.used_cost == pytest.approx(0.002)
    assert "max_tokens" in models.fallback["reason"]
