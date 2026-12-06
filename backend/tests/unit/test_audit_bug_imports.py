"""Regression tests for audit bugs: names used without imports, and the mock LLM fallback."""

import inspect


def test_chat_endpoint_imports_json():
    from shared.api.v1.endpoints import chat

    assert chat.json.loads('{"message": "hi"}') == {"message": "hi"}


def test_mcp_gateway_imports_aiohttp():
    from shared.services import mcp_gateway

    assert mcp_gateway.aiohttp.ClientTimeout


def test_agent_executor_uses_real_llm_service():
    from shared.services import agent_executor, llm_service

    assert agent_executor.LLMService is llm_service.LLMService
    assert "Mock response" not in inspect.getsource(agent_executor)
