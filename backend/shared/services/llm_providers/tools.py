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
    # Opaque provider state that must go back with the call on the next turn.
    # Gemini 3 and later reject a conversation whose function calls lack the
    # thought signature they came with (HTTP 400).
    thought_signature: Optional[bytes] = Field(default=None, exclude=True, repr=False)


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


def reasoning_state(provider: str, model: str, items: List[Any], reasoning_types: Tuple[str, ...]) -> Optional[Dict[str, Any]]:
    """``LLMResponse.provider_state`` for a turn: its raw items, if it holds reasoning.

    Reasoning models expect their (signed or encrypted) reasoning back with the
    tool results, in its original place, so the turn is kept whole and JSON-safe.
    """
    if not any(getattr(item, "type", None) in reasoning_types for item in items or []):
        return None
    return {
        "provider": provider,
        "model": model,
        "items": [item.to_dict(mode="json", exclude_none=True) for item in items],
    }


def _own_items(msg: Any, provider: str, model: Optional[str]) -> Optional[List[Dict[str, Any]]]:
    """The raw items of an assistant turn, if this same model wrote it (a run can switch to its fallback)."""
    state = getattr(msg, "provider_state", None) or {}
    if state.get("provider") == provider and state.get("model") == model:
        return state.get("items") or None
    return None


# --------------------------------------------------------------------------
# OpenAI-compatible servers / Azure OpenAI (Chat Completions)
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
# OpenAI (Responses API)
# --------------------------------------------------------------------------

def to_responses_input(messages: List[Any], model: str) -> List[Dict[str, Any]]:
    """Map LLMMessage objects to Responses API input items."""
    out: List[Dict[str, Any]] = []
    for msg in messages:
        if msg.role == "tool":
            out.append({"type": "function_call_output", "call_id": msg.tool_call_id, "output": msg.content})
            continue
        if msg.role == "assistant" and msg.tool_calls:
            items = _own_items(msg, "openai", model)
            if items:
                out.extend(items)
                continue
            if msg.content:
                out.append({"role": "assistant", "content": msg.content})
            out.extend(
                {"type": "function_call", "call_id": c.id, "name": c.name, "arguments": json.dumps(c.arguments)}
                for c in msg.tool_calls
            )
            continue
        out.append({"role": msg.role, "content": msg.content})
    return out


def apply_responses_tool_params(params: Dict[str, Any], request: Any) -> None:
    """Add tools and tool_choice to a Responses API request."""
    if not request.tools:
        return
    params["tools"] = [
        {
            "type": "function",
            "name": t.name,
            "description": t.description,
            "parameters": t.input_schema,
            # Unset means "strict if possible" here, which would make optional arguments required.
            "strict": False,
        }
        for t in request.tools
    ]
    if request.tool_choice:
        params["tool_choice"] = request.tool_choice


def from_responses_output(output: Optional[List[Any]]) -> Tuple[str, List[ToolCall], bool]:
    """Read (text, tool calls, whether the model refused) from Responses API output items."""
    text = ""
    calls: List[ToolCall] = []
    refused = False
    for item in output or []:
        if item.type == "function_call":
            calls.append(
                ToolCall(id=item.call_id, name=item.name, arguments=_parse_arguments(item.arguments, item.name))
            )
        elif item.type == "message":
            for part in item.content or []:
                if part.type == "output_text":
                    text += part.text
                elif part.type == "refusal":
                    refused = True
    return text, calls, refused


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


