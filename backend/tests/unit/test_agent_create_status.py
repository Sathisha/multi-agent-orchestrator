"""Creating an agent keeps the status the caller picked (the create wizard defaults to active)."""
from unittest.mock import AsyncMock, MagicMock

import pytest

from shared.api.agent import AgentCreateRequest
from shared.models.agent import AgentStatus
from shared.services.agent import AgentService


def _service():
    session = MagicMock()
    session.add = MagicMock()
    session.commit = AsyncMock()
    session.refresh = AsyncMock()
    service = AgentService(session)
    service.get_by_name = AsyncMock(return_value=None)
    return service, session


@pytest.mark.parametrize("requested, expected", [
    (AgentStatus.ACTIVE, AgentStatus.ACTIVE),
    (AgentStatus.INACTIVE, AgentStatus.INACTIVE),
    (None, AgentStatus.DRAFT),
])
async def test_create_agent_uses_requested_status(requested, expected):
    service, session = _service()
    agent = await service.create_agent(name="Helper", config={"model_name": "llama3.2"}, status=requested)
    assert agent.status == expected
    session.add.assert_called_once()


def test_create_request_accepts_status():
    body = AgentCreateRequest(name="Helper", status="active")
    assert body.status == AgentStatus.ACTIVE
    assert AgentCreateRequest(name="Helper").status is None
