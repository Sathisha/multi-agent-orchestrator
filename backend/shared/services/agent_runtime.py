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

# What the model sees for a call that was running when the backend went away or its step ran out of time.
INTERRUPTED_CALL = {
    "status": "error",
    "error": (
        "This tool call was interrupted while it was running, so its result was lost. It may or may not "
        "have taken effect, and it was not run again. Only repeat it if that is safe; otherwise say so."
    ),
}

ModelCall = Callable[[List[LLMMessage], Optional[List[ToolDefinition]], Optional[str]], Awaitable[LLMResponse]]
ToolRunner = Callable[[str, Dict[str, Any]], Awaitable[Dict[str, Any]]]
ResultScreen = Callable[[str, ToolCall], Awaitable[Optional[str]]]
SaveCheckpoint = Callable[[Dict[str, Any]], Awaitable[None]]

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


class ToolApprovalRequired(Exception):
    """Raised by a tool runner when a call needs a person's approval first.

    The runtime stops, keeps the call, and returns a paused ToolLoopResult
    whose ``checkpoint`` lets ``run_tool_loop(resume=...)`` carry on later.
    """

    def __init__(self, tool_name: str, arguments: Dict[str, Any], tool_id: Optional[str] = None):
        super().__init__(f"Tool '{tool_name}' needs approval before it runs")
        self.tool_name = tool_name
        self.arguments = arguments or {}
        self.tool_id = tool_id


@dataclass
class ToolLoopPause:
    """Why and where a run stopped for approval."""

    request: ToolApprovalRequired
    checkpoint: Dict[str, Any]


@dataclass
class ToolLoopResult:
    """Outcome of a run of the tool loop."""

    response: Optional[LLMResponse]
    messages: List[LLMMessage]
    tool_executions: List[Dict[str, Any]] = field(default_factory=list)
    usage: LLMUsage = field(default_factory=LLMUsage)
    steps: int = 0
    stopped_by_limit: bool = False
    # Set when a tool call needs approval; response is None then.
    paused: Optional[ToolLoopPause] = None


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
        resume: Optional[Dict[str, Any]] = None,
        save: Optional[SaveCheckpoint] = None,
    ) -> ToolLoopResult:
        """Call the model until it answers without tools.

        - Only tools in ``tools`` are executed; any other name gets an error result.
        - The same call (name and arguments) is executed once per run; repeats reuse the result.
        - Every tool result is passed through ``screen_result`` before the model sees it.
          It returns the text to send, or None to withhold it; it may raise to block the run.
        - On the last allowed step, or once ``max_tool_calls`` tools have run, the model
          is called with tool_choice="none" so it has to answer.
        - If ``run_tool`` raises ToolApprovalRequired, the loop stops and returns a
          result with ``paused`` set. Pass ``paused.checkpoint`` back as ``resume``
          (with ``messages`` ignored) to continue with that call.
        - ``save`` gets a checkpoint before every tool call and after the last one of a
          turn. Resuming from it doesn't repeat a call that was running: the model is told
          its result was lost. If ``save`` raises, the loop stops before the call.
        """
        allowed = {t.name for t in tools}
        name_map = name_map or {}
        if resume:
            state = _LoopState.from_checkpoint(resume)
        else:
            state = _LoopState(transcript=list(messages))

        while True:
            if state.pending_calls:
                try:
                    await self._process_calls(state, allowed, name_map, run_tool, screen_result, save)
                except ToolApprovalRequired as request:
                    return ToolLoopResult(
                        response=None,
                        messages=state.transcript,
                        tool_executions=state.executions,
                        usage=state.usage,
                        steps=state.step,
                        paused=ToolLoopPause(request=request, checkpoint=state.to_checkpoint()),
                    )

            state.step += 1
            final_step = state.step >= self.max_steps or state.executed >= self.max_tool_calls
            response = await call_model(state.transcript, tools or None, "none" if (final_step and tools) else None)
            _add_usage(state.usage, response.usage)

            if not response.tool_calls or not tools or final_step:
                if response.tool_calls and final_step:
                    logger.warning("Model requested tools after the step/tool limit; ignoring them")
                return ToolLoopResult(
                    response=response,
                    messages=state.transcript,
                    tool_executions=state.executions,
                    usage=state.usage,
                    steps=state.step,
                    stopped_by_limit=final_step and bool(state.executions),
                )

            state.transcript.append(
                LLMMessage(role="assistant", content=response.content or "", tool_calls=response.tool_calls,
                           provider_state=response.provider_state)
            )
            state.pending_calls = list(response.tool_calls)

    async def _process_calls(self, state: "_LoopState", allowed, name_map, run_tool, screen_result, save=None) -> None:
        """Run the calls of the current model turn, in order. A call that needs
        approval stays first in ``pending_calls`` and the exception propagates."""
        while state.pending_calls:
            call = state.pending_calls[0]
            if state.in_flight:
                # Resumed after an interruption: this call had started.
                logger.warning("Tool call %s (%s) was interrupted; not repeating it", call.id, call.name)
                result, ran = dict(INTERRUPTED_CALL), True
            else:
                if save:
                    state.in_flight = True
                    await save(state.to_checkpoint())
                try:
                    result, ran = await self._run_one(call, allowed, name_map, run_tool, state.cache, state.executed)
                except ToolApprovalRequired:
                    state.in_flight = False  # it didn't run
                    raise
            state.in_flight = False
            if ran:
                state.executed += 1
            text = json.dumps(result, default=str)
            screened = await screen_result(text, call)
            state.transcript.append(
                LLMMessage(role="tool", tool_call_id=call.id, content=screened if screened is not None else WITHHELD_RESULT)
            )
            state.executions.append(
                {
                    "tool": name_map.get(call.name, call.name),
                    "call_id": call.id,
                    "parameters": call.arguments,
                    "result": result,
                    "withheld": screened is None,
                }
            )
            state.pending_calls.pop(0)
        if save:
            await save(state.to_checkpoint())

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
        except ToolApprovalRequired:
            raise
        except Exception as exc:  # a failing tool must not end the run
            logger.error("Tool %s failed: %s", call.name, exc, exc_info=True)
            result = {"status": "error", "error": str(exc)}
        if not isinstance(result, dict):
            result = {"status": "success", "output": result}
        cache[key] = result
        return result, True


