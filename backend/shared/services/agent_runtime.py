"""Agent runtime: the model call with native tool calling.

This is the first piece of the single AgentRuntime from the modernisation
plan. It owns the model <-> tool loop:

    model call (with tools) -> tool calls? -> run each allowed tool ->
    screen each result -> send results back -> repeat, until the model
    answers without tools or a limit is reached.

It depends only on three callables, so it is independent of the database,
the provider and the guardrail implementation, and can be tested in
isolation. The agent executor supplies them (see agent_executor.py).
"""

import json
import logging
import re
from dataclasses import dataclass, field
from typing import Any, Awaitable, Callable, Dict, List, Optional, Tuple

from .llm_providers.base import LLMMessage, LLMResponse, LLMUsage
from .llm_providers.tools import ToolCall, ToolDefinition

logger = logging.getLogger(__name__)

# Providers whose adapters implement native tool calling.
NATIVE_TOOL_PROVIDERS = frozenset({"openai", "azure-openai", "anthropic", "google", "ollama"})

WITHHELD_RESULT = "Tool result withheld by guardrails."

ModelCall = Callable[[List[LLMMessage], Optional[List[ToolDefinition]], Optional[str]], Awaitable[LLMResponse]]
ToolRunner = Callable[[str, Dict[str, Any]], Awaitable[Dict[str, Any]]]
ResultScreen = Callable[[str, ToolCall], Awaitable[Optional[str]]]

_INVALID_NAME_CHARS = re.compile(r"[^a-zA-Z0-9_-]")


def provider_key(raw: Optional[str]) -> str:
    """Normalise a provider name or display name ("Google Gemini") to a provider id."""
    value = (raw or "").lower().strip()
    if "google" in value or "gemini" in value:
        return "google"
    if "azure" in value:
        return "azure-openai"
    if "openai" in value:
        return "openai"
    if "anthropic" in value or "claude" in value:
        return "anthropic"
    if "ollama" in value:
        return "ollama"
    return value


def supports_native_tools(raw_provider: Optional[str]) -> bool:
    return provider_key(raw_provider) in NATIVE_TOOL_PROVIDERS


def build_tool_definitions(tools_info: List[Dict[str, Any]]) -> Tuple[List[ToolDefinition], Dict[str, str]]:
    """Turn registry tool records into ToolDefinitions.

    Providers only accept names matching ``[a-zA-Z0-9_-]{1,64}``, so names are
    sanitised and made unique. Returns the definitions and a map from the name
    the model sees to the registry name.
    """
    definitions: List[ToolDefinition] = []
    name_map: Dict[str, str] = {}
    for info in tools_info:
        original = str(info.get("name") or "").strip()
        if not original:
            continue
        base = _INVALID_NAME_CHARS.sub("_", original)[:60] or "tool"
        name = base
        suffix = 2
        while name in name_map:
            name = f"{base}_{suffix}"
            suffix += 1
        schema = info.get("input_schema") or {}
        if not isinstance(schema, dict) or schema.get("type") != "object":
            schema = {"type": "object", "properties": {}}
        definitions.append(
            ToolDefinition(name=name, description=info.get("description") or "", input_schema=schema)
        )
        name_map[name] = original
    return definitions, name_map


@dataclass
class ToolLoopResult:
    """Outcome of a run of the tool loop."""

    response: LLMResponse
    messages: List[LLMMessage]
    tool_executions: List[Dict[str, Any]] = field(default_factory=list)
    usage: LLMUsage = field(default_factory=LLMUsage)
    steps: int = 0
    stopped_by_limit: bool = False


def _add_usage(total: LLMUsage, usage: Optional[LLMUsage]) -> None:
    if not usage:
        return
    total.prompt_tokens += usage.prompt_tokens or 0
    total.completion_tokens += usage.completion_tokens or 0
    total.total_tokens += usage.total_tokens or 0
    if usage.cost is not None:
        total.cost = (total.cost or 0.0) + usage.cost


