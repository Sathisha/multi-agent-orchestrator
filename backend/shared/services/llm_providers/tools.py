"""Provider-neutral tool calling and its mapping to each provider's API.

Agents describe tools once as ``ToolDefinition`` objects. Each provider maps
them to its own wire format, and maps the model's tool calls back into
``ToolCall`` objects on ``LLMResponse``. Tool results go back to the model as
``LLMMessage(role="tool", tool_call_id=..., content=...)``.

The functions here are pure (no network), so they can be unit tested.
"""

import json
import logging
from typing import Any, Dict, List, Literal, Optional, Tuple, Union

from pydantic import BaseModel, Field

logger = logging.getLogger(__name__)


class ToolDefinition(BaseModel):
    """A tool the model may call."""

    name: str = Field(..., min_length=1, max_length=64, description="Tool name")
    description: str = Field("", description="What the tool does, for the model")
    input_schema: Dict[str, Any] = Field(
        default_factory=lambda: {"type": "object", "properties": {}},
        description="JSON Schema of the tool's arguments",
    )

    @classmethod
    def from_any(cls, value: Union["ToolDefinition", Dict[str, Any]]) -> "ToolDefinition":
        """Accept a ToolDefinition, an OpenAI-style tool dict or an Anthropic-style tool dict."""
        if isinstance(value, ToolDefinition):
            return value
        if not isinstance(value, dict):
            raise TypeError(f"Unsupported tool definition: {type(value).__name__}")
        if value.get("type") == "function" and isinstance(value.get("function"), dict):
            fn = value["function"]
            return cls(
                name=fn["name"],
                description=fn.get("description", ""),
                input_schema=fn.get("parameters") or {"type": "object", "properties": {}},
            )
        schema = value.get("input_schema") or value.get("parameters")
        return cls(
            name=value["name"],
            description=value.get("description", ""),
            input_schema=schema or {"type": "object", "properties": {}},
        )


class ToolCall(BaseModel):
    """A tool call requested by the model."""

    id: str = Field(..., description="Provider-assigned call id, echoed back with the result")
    name: str = Field(..., description="Tool name")
    arguments: Dict[str, Any] = Field(default_factory=dict, description="Parsed arguments")


ToolChoice = Literal["auto", "none", "required"]


def normalize_tools(tools: Optional[List[Any]]) -> Optional[List[ToolDefinition]]:
    """Validator helper: turn any accepted tool shape into ToolDefinition."""
    if tools is None:
        return None
    return [ToolDefinition.from_any(t) for t in tools]


def _parse_arguments(raw: Union[str, Dict[str, Any], None], tool_name: str) -> Dict[str, Any]:
    if raw is None or raw == "":
        return {}
    if isinstance(raw, dict):
        return raw
    try:
        parsed = json.loads(raw)
    except (TypeError, ValueError):
        logger.warning("Tool call %s returned arguments that are not valid JSON", tool_name)
        return {"_raw": raw}
    return parsed if isinstance(parsed, dict) else {"_value": parsed}


# --------------------------------------------------------------------------
# OpenAI / Azure OpenAI (Chat Completions)
# --------------------------------------------------------------------------

def to_openai_tools(tools: List[ToolDefinition]) -> List[Dict[str, Any]]:
    return [
        {
            "type": "function",
            "function": {
                "name": t.name,
                "description": t.description,
                "parameters": t.input_schema,
            },
        }
        for t in tools
    ]


def to_openai_messages(messages: List[Any]) -> List[Dict[str, Any]]:
    """Map LLMMessage objects to Chat Completions messages."""
    out: List[Dict[str, Any]] = []
    for msg in messages:
        if msg.role == "tool":
            out.append({"role": "tool", "tool_call_id": msg.tool_call_id, "content": msg.content})
            continue
        entry: Dict[str, Any] = {"role": msg.role, "content": msg.content}
        if msg.role == "assistant" and msg.tool_calls:
            entry["content"] = msg.content or None
            entry["tool_calls"] = [
                {
                    "id": call.id,
                    "type": "function",
                    "function": {"name": call.name, "arguments": json.dumps(call.arguments)},
                }
                for call in msg.tool_calls
            ]
        out.append(entry)
    return out


