"""OpenTelemetry spans for chains, agents, model calls, tools and MCP."""

import logging
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from opentelemetry.trace import StatusCode

from shared.core import tracing
from shared.services import mcp_client
from shared.services.mcp_client import MCPServerConfig

# Reuse the real MCP test servers.
from tests.unit.test_mcp_client import _row, http_server  # noqa: F401

EXPORTER = InMemorySpanExporter()


def _install_test_provider():
    provider = trace.get_tracer_provider()
    if not isinstance(provider, TracerProvider):
        provider = TracerProvider()
        trace.set_tracer_provider(provider)
    provider.add_span_processor(SimpleSpanProcessor(EXPORTER))


_install_test_provider()


@pytest.fixture(autouse=True)
def spans(monkeypatch):
    monkeypatch.setenv("OUTBOUND_ALLOWED_PRIVATE_HOSTS", "127.0.0.1")
    EXPORTER.clear()
    yield EXPORTER
    EXPORTER.clear()


def _by_name(exporter, prefix):
    return [s for s in exporter.get_finished_spans() if s.name.startswith(prefix)]


async def test_chat_span_records_model_and_usage(spans):
    from shared.models.agent import AgentConfig
    from shared.services.llm_providers.base import LLMResponse, LLMUsage
    from shared.services.llm_service import LLMService

    service = LLMService.__new__(LLMService)
    response = LLMResponse(
        content="hi", model="gpt-x-2026", finish_reason="stop", response_time_ms=5, provider="openai",
        usage=LLMUsage(prompt_tokens=11, completion_tokens=7, total_tokens=18),
    )
    service._generate = AsyncMock(return_value=response)
    config = AgentConfig(name="a", model="gpt-x", llm_provider="openai", temperature=0.2, max_tokens=100)

    assert await service.generate([], config) is response

    [span] = _by_name(spans, "chat")
    assert span.name == "chat gpt-x"
    assert span.kind == trace.SpanKind.CLIENT
    attrs = span.attributes
    assert attrs["gen_ai.operation.name"] == "chat"
    assert attrs["gen_ai.provider.name"] == "openai"
    assert attrs["gen_ai.request.model"] == "gpt-x"
    assert attrs["gen_ai.request.temperature"] == 0.2
    assert attrs["gen_ai.response.model"] == "gpt-x-2026"
    assert attrs["gen_ai.usage.input_tokens"] == 11
    assert attrs["gen_ai.usage.output_tokens"] == 7
    assert attrs["gen_ai.response.finish_reasons"] == ("stop",)


async def test_chat_span_records_errors(spans):
    from shared.models.agent import AgentConfig
    from shared.services.llm_service import LLMService

    service = LLMService.__new__(LLMService)
    service._generate = AsyncMock(side_effect=TimeoutError("slow"))
    with pytest.raises(TimeoutError):
        await service.generate([], AgentConfig(name="a", model="m", llm_provider="ollama"))

    [span] = _by_name(spans, "chat")
    assert span.status.status_code == StatusCode.ERROR
    assert span.attributes["error.type"] == "TimeoutError"


async def test_agent_span_marks_failed_runs(spans):
    from shared.services.agent_executor import AgentExecutionResult, AgentExecutorService, ExecutionStatus

    executor = AgentExecutorService.__new__(AgentExecutorService)
    executor._execute_agent_logic_traced = AsyncMock(return_value=AgentExecutionResult(
        execution_id="e1", status=ExecutionStatus.BLOCKED, error_message="blocked by guardrails", tokens_used=0,
    ))
    context = SimpleNamespace(agent_id="agent-1", execution_id="e1", session_id="s1", step_timeout_seconds=None)

    result = await executor._execute_agent_logic(context)

    assert result.status == ExecutionStatus.BLOCKED
    [span] = _by_name(spans, "invoke_agent")
    assert span.attributes["gen_ai.operation.name"] == "invoke_agent"
    assert span.attributes["gen_ai.agent.id"] == "agent-1"
    assert span.attributes["gen_ai.conversation.id"] == "s1"
    assert span.attributes["app.execution.status"] == "blocked"
    assert span.status.status_code == StatusCode.ERROR


