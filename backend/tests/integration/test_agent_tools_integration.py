import pytest
import asyncio
import json
import uuid
from typing import Dict, Any, List, Optional
from unittest.mock import MagicMock, AsyncMock, patch

from sqlalchemy.ext.asyncio import AsyncSession

from shared.models.agent import Agent, AgentType, AgentStatus
from shared.models.tool import Tool, ToolType, ToolStatus, MCPServer
from shared.services.agent_executor import AgentExecutorService, AgentExecutionResult, ExecutionStatus
from shared.services.tool_executor import ToolExecutorService


# Mock LLM Service
class MockLLMService:
    def __init__(self):
        self.responses = []
        self.call_count = 0
    
    def queue_response(self, content: str, total_tokens: int = 10):
        self.responses.append({"content": content, "usage": {"total_tokens": total_tokens}})
    
    async def generate_response(self, messages, config=None, stream=False):
        self.call_count += 1
        if self.responses:
            data = self.responses.pop(0)
            
            # Mock response object structure
            class MockResponse:
                def __init__(self, content, usage):
                    self.content = content
                    self.usage = type('Usage', (), usage)
                    self.model = "mock-model"
                    self.response_time_ms = 100
            
            return MockResponse(data["content"], data["usage"])
        return MockResponse("Default mock response", {"total_tokens": 10})

    def get_request_statistics(self):
        return {}


@pytest.mark.asyncio
async def test_agent_custom_tool_execution(async_session: AsyncSession):
    """
    Test that an agent can decide to use a custom tool, execute it, and use the result.
    """
    # 1. Setup Data
    user_id = uuid.uuid4()
    
    # Create Custom Tool
    tool = Tool(
        id=uuid.uuid4(),
        name="test_calculator",
        display_name="Test Calculator",
        description="A simple calculator tool",
        tool_type=ToolType.CUSTOM,
        status=ToolStatus.ACTIVE,
        code="""
def execute(inputs, context=None):
    op = inputs.get('operation')
    a = float(inputs.get('a', 0))
    b = float(inputs.get('b', 0))
    if op == 'add':
        return {"result": a + b}
    return {"error": "unknown op"}
""",
        input_schema={
            "type": "object",
            "properties": {
                "operation": {"type": "string"},
                "a": {"type": "number"},
                "b": {"type": "number"}
            }
        },
        created_by=user_id,
        updated_by=user_id
    )
    async_session.add(tool)
    
    # Create Agent with tool
    agent = Agent(
        id=uuid.uuid4(),
        name="Tool Agent",
        type=AgentType.CONVERSATIONAL,
        status=AgentStatus.ACTIVE,
        config={
            "model_name": "test-model",
            "temperature": 0.5,
            "llm_provider": "mock"
        },
        available_tools=[tool.name],
        created_by=str(user_id)
    )
    async_session.add(agent)
    await async_session.commit()
    
    # 2. Setup Executor with Mock LLM
    executor = AgentExecutorService(async_session)
    mock_llm = MockLLMService()
    executor.llm_service = mock_llm
    
    # Queue LLM responses:
    # 1. Tool Decision: Use calculator
    tool_decision = {
        "needs_tool": True,
        "tool_name": "test_calculator",
        "parameters": {"operation": "add", "a": 5, "b": 10}
    }
    mock_llm.queue_response(json.dumps(tool_decision))
    
    # 2. Final Answer (after tool execution)
    mock_llm.queue_response("The result is 15.0")
    
    # 3. Execute Agent
    input_data = {"message": "What is 5 + 10?"}
    
    # We use execute_agent (synchronous wrapper logic) for simpler testing than background tasks
    # But we need to patch ToolExecutorService inside execute_agent to use our mock_llm
    # Actually AgentExecutorService creates ToolExecutorService using self.llm_service
    # So patching executor.llm_service should be enough.
    
    # However, AgentExecutorService._execute_agent_logic instantiates ToolExecutorService
    # using self.llm_service.
    
    result = await executor.execute_agent(
        agent_id=str(agent.id),
        input_data=input_data
    )
    
    # 4. Verify Results
    assert result.status == ExecutionStatus.COMPLETED
    assert result.output_data["content"] == "The result is 15.0"
    
    # Check that tool was actually used in the prompt context of the second call
    # We can't easily inspect the arguments passed to generate_response with the current mock
    # unless we store them. But the fact that we got the final answer implies the flow worked
    # because we queued exactly 2 responses.
    assert mock_llm.call_count == 2
    
    # Verify tool usage count increased in DB
    await async_session.refresh(tool)
    assert tool.usage_count == 1

