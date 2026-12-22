"""Per-run model routing: fallback model and token budget (model_router.py)."""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import HTTPException

from shared.models.agent import AgentConfig
from shared.services.llm_providers.base import (
    LLMConnectionError,
    LLMRateLimitError,
    LLMToolsNotSupportedError,
    LLMValidationError,
)
from shared.services.model_router import (
    CostBudgetExceeded,
    CostUnknown,
    ModelRoutingConfigError,
    RunModels,
    TokenBudgetExceeded,
    check_routing_config,
    parse_cost_budget,
    parse_fallback_model,
    parse_token_budget,
    format_usd,
)

from .test_agent_runtime import _call, _executor, _response, _tool_service

PRIMARY = AgentConfig(name="a", model="gpt-4o", llm_provider="openai", temperature=0.1, max_tokens=500)
FALLBACK = PRIMARY.model_copy(update={"model": "claude-sonnet-5-5", "llm_provider": "anthropic"})


def _service(*outcomes):
    """LLM service whose generate/generate_response return or raise the outcomes in order."""
    service = MagicMock()
    service.generate = AsyncMock(side_effect=list(outcomes))
    service.generate_response = AsyncMock(side_effect=list(outcomes))
    return service


# ------------------------------------------------------------ config parsing


def test_parse_fallback_model():
    assert parse_fallback_model(None) is None
    assert parse_fallback_model({}) is None
    fb = parse_fallback_model({"llm_provider": "anthropic", "model_name": "claude-sonnet-5-5"})
    assert fb.label == "anthropic/claude-sonnet-5-5"
    for bad in ("gpt-4o", {"llm_provider": "openai"}, {"model_name": "x"}):
        with pytest.raises(ModelRoutingConfigError):
            parse_fallback_model(bad)


@pytest.mark.parametrize("value,expected", [(None, None), (0, None), ("", None), (5000, 5000), ("5000", 5000)])
def test_parse_token_budget(value, expected):
    assert parse_token_budget(value) == expected


@pytest.mark.parametrize("value", [-1, 1.5, True, "lots", 10**9])
def test_parse_token_budget_refuses(value):
    with pytest.raises(ModelRoutingConfigError):
        parse_token_budget(value)


def test_api_refuses_bad_routing_config():
    from shared.api.agent import _check_model_routing

    _check_model_routing(None)
    _check_model_routing({"max_total_tokens": 1000, "fallback_model": {"llm_provider": "ollama", "model_name": "llama3.2"}})
    with pytest.raises(HTTPException) as info:
        _check_model_routing({"max_total_tokens": "lots"})
    assert info.value.status_code == 422
    with pytest.raises(ModelRoutingConfigError):
        check_routing_config({"fallback_model": "llama3.2"})


# ------------------------------------------------------------ RunModels


async def test_no_fallback_passes_errors_through():
    models = RunModels(_service(LLMConnectionError("down", provider="openai")))
    with pytest.raises(LLMConnectionError):
        await models.generate_response([], PRIMARY, credentials={"api_key": "p"})


@pytest.mark.parametrize("error", [
    LLMConnectionError("down", provider="openai"),
    LLMRateLimitError("429", provider="openai"),
])
async def test_falls_back_and_stays_on_fallback(error):
    service = _service(error, _response("from fallback"), _response("still fallback"))
    models = RunModels(service, FALLBACK, {"api_key": "f"})

    first = await models.generate_response([{"role": "user", "content": "hi"}], PRIMARY, credentials={"api_key": "p"})
    second = await models.generate_response([{"role": "user", "content": "again"}], PRIMARY, credentials={"api_key": "p"})

    assert first.content == "from fallback" and second.content == "still fallback"
    calls = service.generate_response.call_args_list
    assert calls[0].args[1].model == "gpt-4o" and calls[0].kwargs["credentials"] == {"api_key": "p"}
    for call in calls[1:]:
        config = call.args[1]
        assert (config.llm_provider, config.model) == ("anthropic", "claude-sonnet-5-5")
        assert config.temperature == 0.1 and config.max_tokens == 500  # the caller's other settings stay
        assert call.kwargs["credentials"] == {"api_key": "f"}
    assert models.fallback["from"] == "openai/gpt-4o"
    assert models.fallback["to"] == "anthropic/claude-sonnet-5-5"