def apply_openai_tool_params(params: Dict[str, Any], request: Any) -> None:
    """Add tools and tool_choice to a Chat Completions request."""
    if not request.tools:
        return
    params["tools"] = to_openai_tools(request.tools)
    if request.tool_choice:
        params["tool_choice"] = request.tool_choice


def from_openai_message(message: Any) -> List[ToolCall]:
    """Read tool calls from a Chat Completions response message."""
    calls = getattr(message, "tool_calls", None) or []
    result = []
    for call in calls:
        fn = getattr(call, "function", None)
        if fn is None:
            continue
        result.append(
            ToolCall(id=call.id, name=fn.name, arguments=_parse_arguments(fn.arguments, fn.name))
        )
    return result


# --------------------------------------------------------------------------
# Anthropic (Messages API)
# --------------------------------------------------------------------------

def to_anthropic_tools(tools: List[ToolDefinition]) -> List[Dict[str, Any]]:
    return [
        {"name": t.name, "description": t.description, "input_schema": t.input_schema}
        for t in tools
    ]


def to_anthropic_tool_choice(choice: Optional[str]) -> Optional[Dict[str, Any]]:
    return {"auto": {"type": "auto"}, "required": {"type": "any"}, "none": {"type": "none"}}.get(
        choice or ""
    )


def to_anthropic_messages(messages: List[Any]) -> Tuple[Optional[str], List[Dict[str, Any]]]:
    """Map LLMMessage objects to (system, messages) for the Messages API.

    System messages are joined into the system prompt. Tool results become
    ``tool_result`` blocks in a user turn; consecutive results share one turn.
    """
    system_parts: List[str] = []
    out: List[Dict[str, Any]] = []

    for msg in messages:
        if msg.role == "system":
            system_parts.append(msg.content)
            continue

        if msg.role == "tool":
            block = {"type": "tool_result", "tool_use_id": msg.tool_call_id, "content": msg.content}
            if out and out[-1]["role"] == "user" and isinstance(out[-1]["content"], list) and all(
                b.get("type") == "tool_result" for b in out[-1]["content"]
            ):
                out[-1]["content"].append(block)
            else:
                out.append({"role": "user", "content": [block]})
            continue

        if msg.role == "assistant" and msg.tool_calls:
            blocks: List[Dict[str, Any]] = []
            if msg.content:
                blocks.append({"type": "text", "text": msg.content})
            blocks.extend(
                {"type": "tool_use", "id": c.id, "name": c.name, "input": c.arguments}
                for c in msg.tool_calls
            )
            out.append({"role": "assistant", "content": blocks})
            continue

        out.append({"role": msg.role, "content": msg.content})

    system = "\n\n".join(p for p in system_parts if p) or None
    return system, out


def apply_anthropic_tool_params(params: Dict[str, Any], request: Any) -> None:
    """Add tools and tool_choice to a Messages API request."""
    if not request.tools:
        return
    params["tools"] = to_anthropic_tools(request.tools)
    choice = to_anthropic_tool_choice(request.tool_choice)
    if choice:
        params["tool_choice"] = choice


def from_anthropic_content(content: Optional[List[Any]]) -> Tuple[str, List[ToolCall]]:
    """Read text and tool calls from Messages API content blocks."""
    text = ""
    calls: List[ToolCall] = []
    for block in content or []:
        block_type = getattr(block, "type", None)
        if block_type == "tool_use":
            calls.append(
                ToolCall(id=block.id, name=block.name, arguments=_parse_arguments(block.input, block.name))
            )
        elif block_type == "text" or (block_type is None and hasattr(block, "text")):
            text += block.text
    return text, calls
