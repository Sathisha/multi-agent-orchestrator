"""Regression tests for audit bugs: names used without imports, and the mock LLM fallback."""

import inspect


def test_chat_reply_helper_imports_json():
    # The chat endpoint's reply parsing moved to shared/services/chat_response.py.
    from shared.services import chat_response

    assert chat_response.json.loads('{"message": "hi"}') == {"message": "hi"}
    assert chat_response.response_text_from_output({"content": '{"message": "hi"}'}) == "hi"


def test_mcp_gateway_uses_sdk_client_and_ssrf_guard():
    # The old gateway used aiohttp without importing it; the rewrite goes
    # through the MCP SDK client and checks URLs with the outbound guard.
    from shared.services import mcp_client, mcp_gateway

    assert mcp_gateway.mcp_client is mcp_client
    assert "validate_outbound_url" in inspect.getsource(mcp_client.open_client)
    assert "aiohttp" not in inspect.getsource(mcp_gateway)


def test_agent_executor_uses_real_llm_service():
    from shared.services import agent_executor, llm_service

    assert agent_executor.LLMService is llm_service.LLMService
    assert "Mock response" not in inspect.getsource(agent_executor)