@dataclass
class _LoopState:
    """Everything the loop needs to stop for approval, or be interrupted, and carry on later."""

    transcript: List[LLMMessage]
    pending_calls: List[ToolCall] = field(default_factory=list)
    executions: List[Dict[str, Any]] = field(default_factory=list)
    cache: Dict[str, Dict[str, Any]] = field(default_factory=dict)
    usage: LLMUsage = field(default_factory=LLMUsage)
    executed: int = 0
    step: int = 0
    # The first pending call has started and its result isn't recorded yet.
    in_flight: bool = False

    def to_checkpoint(self) -> Dict[str, Any]:
        """JSON-safe snapshot (stored with the approval request or in run_checkpoints)."""
        return json.loads(json.dumps({
            "version": 1,
            "transcript": [m.model_dump(mode="json", exclude_none=True) for m in self.transcript],
            "pending_calls": [c.model_dump(mode="json") for c in self.pending_calls],
            "executions": self.executions,
            "cache": self.cache,
            "usage": self.usage.model_dump(mode="json"),
            "executed": self.executed,
            "step": self.step,
            "in_flight": self.in_flight,
        }, default=str))

    @classmethod
    def from_checkpoint(cls, data: Dict[str, Any]) -> "_LoopState":
        if data.get("version") != 1:
            raise ValueError("Unsupported tool loop checkpoint")
        return cls(
            transcript=[LLMMessage.model_validate(m) for m in data.get("transcript", [])],
            pending_calls=[ToolCall.model_validate(c) for c in data.get("pending_calls", [])],
            executions=list(data.get("executions", [])),
            cache=dict(data.get("cache", {})),
            usage=LLMUsage.model_validate(data.get("usage") or {}),
            executed=int(data.get("executed", 0)),
            step=int(data.get("step", 0)),
            in_flight=bool(data.get("in_flight", False)),
        )
