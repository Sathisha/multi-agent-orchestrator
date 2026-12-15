from uuid import uuid4

import pytest
from pydantic import ValidationError

from shared.schemas.agent import (
    AgentConfig,
    AgentCreate,
    AgentStatus,
    AgentType,
    AgentUpdate,
    LLMProvider,
)


def test_agent_create_round_trip() -> None:
    model_id = uuid4()
    created = AgentCreate(
        name="triage-agent",
        description="Routes incoming support tickets",
        type=AgentType.ROUTER,
        status=AgentStatus.ACTIVE,
        version="1.0.0",
        config={"temperature": 0.3, "max_tokens": 512},
        system_prompt="Classify the ticket.",
        llm_model_id=model_id,
    )

    dumped = created.model_dump()
    restored = AgentCreate.model_validate(dumped)

    assert restored == created
    assert restored.type is AgentType.ROUTER
    assert restored.status is AgentStatus.ACTIVE
    assert restored.llm_model_id == model_id


@pytest.mark.parametrize("bad_field,bad_value", [("type", "unknown_type"), ("status", "unknown_status")])
def test_agent_create_rejects_unknown_enum_values(bad_field: str, bad_value: str) -> None:
    payload = {
        "name": "worker",
        "type": "task",
        "status": "draft",
        "version": "0.1.0",
        "config": {},
    }
    payload[bad_field] = bad_value

    with pytest.raises(ValidationError):
        AgentCreate.model_validate(payload)


@pytest.mark.parametrize("missing_field", ["name", "type", "status", "version", "config"])
def test_agent_create_requires_mandatory_fields(missing_field: str) -> None:
    payload = {
        "name": "worker",
        "type": "task",
        "status": "draft",
        "version": "0.1.0",
        "config": {},
    }
    del payload[missing_field]

    with pytest.raises(ValidationError):
        AgentCreate.model_validate(payload)


def test_agent_update_accepts_partial_updates() -> None:
    update = AgentUpdate(name="renamed-agent")

    assert update.name == "renamed-agent"
    assert update.type is None
    assert update.status is None
    assert update.version is None
    assert update.config is None


def test_agent_config_defaults_and_valid_bounds() -> None:
    cfg = AgentConfig(name="default-cfg")

    assert cfg.temperature == 0.7
    assert cfg.max_tokens == 1000
    assert cfg.tools == []
    assert cfg.top_p is None
    assert cfg.top_k is None

    boundary = AgentConfig(
        name="boundary-cfg",
        temperature=0.0,
        max_tokens=1,
        top_p=1.0,
        top_k=1,
    )
    assert boundary.temperature == 0.0
    assert boundary.max_tokens == 1
    assert boundary.top_p == 1.0
    assert boundary.top_k == 1
    assert LLMProvider.OLLAMA.value == "ollama"


@pytest.mark.parametrize(
    "kwargs",
    [
        {"temperature": -0.1},
        {"temperature": 2.1},
        {"top_p": -0.01},
        {"top_p": 1.01},
        {"top_k": 0},
        {"top_k": -5},
        {"max_tokens": 0},
        {"max_tokens": -10},
    ],
)
def test_agent_config_rejects_out_of_range_values(kwargs: dict[str, float | int]) -> None:
    with pytest.raises(ValidationError):
        AgentConfig(name="invalid-cfg", **kwargs)
