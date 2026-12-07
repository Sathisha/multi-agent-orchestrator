"""OpenTelemetry tracing for agent runs.

Off unless ``TRACING_ENABLED=true``. When on, spans go to an OTLP collector
(``OTEL_EXPORTER_OTLP_ENDPOINT``, default ``http://localhost:4317``) or, with
``TRACING_EXPORTER=console``, to stdout.

Span names and attributes follow the OpenTelemetry GenAI semantic
conventions:

* ``invoke_workflow {chain}`` for a chain run
* ``invoke_agent {agent}`` for an agent run
* ``chat {model}`` for every model call
* ``execute_tool {tool}`` for every tool run

The MCP SDK adds its own client spans under ``execute_tool`` and passes the
trace context to MCP servers in ``_meta``, so a traced MCP server joins the
same trace.

Prompts, model output and tool arguments are never recorded: spans carry
ids, names, models, token counts, durations and error types only.
"""

from __future__ import annotations

import logging
from contextlib import contextmanager
from typing import Any, Iterator, Optional

from opentelemetry import trace
from opentelemetry.trace import Span, SpanKind, Status, StatusCode

logger = logging.getLogger(__name__)

TRACER_NAME = "multi_agent_orchestrator"

_provider = None  # the SDK TracerProvider we installed, if any


def setup_tracing(settings: Any) -> bool:
    """Install a TracerProvider from settings. Returns True if tracing is on."""
    global _provider
    config = settings.tracing
    if not config.enabled or _provider is not None:
        return _provider is not None

    from opentelemetry.sdk.resources import Resource
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import BatchSpanProcessor, ConsoleSpanExporter
    from opentelemetry.sdk.trace.sampling import ParentBased, TraceIdRatioBased

    resource = Resource.create({
        "service.name": settings.service_name,
        "service.version": settings.version,
        "deployment.environment.name": settings.environment,
    })
    provider = TracerProvider(resource=resource, sampler=ParentBased(TraceIdRatioBased(config.sample_ratio)))
    if config.exporter == "console":
        exporter = ConsoleSpanExporter()
    else:
        from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import OTLPSpanExporter

        exporter = OTLPSpanExporter()  # endpoint and headers from the standard OTEL_* variables
    provider.add_span_processor(BatchSpanProcessor(exporter))
    trace.set_tracer_provider(provider)
    _provider = provider
    logger.info("OpenTelemetry tracing enabled (exporter=%s, sample_ratio=%s)", config.exporter, config.sample_ratio)
    return True


def shutdown_tracing() -> None:
    """Flush and stop the exporter."""
    global _provider
    if _provider is not None:
        _provider.shutdown()
        _provider = None


def get_tracer():
    return trace.get_tracer(TRACER_NAME)


def current_trace_ids() -> Optional[tuple[str, str]]:
    """(trace_id, span_id) of the current span as hex, or None."""
    ctx = trace.get_current_span().get_span_context()
    if not ctx.is_valid:
        return None
    return format(ctx.trace_id, "032x"), format(ctx.span_id, "016x")


def _set(span: Span, attributes: dict) -> None:
    for key, value in attributes.items():
        if value is None:
            continue
        if isinstance(value, (str, bool, int, float)):
            span.set_attribute(key, value)
        elif isinstance(value, (list, tuple)):
            span.set_attribute(key, [str(v) for v in value])
        else:
            span.set_attribute(key, str(value))


def record_error(span: Span, exc: BaseException) -> None:
    span.set_attribute("error.type", type(exc).__qualname__)
    span.set_status(Status(StatusCode.ERROR, str(exc)[:200]))


@contextmanager
def genai_span(name: str, operation: str, kind: SpanKind = SpanKind.INTERNAL, **attributes: Any) -> Iterator[Span]:
    """A GenAI span. Exceptions are recorded and re-raised."""
    with get_tracer().start_as_current_span(name, kind=kind, record_exception=False, set_status_on_exception=False) as span:
        _set(span, {"gen_ai.operation.name": operation, **attributes})
        try:
            yield span
        except BaseException as exc:
            record_error(span, exc)
            raise


def workflow_span(chain_id: Any, chain_name: Optional[str], execution_id: Any):
    return genai_span(
        f"invoke_workflow {chain_name or chain_id}",
        "invoke_workflow",
        **{"gen_ai.workflow.name": chain_name, "app.chain.id": str(chain_id), "app.execution.id": str(execution_id)},
    )


def agent_span(agent_id: Any, agent_name: Optional[str], execution_id: Any, session_id: Optional[str] = None,
               provider: Optional[str] = None, model: Optional[str] = None):
    return genai_span(
        f"invoke_agent {agent_name or agent_id}",
        "invoke_agent",
        **{
            "gen_ai.agent.id": str(agent_id),
            "gen_ai.agent.name": agent_name,
            "gen_ai.conversation.id": session_id,
            "gen_ai.provider.name": provider,
            "gen_ai.request.model": model,
            "app.execution.id": str(execution_id),
        },
    )


def chat_span(provider: Optional[str], model: Optional[str], tool_count: int = 0, **request: Any):
    return genai_span(
        f"chat {model}" if model else "chat",
        "chat",
        kind=SpanKind.CLIENT,
        **{
            "gen_ai.provider.name": provider,
            "gen_ai.request.model": model,
            "app.request.tool_count": tool_count or None,
            **{f"gen_ai.request.{k}": v for k, v in request.items()},
        },
    )


def record_chat_response(span: Span, response: Any) -> None:
    usage = getattr(response, "usage", None)
    _set(span, {
        "gen_ai.response.model": getattr(response, "model", None),
        "gen_ai.response.finish_reasons": [response.finish_reason] if getattr(response, "finish_reason", None) else None,
        "gen_ai.usage.input_tokens": getattr(usage, "prompt_tokens", None),
        "gen_ai.usage.output_tokens": getattr(usage, "completion_tokens", None),
        "app.response.tool_call_count": len(getattr(response, "tool_calls", None) or []) or None,
    })


def tool_span(tool_name: str, tool_id: Any = None, tool_type: Optional[str] = None, call_id: Optional[str] = None):
    return genai_span(
        f"execute_tool {tool_name}",
        "execute_tool",
        **{
            "gen_ai.tool.name": tool_name,
            "gen_ai.tool.call.id": call_id,
            "gen_ai.tool.type": {"mcp_server": "extension", "datastore": "datastore"}.get(tool_type or "", "function"),
            "app.tool.id": str(tool_id) if tool_id else None,
            "app.tool.kind": tool_type,
        },
    )