@pytest.mark.parametrize("error", [
    LLMValidationError("bad request", provider="openai"),
    LLMToolsNotSupportedError("no tools", provider="openai"),
    RuntimeError("bug"),
])
async def test_does_not_fall_back_on_request_errors(error):
    service = _service(error, _response("never"))
    models = RunModels(service, FALLBACK, {})
    with pytest.raises(type(error)):
        await models.generate([], PRIMARY, tools=[], tool_choice=None)
    assert models.fallback is None
    assert service.generate.await_count == 1


async def test_token_budget_counts_every_call_and_stops_the_next():
    service = _service(_response("a", tokens=60), _response("b", tokens=50), _response("c"))
    models = RunModels(service, max_total_tokens=100)

    await models.generate([], PRIMARY)
    await models.generate([], PRIMARY)  # starts at 60 < 100
    assert models.used_tokens == 110
    with pytest.raises(TokenBudgetExceeded, match="used 110 of its 100 tokens"):
        await models.generate_response([], PRIMARY)
    assert service.generate.await_count == 2 and service.generate_response.await_count == 0


def _priced(content, tokens, cost):
    response = _response(content, tokens=tokens)
    response.usage.cost = cost
    return response


async def test_run_cost_sums_every_call():
    models = RunModels(_service(_priced("a", 10, 0.002), _priced("b", 20, 0.003)))
    await models.generate([], PRIMARY)
    await models.generate([], PRIMARY)
    assert models.used_cost == pytest.approx(0.005)


async def test_run_cost_is_unknown_once_a_call_has_no_price():
    models = RunModels(_service(_priced("a", 10, 0.002), _response("b", tokens=20)))
    await models.generate([], PRIMARY)
    await models.generate([], PRIMARY)
    assert models.used_cost is None
    assert models.used_tokens == 30


async def test_executor_records_run_cost():
    executor, context, settings = _executor()
    executor.llm_service.generate = AsyncMock(side_effect=[
        _priced("", 10, 0.001).model_copy(update={"tool_calls": [_call(expression="2+2")], "finish_reason": "tool_calls"}),
        _priced("4", 15, 0.002),
    ])
    with patch("shared.services.agent_executor.get_settings", return_value=settings), \
         patch("shared.services.tool_executor.ToolExecutorService", return_value=_tool_service(4)):
        result = await executor._execute_agent_logic(context)
    assert result.tokens_used == 25
    assert result.cost == pytest.approx(0.003)


def test_other_attributes_come_from_the_service():
    service = MagicMock()
    service.get_request_statistics.return_value = {"n": 1}
    assert RunModels(service).get_request_statistics() == {"n": 1}


# ------------------------------------------------------------ executor


def _with_config(executor, **config):
    executor._get_agent.return_value.config.update(config)
    executor._model_credentials = AsyncMock(side_effect=lambda provider, model: {"api_key": f"{provider}-key"})


async def test_executor_native_loop_switches_to_fallback_mid_run():
    from shared.services.agent_executor import ExecutionStatus

    executor, context, settings = _executor()
    _with_config(executor, fallback_model={"llm_provider": "anthropic", "model_name": "claude-sonnet-5-5"})
    executor.llm_service.generate = AsyncMock(side_effect=[
        _response(calls=[_call(expression="2+2")], tokens=10),
        LLMRateLimitError("429 Too Many Requests", provider="openai"),
        _response("2+2 is 4.", tokens=15),
    ])
    with patch("shared.services.agent_executor.get_settings", return_value=settings), \
         patch("shared.services.tool_executor.ToolExecutorService", return_value=_tool_service(4)):
        result = await executor._execute_agent_logic(context)

    assert result.status == ExecutionStatus.COMPLETED
    assert result.output_data["content"] == "2+2 is 4."
    assert result.output_data["model_fallback"]["to"] == "anthropic/claude-sonnet-5-5"
    last = executor.llm_service.generate.call_args_list[-1]
    assert last.args[1].model == "claude-sonnet-5-5"
    assert last.kwargs["credentials"] == {"api_key": "anthropic-key"}


