"""Structured output: the agent's output_schema on the wire, and the answer check."""

import json
from unittest.mock import AsyncMock, patch

import pytest

from shared.api.agent import AgentCreateRequest, AgentUpdateRequest
from shared.services.llm_providers.base import LLMMessage, LLMRequest
from shared.services.llm_providers.structured_output import (
    OutputSchemaError,
    check_output_schema,
    close_objects,
    is_strict_compatible,
    parse_structured_output,
    schema_name,
)

from .test_agent_runtime import _executor, _response, _tool_service
from .test_llm_tool_calling import (
    ANTHROPIC_TOOL_RESPONSE,
    OPENAI_TOOL_RESPONSE,
    _anthropic_provider,
    _gemini_provider,
    _ollama_provider,
    _openai_provider,
    _OllamaRecorder,
    _Recorder,
)

ORDER = {
    "type": "object",
    "properties": {
        "order_id": {"type": "string"},
        "items": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {"sku": {"type": "string"}, "qty": {"type": "integer"}},
                "required": ["sku", "qty"],
                "additionalProperties": False,
            },
        },
    },
    "required": ["order_id", "items"],
    "additionalProperties": False,
}
LOOSE = {"type": "object", "properties": {"order_id": {"type": "string"}, "note": {"type": "string"}}, "required": ["order_id"]}
GOOD_ANSWER = '{"order_id": "A-1", "items": [{"sku": "x", "qty": 2}]}'


def _request(schema, name=None):
    return LLMRequest(
        messages=[LLMMessage(role="user", content="Extract the order")],
        model="test-model",
        output_schema=schema,
        output_schema_name=name,
    )


# ------------------------------------------------------------ schema checks


class TestCheckOutputSchema:
    def test_accepts_object_schema(self):
        assert check_output_schema(ORDER) is ORDER

    @pytest.mark.parametrize("schema,message", [
        ([], "JSON Schema object"),
        ({"type": "string"}, '"type": "object"'),
        ({"type": "object", "properties": {"a": {"type": "nope"}}}, "not a valid JSON Schema"),
        ({"type": "object", "description": "x" * 40000}, "larger than"),
    ])
    def test_refuses_unusable_schemas(self, schema, message):
        with pytest.raises(OutputSchemaError, match=message):
            check_output_schema(schema)

    def test_agent_api_refuses_bad_schema_on_save(self):
        with pytest.raises(ValueError, match='"type": "object"'):
            AgentUpdateRequest(config={"output_schema": {"type": "array"}})
        with pytest.raises(ValueError):
            AgentCreateRequest(name="a", config={"output_schema": "nope"})
        assert AgentUpdateRequest(config={"output_schema": ORDER}).config["output_schema"] == ORDER
        assert AgentUpdateRequest(config={"temperature": 0.2}).config == {"temperature": 0.2}
        assert AgentUpdateRequest().config is None


def test_strict_compatible():
    assert is_strict_compatible(ORDER)
    assert not is_strict_compatible(LOOSE)  # optional "note", open object
    nested_open = json.loads(json.dumps(ORDER))
    del nested_open["properties"]["items"]["items"]["additionalProperties"]
    assert not is_strict_compatible(nested_open)


def test_close_objects_does_not_change_the_original():
    closed = close_objects(LOOSE)
    assert closed["additionalProperties"] is False
    assert "additionalProperties" not in LOOSE
    explicit = {"type": "object", "additionalProperties": {"type": "string"}}
    assert close_objects(explicit)["additionalProperties"] == {"type": "string"}


def test_schema_name():
    assert schema_name("Order extractor v2!") == "Order_extractor_v2_"
    assert schema_name("") == "response"
    assert len(schema_name("x" * 100)) == 64


