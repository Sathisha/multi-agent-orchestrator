# Tools in the AI Agent Framework

This document explains how to create, use, and integrate tools with agents in the AI Agent Framework.

## Table of Contents

- [Overview](#overview)
- [Types of Tools](#types-of-tools)
- [Creating Custom Tools](#creating-custom-tools)
- [Using MCP Tools](#using-mcp-tools)
- [Adding Tools to Agents](#adding-tools-to-agents)
- [How Tool Execution Works](#how-tool-execution-works)
- [Testing Tools](#testing-tools)
- [Best Practices](#best-practices)

## Overview

Tools extend agent capabilities by allowing them to perform actions beyond text generation. Agents can:
- Perform calculations
- Access filesystems
- Make HTTP requests
- Query databases
- Execute custom Python code
- And more...

When an agent with tools receives a user request, it decides whether a tool is needed, runs it, and uses the result in its answer. How it decides depends on the model (see [How Tool Execution Works](#how-tool-execution-works)).

## Types of Tools

### 1. Custom Tools

Custom tools are Python functions you write and register in the system.

> **User-written tools are off by default.** Set `CUSTOM_TOOLS_ENABLED=true` to allow them. With the Docker Compose setup and `TOOL_RUNNER_TOKEN` set, every tool call runs in the tool-runner sandbox: a throwaway container with no network (unless the tool has `network_access: true`, and then only to the hosts in its `allowed_hosts`), a read-only filesystem, none of the server's secrets (only the tool's own, in `context["secrets"]`) and hard CPU, memory and process limits. Built-in and sample tools always run. See [CUSTOM_TOOL_SANDBOX.md](CUSTOM_TOOL_SANDBOX.md).

### 2. MCP Tools

MCP (Model Context Protocol) tools are provided by external servers. You can register MCP servers and discover their tools, resources and prompts, but **agents can't call MCP tools yet**. Moving to a standard MCP client on the current spec is on the [roadmap](../ROADMAP.md).

## Creating Custom Tools

### Step 1: Define Tool Code

Create a Python function with the signature `execute(*args, **kwargs) -> dict`:

```python
def execute(operation: str, a: float, b: float) -> dict:
    '''Calculator tool for basic math operations.'''
    operations = {
        'add': lambda x, y: x + y,
        'subtract': lambda x, y: x - y,
        'multiply': lambda x, y: x * y,
        'divide': lambda x, y: x / y if y != 0 else None
    }
    
    if operation not in operations:
        return {'error': f'Unknown operation: {operation}'}
    
    result = operations[operation](a, b)
    
    if result is None:
        return {'error': 'Division by zero'}
    
    return {
        'operation': operation,
        'a': a,
        'b': b,
        'result': result
    }
```

### Step 2: Define Input Schema

Specify the expected parameters using JSON Schema:

```json
{
  "type": "object",
  "properties": {
    "operation": {
      "type": "string",
      "enum": ["add", "subtract", "multiply", "divide"],
      "description": "The mathematical operation to perform"
    },
    "a": {
      "type": "number",
      "description": "First operand"
    },
    "b": {
      "type": "number",
      "description": "Second operand"
    }
  },
  "required": ["operation", "a", "b"]
}
```

### Step 3: Register the Tool

#### Via API:

```bash
curl -X POST http://localhost:8001/api/v1/tools \
  -H "Authorization: Bearer YOUR_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "name": "calculator",
    "description": "Performs basic mathematical operations",
    "version": "1.0.0",
    "tool_type": "custom",
    "code": "def execute(operation: str, a: float, b: float) -> dict: ...",
    "input_schema": { ... },
    "output_schema": { ... },
    "category": "math",
    "tags": ["calculator", "math"],
    "timeout_seconds": 30
  }'
```

#### Via Python:

```python
from shared.services.tool_registry import ToolRegistryService
from shared.models.tool import ToolRequest, ToolType

tool_request = ToolRequest(
    name="calculator",
    description="Performs basic mathematical operations",
    tool_type=ToolType.CUSTOM,
    code=calculator_code,
    input_schema=input_schema,
    output_schema=output_schema,
    category="math",
    tags=["calculator", "math"],
    timeout_seconds=30
)

tool_service = ToolRegistryService(session)
tool = await tool_service.create_tool(
    user_id="user-id",
    tool_request=tool_request
)
```

## Using MCP Tools

Register servers on the **MCP Servers** page (Super Admin) or with `POST /api/v1/mcp-servers/`. Stdio servers listed in `infrastructure/docker/mcp-bridge/servers.json` (by default the filesystem server, rooted at `./data`) are exposed over HTTP by the `mcp-bridge` container.

Discovery works; calling MCP tools from an agent run does not yet.

### Discovering MCP Tools

```bash
curl http://localhost:8001/api/v1/tools/discover/ \
  -H "Authorization: Bearer YOUR_TOKEN"
```

## Adding Tools to Agents

### Option 1: During Agent Creation

```bash
curl -X POST http://localhost:8001/api/v1/agents \
  -H "Authorization: Bearer YOUR_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "name": "Math Assistant",
    "description": "An agent that can perform calculations",
    "type": "task",
    "status": "active",
    "system_prompt": "You are a helpful math assistant.",
    "config": {
      "model_name": "tinyllama",
      "llm_provider": "ollama",
      "temperature": 0.3,
      "max_tokens": 500
    },
    "available_tools": ["calculator-tool-id"]
  }'
```

### Option 2: Update Existing Agent

```bash
curl -X PUT http://localhost:8001/api/v1/agents/{agent_id} \
  -H "Authorization: Bearer YOUR_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "available_tools": ["calculator-tool-id", "greeter-tool-id"]
  }'
```

## How Tool Execution Works

There are two paths. Both run after the input guardrail, and both screen tool results as untrusted data before the model sees them ([GUARDRAILS.md](GUARDRAILS.md)).

**Native tool calling** (OpenAI, Azure OpenAI, Anthropic, Google Gemini and Ollama; the default):

1. The agent's tools are sent to the model as tool definitions built from their input schemas.
2. The model asks for tool calls; each one runs through `ToolRegistryService` (in the sandbox for custom tools) and the screened result goes back to the model.
3. This repeats until the model answers, up to `AGENT_RUNTIME_MAX_STEPS` model calls and `AGENT_RUNTIME_MAX_TOOL_CALLS` tool runs.

**Prompt-based tool picking** (other providers, models that reject tools, and `AGENT_RUNTIME_NATIVE_TOOLS=false`):

1. **Analysis**: `ToolExecutorService` asks the model which tool, if any, fits the user input, with a keyword fallback.
2. **Execution**: it extracts the parameters and runs the tool.
3. **Integration**: the screened results are added to the system prompt.
4. **Response**: the model is called once more and answers with the results in context.

### Example Flow

**User Input:** "What is 15 plus 27?"

**Agent Processing:**
```
1. Detect tool needed: calculator
2. Extract parameters: {operation: "add", a: 15, b: 27}
3. Execute tool → Result: {result: 42}
4. Add to context: "Tool Execution Results: calculator returned 42"
5. LLM Response: "The sum of 15 and 27 is 42."
```

## Testing Tools

### Test Tool Directly

```bash
# Create tool
TOOL_ID=$(curl -X POST http://localhost:8001/api/v1/tools \
  -H "Authorization: Bearer $TOKEN" \
  -d @calculator_tool.json | jq -r '.id')

# Execute tool
curl -X POST "http://localhost:8001/api/v1/tools/$TOOL_ID/execute" \
  -H "Authorization: Bearer $TOKEN" \
  -d '{
    "inputs": {"operation": "add", "a": 5, "b": 3}
  }'
```

### Test Tool with Agent

```bash
# Create agent with tool
AGENT_ID=$(curl -X POST http://localhost:8001/api/v1/agents \
  -H "Authorization: Bearer $TOKEN" \
  -d @math_agent.json | jq -r '.id')

# Execute agent
curl -X POST "http://localhost:8001/api/v1/agents/$AGENT_ID/execute" \
  -H "Authorization: Bearer $TOKEN" \
  -d '{
    "input_data": {"message": "Calculate 8 times 9"}
  }'
```

### Automated Tests

Run the tool test suite:

```bash
# Run all tool tests
make test-tools

# Run specific test file
docker compose exec backend pytest tests/integration/test_tool_execution.py -v

# Run specific test
docker compose exec backend pytest tests/integration/test_agent_with_tools.py::TestAgentWithTools::test_agent_uses_calculator_for_addition -v
```

## Best Practices

### 1. Tool Design

- **Single Responsibility**: Each tool should do one thing well
- **Clear Descriptions**: Help the routing logic select the right tool
- **Structured Output**: Always return a dict with predictable keys
- **Error Handling**: Return `{"error": "message"}` for failures

### 2. Input Schemas

- **Be Specific**: Use enums for limited choices
- **Provide Descriptions**: Help parameter extraction
- **Set Defaults**: Where appropriate
- **Validate Types**: Use proper JSON Schema types

### 3. Security

- **Timeout Limits**: Set appropriate timeouts (default: 30s)
- **Input Validation**: Validate all inputs in your tool code
- **Resource Limits**: Be mindful of resource usage
- **Sandboxing**: With `TOOL_SANDBOX_BACKEND=runner` (the Compose default) tools run in a disposable container with no access to the backend's network or secrets. Tools only get internet access with `"network_access": true`, only to the hosts listed in `"allowed_hosts"` (for example `["api.example.com", "*.wikipedia.org"]`, or `["*"]` for any public host), and never reach internal services or private addresses. API keys go in the tool's `secrets` (write-only, encrypted, read from `context["secrets"]`), not in its code. Only `httpx`, `requests`, `beautifulsoup4`, `pytz` and the standard library are available (see [CUSTOM_TOOL_SANDBOX.md](CUSTOM_TOOL_SANDBOX.md))

### 4. Performance

- **Keep Tools Fast**: Aim for <1 second execution time
- **Cache When Possible**: Store frequently accessed data
- **Async Operations**: Use async/await for I/O operations
- **Batch When Possible**: Design tools to handle multiple items

### 5. Testing

- **Unit Test Tools**: Test tools independently first
- **Integration Test Agents**: Test agents with tools together
- **Test Error Cases**: Ensure graceful error handling
- **Test Edge Cases**: Empty inputs, large inputs, etc.

### 6. Agent Configuration

- **Choose Right Model**: Match model capability to complexity
- **System Prompts**: Guide the agent on tool usage
- **Temperature**: Lower for tool-heavy agents (0.3-0.5)
- **Max Tokens**: Ensure enough for tool results + response

## Troubleshooting

### Tool Not Being Called

**Symptom**: Agent doesn't use available tools

**Causes**:
- Tool description doesn't match user input
- Tool not in agent's `available_tools` list
- Routing logic not detecting need for tool
- It is a user-written tool and `CUSTOM_TOOLS_ENABLED` is `false`, or `TOOL_RUNNER_TOKEN` is not set

**Solution**:
- Improve tool description with keywords
- Check agent configuration
- Review logs for routing decisions

### Tool Execution Failures

**Symptom**: Tool executes but returns errors

**Causes**:
- Invalid parameters
- Tool timeout
- Runtime errors in tool code
- The tool imports a package the sandbox doesn't have, or reaches a host that isn't in its `allowed_hosts` (the egress proxy logs every refusal: `docker compose logs tool-egress-proxy`)

**Solution**:
- Test tool directly with known inputs
- Check tool code for bugs
- Increase timeout if needed
- Review error logs

### MCP Tools Not Available

**Symptom**: MCP tools not discovered

**Causes**:
- `mcp-bridge` container not running
- MCP server configuration issues
- Network connectivity problems

**Solution**:
```bash
docker compose ps mcp-bridge
docker compose logs mcp-bridge
docker compose restart mcp-bridge
```

## Examples

### Example 1: Weather Tool (network access)

A tool that calls an outside API needs `"network_access": true` and the API's host in `"allowed_hosts"`, for example `["api.open-meteo.com"]`. The sandbox blocks every other host and all private addresses.

```python
import httpx

def execute(latitude: float, longitude: float) -> dict:
    '''Current weather for a location (Open-Meteo, no API key needed).'''
    try:
        response = httpx.get(
            "https://api.open-meteo.com/v1/forecast",
            params={"latitude": latitude, "longitude": longitude, "current_weather": "true"},
            timeout=5,
        )
        response.raise_for_status()
        return response.json()["current_weather"]
    except Exception as e:
        return {"error": str(e)}
```

Don't put API keys in tool code: anyone who can read the tool can read the key. Per-tool secrets, passed to the tool at call time, are built but not yet on `master`.

### Example 2: Text Statistics (no network)

```python
import re
from collections import Counter

def execute(text: str, top: int = 5) -> dict:
    '''Word count and most common words.'''
    words = re.findall(r"[a-zA-Z']+", text.lower())
    return {
        "words": len(words),
        "sentences": len(re.findall(r"[.!?]+", text)) or 1,
        "top_words": Counter(words).most_common(top),
    }
```

Tools can't reach the application's database, Redis or any other internal service, by design. Expose data to agents through the knowledge base or an API instead.

## Further Reading

- [CUSTOM_TOOL_SANDBOX.md](CUSTOM_TOOL_SANDBOX.md): how tool code is isolated
- [Model Context Protocol](https://modelcontextprotocol.io/)
- API reference on a running stack: http://localhost:8001/docs