async def test_executor_fails_run_when_budget_is_used_up():
    from shared.services.agent_executor import ExecutionStatus

    executor, context, settings = _executor()
    _with_config(executor, max_total_tokens=10)
    with patch("shared.services.agent_executor.get_settings", return_value=settings), \
         patch("shared.services.tool_executor.ToolExecutorService", return_value=_tool_service(4)):
        result = await executor._execute_agent_logic(context)

    assert result.status == ExecutionStatus.FAILED
    assert "Token budget exceeded" in result.error_message
    assert executor.llm_service.generate.await_count == 1  # the second loop call never started


async def test_workflow_node_config_overrides_agent_routing():
    executor, context, settings = _executor()
    _with_config(executor, max_total_tokens=10)
    context.config["max_total_tokens"] = 1000
    with patch("shared.services.agent_executor.get_settings", return_value=settings), \
         patch("shared.services.tool_executor.ToolExecutorService", return_value=_tool_service(4)):
        result = await executor._execute_agent_logic(context)
    assert result.output_data["content"] == "2+2 is 4."
    assert "model_fallback" not in result.output_data


async def test_executor_refuses_invalid_routing_config():
    from shared.services.agent_executor import ExecutionStatus

    executor, context, settings = _executor()
    _with_config(executor, fallback_model="claude")
    with patch("shared.services.agent_executor.get_settings", return_value=settings):
        result = await executor._execute_agent_logic(context)
    assert result.status == ExecutionStatus.FAILED
    assert "fallback_model" in result.error_message


async def test_prompt_based_tool_selection_uses_the_run_models():
    executor, context, settings = _executor(provider="openai", native=False)
    _with_config(executor, max_total_tokens=1000)
    service = _tool_service(4)
    with patch("shared.services.agent_executor.get_settings", return_value=settings), \
         patch("shared.services.tool_executor.ToolExecutorService", return_value=service) as cls:
        await executor._execute_agent_logic(context)
    assert isinstance(cls.call_args.kwargs["llm_service"], RunModels)


# ------------------------------------------------------------ cost budget


@pytest.mark.parametrize("value,expected", [
    (None, None), ("", None), (0, None), ("0", None), (0.5, 0.5), ("0.50", 0.5), (2, 2.0),
])
def test_parse_cost_budget(value, expected):
    assert parse_cost_budget(value) == expected


@pytest.mark.parametrize("value", [-1, True, False, "lots", "nan", float("inf"), 10**6, [1]])
def test_parse_cost_budget_refuses(value):
    with pytest.raises(ModelRoutingConfigError):
        parse_cost_budget(value)


def test_format_usd():
    assert [format_usd(v) for v in (0, 0.5, 0.015, 0.00012, 12)] == ["$0.00", "$0.50", "$0.015", "$0.00012", "$12.00"]


def test_cost_budget_needs_priced_models():
    gemma = {"llm_provider": "openai", "model_name": "gemma-4-12b"}
    check_routing_config({**gemma, "max_total_tokens": 1000})
    check_routing_config({"max_cost_usd": 0.5, "llm_provider": "Google Gemini", "model_name": "gemini-2.5-pro",
                          "fallback_model": {"llm_provider": "ollama", "model_name": "llama3.2"}})
    with pytest.raises(ModelRoutingConfigError, match="openai/gemma-4-12b has none"):
        check_routing_config({**gemma, "max_cost_usd": 0.5})
    with pytest.raises(ModelRoutingConfigError, match="openai/gemma-4-12b has none"):
        check_routing_config({"max_cost_usd": 0.5, "llm_provider": "openai", "model_name": "gpt-4o",
                              "fallback_model": gemma})


