"""Input steps in workflows: the fields a person fills in, and checking their answers.

A chain node of type ``input`` lists its fields in ``config.fields``. When a
run reaches the step they are stored with the request (shared/services/tool_approval.py)
and shown as a form on the Approvals page. A field named like a key of the data
that reached the step starts with that value, so the person edits it.
"""

import math
from enum import Enum
from typing import Any, Dict, List, Optional, Union

from pydantic import BaseModel, ConfigDict, Field, StrictBool, StrictFloat, StrictInt, StrictStr, ValidationError
from pydantic import field_validator, model_validator

MAX_FIELDS = 20
MAX_TEXT_LENGTH = 100_000
# Keys of the step's output that aren't answers.
RESERVED_NAMES = {"approval"}

AnswerValue = Union[StrictBool, StrictInt, StrictFloat, StrictStr]


class StepInputFieldType(str, Enum):
    TEXT = "text"
    MULTILINE = "multiline"
    NUMBER = "number"
    BOOLEAN = "boolean"
    SELECT = "select"


class StepInputField(BaseModel):
    """One question of an input step."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(
        ..., pattern=r"^[A-Za-z_][A-Za-z0-9_]{0,63}$",
        description="Key of the answer in the step's output. A key of the incoming data makes the field edit that value",
    )
    label: Optional[str] = Field(None, max_length=200, description="What the person sees; the name when empty")
    type: StepInputFieldType = StepInputFieldType.TEXT
    required: bool = False
    options: List[str] = Field(default_factory=list, max_length=100, description="Choices of a select field")
    default: Optional[AnswerValue] = Field(None, description="Value the form starts with")

    @field_validator("name")
    @classmethod
    def _not_reserved(cls, name: str) -> str:
        if name in RESERVED_NAMES:
            raise ValueError(f"'{name}' is reserved")
        return name

    @model_validator(mode="after")
    def _consistent(self) -> "StepInputField":
        if self.type == StepInputFieldType.SELECT:
            if not self.options or any(not o.strip() for o in self.options):
                raise ValueError("a select field needs options, none of them empty")
            if len(set(self.options)) != len(self.options):
                raise ValueError("the options must differ from each other")
        if self.default is not None:
            problem = self.problem_with(self.default)
            if problem:
                raise ValueError(f"default {problem}")
        return self

    @property
    def title(self) -> str:
        return self.label or self.name

    def problem_with(self, value: Any) -> Optional[str]:
        """Why ``value`` can't be this field's answer, or None."""
        if self.type == StepInputFieldType.BOOLEAN:
            return None if isinstance(value, bool) else "must be true or false"
        if self.type == StepInputFieldType.NUMBER:
            is_number = isinstance(value, (int, float)) and not isinstance(value, bool)
            return None if is_number and math.isfinite(value) else "must be a number"
        if not isinstance(value, str):
            return "must be text"
        if len(value) > MAX_TEXT_LENGTH:
            return f"must be at most {MAX_TEXT_LENGTH} characters"
        if self.type == StepInputFieldType.SELECT and value not in self.options:
            return f"must be one of: {', '.join(self.options)}"
        return None


class StepInputError(ValueError):
    """The fields of a step, or the answers to them, are not usable."""


def parse_fields(config: Optional[Dict[str, Any]]) -> List[StepInputField]:
    """The fields of an input step's config. Raises StepInputError."""
    raw = (config or {}).get("fields")
    if not isinstance(raw, list) or not raw:
        raise StepInputError("fields must list at least one field")
    if len(raw) > MAX_FIELDS:
        raise StepInputError(f"fields can hold at most {MAX_FIELDS} fields")
    fields: List[StepInputField] = []
    for index, item in enumerate(raw, start=1):
        try:
            field = StepInputField.model_validate(item)
        except ValidationError as e:
            problems = "; ".join(
                ".".join(str(p) for p in err["loc"]) + (": " if err["loc"] else "") + err["msg"].removeprefix("Value error, ")
                for err in e.errors()
            )
            raise StepInputError(f"field {index}: {problems}") from e
        if any(field.name == other.name for other in fields):
            raise StepInputError(f"field {index}: the name '{field.name}' is used twice")
        fields.append(field)
    return fields


def prefill(fields: List[StepInputField], data: Any) -> List[StepInputField]:
    """The fields, starting with the values that reached the step where they fit."""
    if not isinstance(data, dict):
        return fields
    return [
        field.model_copy(update={"default": data[field.name]})
        if data.get(field.name) is not None and field.problem_with(data[field.name]) is None else field
        for field in fields
    ]


def check_answers(fields: List[StepInputField], values: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """One answer per field. A field left out keeps its default; null or empty
    text clears it. Raises StepInputError naming every problem."""
    values = values or {}
    problems = [f"Unknown field '{name}'" for name in values if name not in {f.name for f in fields}]
    answers: Dict[str, Any] = {}
    for field in fields:
        value = values.get(field.name, field.default)
        if value == "" and field.type == StepInputFieldType.SELECT:
            value = None
        empty = value is None or (isinstance(value, str) and not value.strip())
        if empty and field.required:
            problems.append(f"{field.title} is required")
        elif value is not None and (problem := field.problem_with(value)):
            problems.append(f"{field.title} {problem}")
        answers[field.name] = value
    if problems:
        raise StepInputError(". ".join(problems))
    return answers