class TestParseStructuredOutput:
    def test_valid(self):
        value, error = parse_structured_output(GOOD_ANSWER, ORDER)
        assert error is None and value["items"][0]["qty"] == 2

    def test_code_fence(self):
        value, error = parse_structured_output(f"```json\n{GOOD_ANSWER}\n```", ORDER)
        assert error is None and value["order_id"] == "A-1"

    def test_not_json(self):
        value, error = parse_structured_output("Sure! The order is A-1.", ORDER)
        assert value is None and "not valid JSON" in error

    def test_wrong_shape(self):
        value, error = parse_structured_output('{"order_id": "A-1", "items": [{"sku": "x", "qty": "two"}]}', ORDER)
        assert value is None and error.startswith("at items/0/qty:")

    def test_empty(self):
        assert parse_structured_output("", ORDER) == (None, "the answer was empty")


# ------------------------------------------------------------ on the wire


async def test_openai_sends_json_schema_response_format():
    recorder = _Recorder({**OPENAI_TOOL_RESPONSE, "choices": [
        {"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "content": GOOD_ANSWER}}
    ]})
    await _openai_provider(recorder).generate_response(_request(ORDER, "Order extractor"))
    assert recorder.body["response_format"] == {
        "type": "json_schema",
        "json_schema": {"name": "Order_extractor", "schema": ORDER, "strict": True},
    }


async def test_openai_loose_schema_is_sent_non_strict():
    recorder = _Recorder({**OPENAI_TOOL_RESPONSE, "choices": [
        {"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "content": '{"order_id": "1"}'}}
    ]})
    await _openai_provider(recorder).generate_response(_request(LOOSE))
    assert recorder.body["response_format"]["json_schema"]["strict"] is False
    assert recorder.body["response_format"]["json_schema"]["name"] == "response"


async def test_no_schema_sends_no_format_fields():
    recorder = _Recorder({**OPENAI_TOOL_RESPONSE, "choices": [
        {"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "content": "hi"}}
    ]})
    await _openai_provider(recorder).generate_response(_request(None))
    assert "response_format" not in recorder.body


async def test_anthropic_sends_output_config_format():
    recorder = _Recorder({**ANTHROPIC_TOOL_RESPONSE, "stop_reason": "end_turn",
                          "content": [{"type": "text", "text": '{"order_id": "1"}'}]})
    await _anthropic_provider(recorder).generate_response(_request(LOOSE))
    assert recorder.body["output_config"] == {"format": {"type": "json_schema", "schema": close_objects(LOOSE)}}


async def test_ollama_sends_format_schema():
    recorder = _OllamaRecorder({"model": "llama3.2", "message": {"role": "assistant", "content": GOOD_ANSWER},
                                "done": True, "done_reason": "stop"})
    await _ollama_provider(recorder).generate_response(_request(ORDER))
    assert recorder.bodies[0]["format"] == ORDER


async def test_gemini_sends_response_json_schema():
    bodies = []
    provider = _gemini_provider({
        "candidates": [{"content": {"role": "model", "parts": [{"text": GOOD_ANSWER}]}, "finishReason": "STOP"}],
        "usageMetadata": {"promptTokenCount": 10, "candidatesTokenCount": 3, "totalTokenCount": 13},
    }, bodies)
    await provider.generate_response(_request(ORDER))
    config = bodies[0]["generationConfig"]
    assert config["responseMimeType"] == "application/json"
    assert config.get("responseJsonSchema", config.get("response_json_schema")) == ORDER


# ------------------------------------------------------------ executor


def _structured_executor(*answers):
    executor, context, settings = _executor(provider="openai", native=True)
    agent = executor._get_agent.return_value
    agent.available_tools = []
    agent.config = {**agent.config, "output_schema": ORDER, "use_standard_response_format": True}
    executor.llm_service.generate_response = AsyncMock(side_effect=[_response(a, tokens=10) for a in answers])
    return executor, context, settings


async def test_executor_returns_parsed_answer():
    from shared.services.agent_executor import ExecutionStatus

    executor, context, settings = _structured_executor(GOOD_ANSWER)
    with patch("shared.services.agent_executor.get_settings", return_value=settings):
        result = await executor._execute_agent_logic(context)

    assert result.status == ExecutionStatus.COMPLETED
    assert result.output_data["structured"] == json.loads(GOOD_ANSWER)
    messages, agent_config = executor.llm_service.generate_response.call_args.args[:2]
    assert agent_config.output_schema == ORDER
    assert agent_config.output_schema_name == "Calc"
    system = messages[0]["content"]
    assert "RESPONSE FORMAT" in system and json.dumps(ORDER) in system
    assert "Standard Agent Communication Protocol" not in system  # the schema replaces SACP


async def test_executor_asks_again_once_when_answer_does_not_match():
    executor, context, settings = _structured_executor("Order A-1, two of x.", GOOD_ANSWER)
    with patch("shared.services.agent_executor.get_settings", return_value=settings):
        result = await executor._execute_agent_logic(context)

    assert result.output_data["structured"]["order_id"] == "A-1"
    assert result.tokens_used == 20
    retry_messages = executor.llm_service.generate_response.call_args_list[1].args[0]
    assert retry_messages[-2] == {"role": "assistant", "content": "Order A-1, two of x."}
    assert "did not match the required JSON Schema" in retry_messages[-1]["content"]


async def test_executor_fails_run_when_second_answer_does_not_match():
    from shared.services.agent_executor import ExecutionStatus

    executor, context, settings = _structured_executor("nope", '{"order_id": 5}')
    with patch("shared.services.agent_executor.get_settings", return_value=settings):
        result = await executor._execute_agent_logic(context)

    assert result.status == ExecutionStatus.FAILED
    assert "does not match the agent's output_schema" in result.error_message


async def test_executor_fails_run_with_invalid_stored_schema():
    from shared.services.agent_executor import ExecutionStatus

    executor, context, settings = _structured_executor(GOOD_ANSWER)
    executor._get_agent.return_value.config["output_schema"] = {"type": "string"}
    with patch("shared.services.agent_executor.get_settings", return_value=settings):
        result = await executor._execute_agent_logic(context)

    assert result.status == ExecutionStatus.FAILED
    assert "output_schema is invalid" in result.error_message
    executor.llm_service.generate_response.assert_not_called()


async def test_native_tool_loop_carries_schema_and_prompt_selection_does_not():
    # Native: every loop call gets the schema through agent_config.
    executor, context, settings = _executor(provider="openai", native=True)
    executor._get_agent.return_value.config["output_schema"] = ORDER
    executor.llm_service.generate = AsyncMock(side_effect=[
        _response(GOOD_ANSWER, tokens=10),
    ])
    with patch("shared.services.agent_executor.get_settings", return_value=settings), \
         patch("shared.services.tool_executor.ToolExecutorService", return_value=_tool_service(4)):
        result = await executor._execute_agent_logic(context)
    assert executor.llm_service.generate.call_args.args[1].output_schema == ORDER
    assert result.output_data["structured"]["order_id"] == "A-1"

    # Prompt-based: tool selection runs without the schema.
    executor, context, settings = _executor(provider="openai", native=False)
    executor._get_agent.return_value.config["output_schema"] = ORDER
    executor.llm_service.generate_response = AsyncMock(return_value=_response(GOOD_ANSWER))
    service = _tool_service(4)
    with patch("shared.services.agent_executor.get_settings", return_value=settings), \
         patch("shared.services.tool_executor.ToolExecutorService", return_value=service):
        await executor._execute_agent_logic(context)
    assert service.analyze_and_execute_tools.call_args.kwargs["agent_config"].output_schema is None
    assert executor.llm_service.generate_response.call_args.args[1].output_schema == ORDER


def test_workflow_node_schema_wins_and_bad_node_schema_is_ignored():
    from shared.services.agent_executor import AgentExecutorService

    pick = AgentExecutorService._output_schema
    assert pick({"output_schema": LOOSE}, {"output_schema": ORDER}) == ORDER
    # Node schemas used to be prompt-only: one the providers can't take is skipped.
    assert pick({"output_schema": LOOSE}, {"output_schema": {"type": "array"}}) == LOOSE
    assert pick({}, {"output_schema": {"type": "array"}}) is None
    assert pick({}, {}) is None
