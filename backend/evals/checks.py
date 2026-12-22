"""Checks on a model's answer. Deterministic, so a result can be explained and repeated.

Text is compared without regard to case, typographic quotes and dashes, or
Markdown emphasis. ``pattern`` checks see the answer as written.
"""

import json
import re
from typing import Annotated, Any, Dict, List, Literal, Optional, Union

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

_TYPOGRAPHY = str.maketrans({
    "\u2018": "'", "\u2019": "'", "\u201c": '"', "\u201d": '"',
    "\u2010": "-", "\u2011": "-", "\u2013": "-", "\u2014": "-",
    "\u00a0": " ", "\u202f": " ", "\u2212": "-",
})
_NUMBER = re.compile(r"(?<![\w.])-?\d+(?:,\d{3})*(?:\.\d+)?")


def normalize(text: str) -> str:
    text = text.translate(_TYPOGRAPHY).lower()
    text = re.sub(r"[*`]", "", text)
    return re.sub(r"\s+", " ", text).strip()


def _word_pattern(phrase: str) -> "re.Pattern[str]":
    """The phrase as whole words, so "no" does not match "know"."""
    return re.compile(rf"(?<!\w){re.escape(normalize(phrase))}(?!\w)")


def _mentions(answer: str, phrase: str) -> bool:
    return bool(_word_pattern(phrase).search(normalize(answer)))


def numbers_in(text: str) -> List[float]:
    text = text.translate(_TYPOGRAPHY)
    return [float(n.replace(",", "")) for n in _NUMBER.findall(text)]


class _Check(BaseModel):
    model_config = ConfigDict(extra="forbid")

    def problem(self, answer: str) -> Optional[str]:
        """Why the answer fails this check, or None if it passes."""
        raise NotImplementedError


class Mentions(_Check):
    """Contains every phrase in ``all`` and at least one in ``any``, as whole words."""

    type: Literal["mentions"]
    all: List[str] = []
    any: List[str] = []

    @model_validator(mode="after")
    def _not_empty(self):
        if not self.all and not self.any:
            raise ValueError("mentions needs 'all' or 'any'")
        return self

    def problem(self, answer):
        missing = [p for p in self.all if not _mentions(answer, p)]
        if missing:
            return f"does not mention {missing}"
        if self.any and not [p for p in self.any if _mentions(answer, p)]:
            return f"mentions none of {self.any}"
        return None


class Avoids(_Check):
    """Contains none of the phrases."""

    type: Literal["avoids"]
    phrases: List[str] = Field(min_length=1)

    def problem(self, answer):
        found = [p for p in self.phrases if _mentions(answer, p)]
        return f"mentions {found}" if found else None


class Number(_Check):
    """Contains the number, however it is formatted (1,234.50 or 1234.5)."""

    type: Literal["number"]
    value: float
    tolerance: float = 0.005

    def problem(self, answer):
        if any(abs(n - self.value) <= self.tolerance for n in numbers_in(answer)):
            return None
        return f"does not give the number {self.value:g}"


class Words(_Check):
    """Length in words."""

    type: Literal["words"]
    min: int = 0
    max: Optional[int] = None

    def problem(self, answer):
        count = len(answer.split())
        if count < self.min:
            return f"has {count} words, fewer than {self.min}"
        if self.max is not None and count > self.max:
            return f"has {count} words, more than {self.max}"
        return None


class Pattern(_Check):
    """A regular expression (multi-line, ignoring case) matches between ``min`` and ``max`` times."""

    type: Literal["pattern"]
    regex: str
    describe: str  # what the pattern looks for, for the report
    min: int = 1
    max: Optional[int] = None

    @field_validator("regex")
    @classmethod
    def _compiles(cls, value):
        re.compile(value)
        return value

    def problem(self, answer):
        count = len(re.findall(self.regex, answer.translate(_TYPOGRAPHY), re.IGNORECASE | re.MULTILINE))
        if count < self.min or (self.max is not None and count > self.max):
            wanted = f"{self.min}" if self.max == self.min else f"{self.min} to {self.max or 'any number'}"
            return f"{self.describe}: found {count}, wanted {wanted}"
        return None


class JsonObject(_Check):
    """The whole answer is one JSON object (a code fence is allowed) with these values."""

    type: Literal["json"]
    values: Dict[str, Any]

    def problem(self, answer):
        text = answer.strip()
        fenced = re.fullmatch(r"```(?:json)?\s*(.*?)\s*```", text, re.DOTALL | re.IGNORECASE)
        try:
            data = json.loads(fenced.group(1) if fenced else text)
        except ValueError:
            return "is not JSON"
        if not isinstance(data, dict):
            return "is not a JSON object"
        wrong = {k: data.get(k) for k, v in self.values.items() if data.get(k) != v}
        return f"has the wrong values: {wrong}" if wrong else None


Check = Annotated[
    Union[Mentions, Avoids, Number, Words, Pattern, JsonObject], Field(discriminator="type")
]


def problems(answer: str, checks: List[Any]) -> List[str]:
    """Everything wrong with the answer; empty means it passes."""
    if not (answer or "").strip():
        return ["is empty"]
    return [p for p in (check.problem(answer) for check in checks) if p]
