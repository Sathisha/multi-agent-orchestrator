"""Structured output: make a model answer with JSON that matches a JSON Schema.

An agent with ``output_schema`` in its config gets the schema sent through
each provider's own JSON-schema mode:

| Provider            | Request field                                                     |
|---------------------|-------------------------------------------------------------------|
| OpenAI              | ``text = {"format": {"type": "json_schema", ...}}``               |
| Azure OpenAI, OpenAI-compatible | ``response_format = {"type": "json_schema", "json_schema": {...}}`` |
| Anthropic           | ``output_config = {"format": {"type": "json_schema", "schema": ...}}`` |
| Gemini              | ``response_mime_type="application/json"``, ``response_json_schema`` |
| Ollama              | ``format = <schema>``                                             |

Whatever the provider does, the answer is checked again here
(``parse_structured_output``), because not every model or OpenAI-compatible
server honours the mode.
"""

import copy
import json
import re
from typing import Any, Dict, List, Optional, Tuple

from jsonschema import Draft202012Validator
from jsonschema.exceptions import SchemaError

DEFAULT_SCHEMA_NAME = "response"
_NAME_CHARS = re.compile(r"[^a-zA-Z0-9_-]")
_FENCE = re.compile(r"^\s*```(?:json)?\s*\n?(.*?)\n?\s*```\s*$", re.DOTALL | re.IGNORECASE)

# Keep schemas reasonable: they are sent with every model call of the run.
MAX_SCHEMA_BYTES = 32 * 1024


class OutputSchemaError(ValueError):
    """The configured output schema is not usable."""


def check_output_schema(schema: Any) -> Dict[str, Any]:
    """Validate an agent's ``output_schema``. Returns it, or raises OutputSchemaError.

    The root must be an object schema: every provider's JSON-schema mode
    requires that.
    """
    if not isinstance(schema, dict):
        raise OutputSchemaError("output_schema must be a JSON Schema object")
    if len(json.dumps(schema)) > MAX_SCHEMA_BYTES:
        raise OutputSchemaError(f"output_schema is larger than {MAX_SCHEMA_BYTES // 1024} KB")
    try:
        Draft202012Validator.check_schema(schema)
    except SchemaError as e:
        raise OutputSchemaError(f"output_schema is not a valid JSON Schema: {e.message}") from e
    if schema.get("type") != "object":
        raise OutputSchemaError('output_schema must have "type": "object" at the root')
    return schema


def schema_name(name: Optional[str]) -> str:
    """A name OpenAI accepts (``[a-zA-Z0-9_-]{1,64}``)."""
    cleaned = _NAME_CHARS.sub("_", (name or "").strip())[:64]
    return cleaned or DEFAULT_SCHEMA_NAME


def _subschemas(node: Dict[str, Any]) -> List[Any]:
    found: List[Any] = []
    for key in ("properties", "$defs", "definitions", "patternProperties"):
        value = node.get(key)
        if isinstance(value, dict):
            found.extend(value.values())
    for key in ("items", "additionalProperties", "not", "if", "then", "else", "contains"):
        value = node.get(key)
        if isinstance(value, dict):
            found.append(value)
    for key in ("anyOf", "oneOf", "allOf", "prefixItems"):
        value = node.get(key)
        if isinstance(value, list):
            found.extend(value)
    return found


def _is_object_schema(node: Dict[str, Any]) -> bool:
    node_type = node.get("type")
    return node_type == "object" or (isinstance(node_type, list) and "object" in node_type) or "properties" in node


def is_strict_compatible(schema: Dict[str, Any]) -> bool:
    """True if OpenAI's strict mode accepts the schema as it is.

    Strict mode needs every object to list all its properties as required and
    to set ``additionalProperties: false``. Anything else is sent non-strict
    rather than changed, so optional fields stay optional.
    """
    stack: List[Any] = [schema]
    while stack:
        node = stack.pop()
        if not isinstance(node, dict):
            continue
        if _is_object_schema(node):
            if node.get("additionalProperties") is not False:
                return False
            properties = node.get("properties") or {}
            if set(properties) - set(node.get("required") or []):
                return False
        stack.extend(_subschemas(node))
    return True


def close_objects(schema: Dict[str, Any]) -> Dict[str, Any]:
    """Copy of the schema with ``additionalProperties: false`` on objects that don't say.

    Anthropic's structured outputs require closed objects; an object that
    explicitly allows extra properties is left alone (and the API may refuse it).
    """
    result = copy.deepcopy(schema)
    stack: List[Any] = [result]
    while stack:
        node = stack.pop()
        if not isinstance(node, dict):
            continue
        if _is_object_schema(node) and "additionalProperties" not in node:
            node["additionalProperties"] = False
        stack.extend(_subschemas(node))
    return result


# --- Provider request fields ---------------------------------------------------

def apply_openai_output_params(params: Dict[str, Any], request: Any) -> None:
    """Chat Completions: Azure OpenAI and OpenAI-compatible servers."""
    schema = getattr(request, "output_schema", None)
    if schema:
        params["response_format"] = {"type": "json_schema", "json_schema": _openai_schema(request, schema)}


def apply_responses_output_params(params: Dict[str, Any], request: Any) -> None:
    """OpenAI's Responses API."""
    schema = getattr(request, "output_schema", None)
    if schema:
        params["text"] = {"format": {"type": "json_schema", **_openai_schema(request, schema)}}


def _openai_schema(request: Any, schema: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "name": schema_name(getattr(request, "output_schema_name", None)),
        "schema": schema,
        "strict": is_strict_compatible(schema),
    }


def apply_anthropic_output_params(params: Dict[str, Any], request: Any) -> None:
    schema = getattr(request, "output_schema", None)
    if not schema:
        return
    output_config = dict(params.get("output_config") or {})
    output_config["format"] = {"type": "json_schema", "schema": close_objects(schema)}
    params["output_config"] = output_config


def gemini_output_config_kwargs(request: Any) -> Dict[str, Any]:
    schema = getattr(request, "output_schema", None)
    if not schema:
        return {}
    return {"response_mime_type": "application/json", "response_json_schema": schema}


def apply_ollama_output_params(payload: Dict[str, Any], request: Any) -> None:
    schema = getattr(request, "output_schema", None)
    if schema:
        payload["format"] = schema


# --- Checking the answer ---------------------------------------------------------

def parse_structured_output(text: Optional[str], schema: Dict[str, Any]) -> Tuple[Optional[Any], Optional[str]]:
    """Parse and validate a model answer. Returns (value, None) or (None, error)."""
    raw = (text or "").strip()
    fenced = _FENCE.match(raw)
    if fenced:
        raw = fenced.group(1).strip()
    if not raw:
        return None, "the answer was empty"
    try:
        value = json.loads(raw)
    except json.JSONDecodeError as e:
        return None, f"the answer is not valid JSON ({e.msg} at position {e.pos})"
    errors = sorted(Draft202012Validator(schema).iter_errors(value), key=lambda err: list(err.absolute_path))
    if errors:
        first = errors[0]
        where = "/".join(str(p) for p in first.absolute_path) or "(root)"
        more = f" (and {len(errors) - 1} more)" if len(errors) > 1 else ""
        return None, f"at {where}: {first.message}{more}"
    return value, None


def repair_instruction(error: str) -> str:
    """User message asking the model to answer again in the right shape."""
    return (
        "Your previous answer did not match the required JSON Schema: "
        f"{error}. Reply again with only a JSON value that matches the schema, "
        "with no other text."
    )