async def test_cost_budget_stops_the_next_call():
    service = _service(_priced("a", 10, 0.006), _priced("b", 10, 0.006), _priced("c", 10, 0.006))
    models = RunModels(service, max_cost_usd=0.01)
    await models.generate([], PRIMARY)
    await models.generate([], PRIMARY)  # starts at $0.006
    with pytest.raises(CostBudgetExceeded, match=r"used \$0.012 of its \$0.01"):
        await models.generate_response([], PRIMARY)
    assert service.generate_response.await_count == 0


async def test_cost_budget_refuses_unpriced_model_before_calling_it():
    service = _service(_response("never"))
    models = RunModels(service, max_cost_usd=1)
    with pytest.raises(CostUnknown):
        await models.generate([], PRIMARY.model_copy(update={"model": "gemma-4-12b"}))
    assert service.generate.await_count == 0


async def test_cost_budget_refuses_unpriced_fallback():
    service = _service(LLMConnectionError("down", provider="openai"), _response("never"))
    models = RunModels(service, FALLBACK.model_copy(update={"model": "claude-unknown"}), {}, max_cost_usd=1)
    with pytest.raises(CostUnknown):
        await models.generate([], PRIMARY)
    assert service.generate.await_count == 1


async def test_cost_budget_stops_after_a_call_without_cost():
    models = RunModels(_service(_response("no usage"), _response("never")), max_cost_usd=1)
    await models.generate([], PRIMARY)
    with pytest.raises(CostUnknown):
        await models.generate([], PRIMARY)


async def test_spending_before_a_pause_counts():
    before = RunModels(_service(_priced("a", 60, 0.02)))
    await before.generate([], PRIMARY)

    for budget, error in (({"max_total_tokens": 50}, TokenBudgetExceeded), ({"max_cost_usd": 0.01}, CostBudgetExceeded)):
        after = RunModels(_service(_response("never")), **budget)
        after.add_spent(before.spent())
        with pytest.raises(error):
            await after.generate([], PRIMARY)


async def test_executor_fails_run_over_cost_budget_and_records_what_it_spent():
    from shared.services.agent_executor import ExecutionStatus

    executor, context, settings = _executor()
    _with_config(executor, llm_provider="openai", model_name="gpt-4o", max_cost_usd=0.001)
    executor.llm_service.generate = AsyncMock(side_effect=[
        _priced("", 10, 0.002).model_copy(update={"tool_calls": [_call(expression="2+2")], "finish_reason": "tool_calls"}),
        _priced("never", 15, 0.002),
    ])
    with patch("shared.services.agent_executor.get_settings", return_value=settings), \
         patch("shared.services.tool_executor.ToolExecutorService", return_value=_tool_service(4)):
        result = await executor._execute_agent_logic(context)
    assert result.status == ExecutionStatus.FAILED
    assert "Cost budget exceeded" in result.error_message
    assert (result.tokens_used, result.cost) == (10, 0.002)
    assert executor.llm_service.generate.await_count == 1


async def test_replayed_run_counts_what_it_spent_before_the_approval():
    executor, context, settings = _executor(provider="openai", native=False)
    _with_config(executor, llm_provider="openai", model_name="gpt-4o", max_cost_usd=0.01)
    with patch("shared.services.agent_executor.get_settings", return_value=settings), \
         patch("shared.services.tool_executor.ToolExecutorService", return_value=_tool_service(4)):
        result = await executor._execute_agent_logic(
            context, resume_state={"mode": "replay", "spent": {"tokens": 40, "cost": 0.02}}
        )
    assert "Cost budget exceeded" in result.error_message
    assert result.tokens_used == 40