def to_anthropic_messages(messages: List[Any], model: Optional[str] = None) -> Tuple[Optional[str], List[Dict[str, Any]]]:
    """Map LLMMessage objects to (system, messages) for the Messages API.

    System messages are joined into the system prompt. Tool results become
    ``tool_result`` blocks in a user turn; consecutive results share one turn.
    Turns that ``model`` wrote with thinking go back as they came.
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
            own = _own_items(msg, "anthropic", model)
            if own:
                out.append({"role": "assistant", "content": own})
                continue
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


# --------------------------------------------------------------------------
# Ollama (/api/chat)
# --------------------------------------------------------------------------

def _tool_names_by_id(messages: List[Any]) -> Dict[str, str]:
    """Map tool call id -> tool name from earlier assistant turns."""
    names: Dict[str, str] = {}
    for msg in messages:
        for call in getattr(msg, "tool_calls", None) or []:
            names[call.id] = call.name
    return names


def to_ollama_messages(messages: List[Any]) -> List[Dict[str, Any]]:
    """Map LLMMessage objects to Ollama chat messages (tool calls and results included)."""
    names = _tool_names_by_id(messages)
    out: List[Dict[str, Any]] = []
    for msg in messages:
        if msg.role == "tool":
            entry: Dict[str, Any] = {"role": "tool", "content": msg.content}
            if msg.tool_call_id in names:
                entry["tool_name"] = names[msg.tool_call_id]
            out.append(entry)
            continue
        entry = {"role": msg.role, "content": msg.content}
        if getattr(msg, "images", None):
            entry["images"] = msg.images
        if msg.role == "assistant" and msg.tool_calls:
            entry["tool_calls"] = [
                {"function": {"name": c.name, "arguments": c.arguments}} for c in msg.tool_calls
            ]
        out.append(entry)
    return out


def apply_ollama_tool_params(payload: Dict[str, Any], request: Any) -> None:
    """Ollama has no tool_choice: tools are sent unless the choice is "none"."""
    if request.tools and request.tool_choice != "none":
        payload["tools"] = to_openai_tools(request.tools)


def from_ollama_message(message: Optional[Dict[str, Any]]) -> List[ToolCall]:
    """Read tool calls from an Ollama chat response message. Ollama may omit ids; they are generated."""
    calls = (message or {}).get("tool_calls") or []
    result = []
    for i, call in enumerate(calls):
        fn = call.get("function") or {}
        name = fn.get("name")
        if not name:
            continue
        result.append(
            ToolCall(
                id=call.get("id") or f"call_{i}_{name}",
                name=name,
                arguments=_parse_arguments(fn.get("arguments"), name),
            )
        )
    return result


# --------------------------------------------------------------------------
# Google Gemini (google-genai SDK)
# --------------------------------------------------------------------------

def to_gemini_contents(messages: List[Any]) -> Tuple[Optional[str], List[Any]]:
    """Map LLMMessage objects to (system_instruction, contents) for google-genai."""
    from google.genai import types

    names = _tool_names_by_id(messages)
    system_parts: List[str] = []
    contents: List[Any] = []
    last_is_results = False

    for msg in messages:
        if msg.role == "system":
            system_parts.append(msg.content)
        elif msg.role == "user":
            contents.append(types.Content(role="user", parts=[types.Part(text=msg.content)]))
        elif msg.role == "assistant":
            parts = [types.Part(text=msg.content)] if msg.content else []
            for c in msg.tool_calls or []:
                parts.append(types.Part(
                    function_call=types.FunctionCall(id=c.id, name=c.name, args=c.arguments),
                    thought_signature=c.thought_signature,
                ))
            if parts:
                contents.append(types.Content(role="model", parts=parts))
        elif msg.role == "tool":
            try:
                response = json.loads(msg.content)
            except (TypeError, ValueError):
                response = None
            if not isinstance(response, dict):
                response = {"output": msg.content}
            part = types.Part(
                function_response=types.FunctionResponse(
                    id=msg.tool_call_id, name=names.get(msg.tool_call_id, "tool"), response=response
                )
            )
            # Function responses go back in a user turn (as the SDK's own automatic
            # function calling does). Consecutive results share one turn, answering
            # the model's parallel calls together, after all of the calls.
            if last_is_results:
                contents[-1].parts.append(part)
            else:
                contents.append(types.Content(role="user", parts=[part]))
            last_is_results = True
            continue
        last_is_results = False

    system = "\n\n".join(p for p in system_parts if p) or None
    return system, contents


def gemini_tool_config_kwargs(request: Any) -> Dict[str, Any]:
    """tools / tool_config keyword arguments for types.GenerateContentConfig."""
    if not request.tools:
        return {}
    from google.genai import types

    kwargs: Dict[str, Any] = {
        "tools": [
            types.Tool(
                function_declarations=[
                    types.FunctionDeclaration(
                        name=t.name, description=t.description, parameters_json_schema=t.input_schema
                    )
                    for t in request.tools
                ]
            )
        ],
        # Only declarations are passed, but make sure the SDK never runs anything itself.
        "automatic_function_calling": types.AutomaticFunctionCallingConfig(disable=True),
    }
    mode = {"auto": "AUTO", "required": "ANY", "none": "NONE"}.get(request.tool_choice or "")
    if mode:
        kwargs["tool_config"] = types.ToolConfig(
            function_calling_config=types.FunctionCallingConfig(mode=mode)
        )
    return kwargs


def from_gemini_response(response: Any) -> Tuple[str, List[ToolCall]]:
    """Read text and function calls from a GenerateContentResponse without the SDK's mixed-part warning."""
    text = ""
    calls: List[ToolCall] = []
    candidates = getattr(response, "candidates", None) or []
    if not candidates or not getattr(candidates[0], "content", None):
        return text, calls
    for i, part in enumerate(candidates[0].content.parts or []):
        fc = getattr(part, "function_call", None)
        if fc is not None and fc.name:
            calls.append(
                ToolCall(
                    id=fc.id or f"call_{i}_{fc.name}",
                    name=fc.name,
                    arguments=_parse_arguments(fc.args, fc.name),
                    thought_signature=getattr(part, "thought_signature", None),
                )
            )
        elif getattr(part, "text", None) and not getattr(part, "thought", False):
            text += part.text
    return text, calls
