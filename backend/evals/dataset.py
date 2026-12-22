"""Loads the evaluation set of each agent template (cases/<template id>.json)."""

import json
from pathlib import Path
from typing import Dict, List, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .checks import Check

CASES_DIR = Path(__file__).parent / "cases"


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Turn(_Strict):
    role: Literal["user", "assistant"]
    content: str


class EvalCase(_Strict):
    id: str = Field(pattern=r"^[a-z0-9-]+$")
    tests: str  # what the case is about, in words
    message: str
    chat_history: List[Turn] = []
    checks: List[Check] = Field(min_length=1)
    # Answers that must pass and must fail the checks. The unit tests use them,
    # so a check that accepts everything or nothing is caught without a model.
    good_answers: List[str] = Field(min_length=1)
    bad_answers: List[str] = Field(min_length=1)


class EvalSet(_Strict):
    template: str
    cases: List[EvalCase] = Field(min_length=1)

    @model_validator(mode="after")
    def _unique_ids(self):
        ids = [c.id for c in self.cases]
        if len(ids) != len(set(ids)):
            raise ValueError(f"duplicate case ids in {self.template}")
        return self


def load_sets(directory: Path = CASES_DIR) -> Dict[str, EvalSet]:
    sets = {}
    for path in sorted(directory.glob("*.json")):
        loaded = EvalSet.model_validate(json.loads(path.read_text(encoding="utf-8")))
        if loaded.template != path.stem:
            raise ValueError(f"{path.name} is for template {loaded.template!r}")
        sets[loaded.template] = loaded
    return sets