async def test_spans_nest_workflow_agent_chat(spans):
    with tracing.workflow_span("chain-1", "Support triage", "x1"):
        with tracing.agent_span("agent-1", "Classifier", "e1"):
            with tracing.chat_span("anthropic", "claude-x"):
                pass
            with tracing.tool_span("search", "t1", "custom"):
                pass

    finished = {s.name: s for s in spans.get_finished_spans()}
    workflow = finished["invoke_workflow Support triage"]
    agent = finished["invoke_agent Classifier"]
    assert agent.parent.span_id == workflow.context.span_id
    assert finished["chat claude-x"].parent.span_id == agent.context.span_id
    tool = finished["execute_tool search"]
    assert tool.parent.span_id == agent.context.span_id
    assert tool.attributes["gen_ai.tool.type"] == "function"
    assert {s.context.trace_id for s in finished.values()} == {workflow.context.trace_id}


async def test_chain_execution_span(spans):
    from shared.models.chain import ChainExecutionStatus
    from shared.services.chain_orchestrator import ChainOrchestratorService

    orchestrator = ChainOrchestratorService.__new__(ChainOrchestratorService)
    execution = SimpleNamespace(id="x1", chain_id="chain-1", execution_name="nightly", status=ChainExecutionStatus.RUNNING)

    async def run(*_args):
        execution.status = ChainExecutionStatus.FAILED

    orchestrator._run_execution_logic_traced = run
    await orchestrator._run_execution_logic(MagicMock(), execution, [], [], {}, 5)

    [span] = _by_name(spans, "invoke_workflow")
    assert span.name == "invoke_workflow nightly"
    assert span.attributes["app.chain.id"] == "chain-1"
    assert span.status.status_code == StatusCode.ERROR


async def test_mcp_call_joins_the_tool_span(spans, http_server):  # noqa: F811
    config = MCPServerConfig.from_server(_row(http_server.url, http_server.transport))
    with tracing.tool_span("calc_add", "t1", "mcp_server"):
        output = await mcp_client.call_tool(config, "add", {"a": 1, "b": 2})
    assert output["content"] == "3"

    finished = spans.get_finished_spans()
    [tool] = [s for s in finished if s.name == "execute_tool calc_add"]
    assert tool.attributes["gen_ai.tool.type"] == "extension"
    sdk_spans = [s for s in finished if s is not tool and s.context.trace_id == tool.context.trace_id]
    assert sdk_spans, "the MCP SDK should add client spans to the same trace"


def test_log_records_carry_trace_ids():
    from shared.logging.structured_logging import CorrelationFilter

    record = logging.LogRecord("x", logging.INFO, __file__, 1, "msg", None, None)
    with tracing.genai_span("op", "chat") as span:
        CorrelationFilter().filter(record)
    assert record.trace_id == format(span.get_span_context().trace_id, "032x")
    assert record.span_id == format(span.get_span_context().span_id, "016x")


def test_setup_tracing_is_off_by_default(monkeypatch):
    calls = []
    monkeypatch.setattr(tracing.trace, "set_tracer_provider", calls.append)
    monkeypatch.setattr(tracing, "_provider", None)
    settings = SimpleNamespace(tracing=SimpleNamespace(enabled=False))
    assert tracing.setup_tracing(settings) is False
    assert calls == []


def test_setup_tracing_installs_a_provider(monkeypatch):
    calls = []
    monkeypatch.setattr(tracing.trace, "set_tracer_provider", calls.append)
    monkeypatch.setattr(tracing, "_provider", None)
    settings = SimpleNamespace(
        tracing=SimpleNamespace(enabled=True, exporter="otlp", sample_ratio=0.5),
        service_name="svc", version="1.2.3", environment="test",
    )
    assert tracing.setup_tracing(settings) is True
    [provider] = calls
    assert provider.resource.attributes["service.name"] == "svc"
    tracing.shutdown_tracing()
    assert tracing._provider is None
