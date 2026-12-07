# Tracing

The backend can export [OpenTelemetry](https://opentelemetry.io) traces for every chain run,
agent run, model call and tool call. It is off by default.

## Turn it on

```bash
TRACING_ENABLED=true
OTEL_EXPORTER_OTLP_ENDPOINT=http://otel-collector:4317   # any OTLP/gRPC collector
```

Any backend that accepts OTLP works: Jaeger, Grafana Tempo, Honeycomb, Langfuse, Arize Phoenix
and others. For a quick local look, run Jaeger and point the backend at it:

```bash
docker run -d --name jaeger --network <compose network> -p 16686:16686 jaegertracing/jaeger:latest
# OTEL_EXPORTER_OTLP_ENDPOINT=http://jaeger:4317, then open http://localhost:16686
```

`TRACING_EXPORTER=console` prints spans to the backend log instead, which helps when debugging.
`TRACING_SAMPLE_RATIO` keeps a share of new traces (1.0 keeps all).

## What a trace looks like

Spans follow the OpenTelemetry GenAI semantic conventions:

```
invoke_workflow <chain>             chain run (gen_ai.operation.name=invoke_workflow)
└─ invoke_agent <agent>             one agent run, also for chain nodes
   ├─ chat <model>                  each model call: provider, model, token usage, finish reason
   ├─ execute_tool <tool>           each tool run: tool name, id and kind
   │  └─ MCP client spans           added by the MCP SDK for MCP tools
   └─ chat <model>
```

The MCP SDK also passes the trace context to MCP servers, so a server that is traced too joins
the same trace.

Failed and guardrail-blocked runs are marked with an error status and `error.type`. Backend log
lines written inside a span carry `trace_id` and `span_id`, so logs and traces can be joined.

## What is not recorded

Prompts, model output, tool arguments and tool results are not put on spans. Spans hold ids,
names, models, token counts, durations and error types. If you want content in traces, add it in
your collector pipeline from sources you control.
