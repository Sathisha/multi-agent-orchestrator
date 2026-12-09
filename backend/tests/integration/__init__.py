"""
Integration tests for AI Agent Framework.

Integration tests verify interactions between multiple components:
- API endpoint responses with database
- Service-to-service communication
- End-to-end workflow execution
- External service integration

These tests:
- Use real FastAPI TestClient
- Access test database
- May be slower than unit tests (2-30 seconds)
- Test realistic usage scenarios
- Verify component interactions

Run integration tests with:
    pytest tests/integration/ -v
    pytest tests/integration/ -v -m "not llm" (skip tests that call a real model)
    pytest tests/integration/ -v -k "agent" (specific integration)
"""