class AgentRuntime:
    """Runs the model <-> tool loop with limits and result screening."""

    def __init__(self, max_steps: int = 5, max_tool_calls: int = 10):
        if max_steps < 1 or max_tool_calls < 1:
            raise ValueError("max_steps and max_tool_calls must be at least 1")
        self.max_steps = max_steps
        self.max_tool_calls = max_tool_calls

    async def run_tool_loop(
        self,
        messages: List[LLMMessage],
        tools: List[ToolDefinition],
        call_model: ModelCall,
        run_tool: ToolRunner,
        screen_result: ResultScreen,
        name_map: Optional[Dict[str, str]] = None,
    ) -> ToolLoopResult:
        """Call the model until it answers without tools.

        - Only tools in ``tools`` are executed; any other name gets an error result.
        - The same call (name and arguments) is executed once per run; repeats reuse the result.
        - Every tool result is passed through ``screen_result`` before the model sees it.
          It returns the text to send, or None to withhold it; it may raise to block the run.
        - On the last allowed step, or once ``max_tool_calls`` tools have run, the model
          is called with tool_choice="none" so it has to answer.
        """
        transcript = list(messages)
        allowed = {t.name for t in tools}
        name_map = name_map or {}
        total = LLMUsage()
        executions: List[Dict[str, Any]] = []
        cache: Dict[str, Dict[str, Any]] = {}
        executed = 0
        step = 0

        while True:
            step += 1
            final_step = step >= self.max_steps or executed >= self.max_tool_calls
            response = await call_model(transcript, tools or None, "none" if (final_step and tools) else None)
            _add_usage(total, response.usage)

            if not response.tool_calls or not tools or final_step:
                if response.tool_calls and final_step:
                    logger.warning("Model requested tools after the step/tool limit; ignoring them")
                return ToolLoopResult(
                    response=response,
                    messages=transcript,
                    tool_executions=executions,
                    usage=total,
                    steps=step,
                    stopped_by_limit=final_step and bool(executions),
                )

            transcript.append(
                LLMMessage(role="assistant", content=response.content or "", tool_calls=response.tool_calls)
            )

            for call in response.tool_calls:
                result, ran = await self._run_one(call, allowed, name_map, run_tool, cache, executed)
                if ran:
                    executed += 1
                text = json.dumps(result, default=str)
                screened = await screen_result(text, call)
                transcript.append(
                    LLMMessage(role="tool", tool_call_id=call.id, content=screened if screened is not None else WITHHELD_RESULT)
                )
                executions.append(
                    {
                        "tool": name_map.get(call.name, call.name),
                        "call_id": call.id,
                        "parameters": call.arguments,
                        "result": result,
                        "withheld": screened is None,
                    }
                )

    async def _run_one(
        self,
        call: ToolCall,
        allowed: set,
        name_map: Dict[str, str],
        run_tool: ToolRunner,
        cache: Dict[str, Dict[str, Any]],
        executed: int,
    ) -> Tuple[Dict[str, Any], bool]:
        """Execute one call. Returns (result, whether a tool actually ran)."""
        if call.name not in allowed:
            logger.warning("Model called tool %r, which this agent does not have", call.name)
            return {"status": "error", "error": f"Tool '{call.name}' is not available to this agent"}, False

        key = f"{call.name}:{json.dumps(call.arguments, sort_keys=True, default=str)}"
        if key in cache:
            return cache[key], False

        if executed >= self.max_tool_calls:
            return {"status": "error", "error": "Tool call limit reached for this run"}, False

        try:
            result = await run_tool(name_map.get(call.name, call.name), call.arguments)
        except Exception as exc:  # a failing tool must not end the run
            logger.error("Tool %s failed: %s", call.name, exc, exc_info=True)
            result = {"status": "error", "error": str(exc)}
        if not isinstance(result, dict):
            result = {"status": "success", "output": result}
        cache[key] = result
        return result, True
