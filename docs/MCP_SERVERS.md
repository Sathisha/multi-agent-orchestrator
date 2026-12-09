# MCP servers

Agents can use tools from any [Model Context Protocol](https://modelcontextprotocol.io) server.
The backend is the MCP client (`backend/shared/services/mcp_client.py`, on the official
`mcp` Python SDK 2.x). It speaks protocol version 2026-07-28 and falls back to the older
`initialize` handshake for servers that don't support it yet.

## Adding a server

`POST /api/v1/mcp-servers/` (admin) with:

| Field | Meaning |
| --- | --- |
| `name` | Unique name. Tools are registered as `<name>_<tool>`. |
| `protocol` | `streamable-http` (default), `sse` (legacy servers), `stdio`, or `websocket` (bundled mcp-bridge only). `http` and `https` mean `streamable-http`. |
| `base_url` | The server URL, for example `https://example.com/mcp`. For `stdio`, the command line to run. |
| `auth_config` | `{"type": "bearer", "token": ...}`, `{"type": "api_key", "api_key": ..., "key_name": "X-API-Key"}`, `{"type": "basic", "username": ..., "password": ...}`, and optionally `"headers": {...}`. Secrets are write-only. |
| `env_vars` | Environment for `stdio` servers. Write-only. |

Saving a server connects once, lists its tools, resources and prompts, and creates one tool
per MCP tool (type `mcp_server`). `POST /mcp-servers/{id}/connect` refreshes the list: new
tools are added, changed descriptions and schemas are updated, and tools the server no longer
offers are set to `inactive`. Deleting a server deletes its tools.

Give an agent MCP tools the same way as any other tool, by adding them to its tool list. With native
tool calling (the default) the model calls them through the provider's own tool calling.
Tool results pass through the guardrail screen like any other tool output.

New MCP tools need a person's approval before each call unless the server marks them read-only
(`readOnlyHint: true`); see [CONFIGURATION.md](CONFIGURATION.md#tool-approvals). Change it on the
tool's page; refreshing the server keeps your choice.

## stdio servers

A `stdio` server is a command that runs on the backend host, so stdio is off by default. Turn it
on with `MCP_STDIO_ENABLED=true` only if you trust everyone who can add MCP servers. The
command gets a minimal environment (PATH, HOME and similar) plus the server's `env_vars`, not
the backend's own environment. Prefer running stdio servers behind the mcp-bridge container or
a Streamable HTTP wrapper.

## Settings

| Variable | Default | Meaning |
| --- | --- | --- |
| `MCP_STDIO_ENABLED` | `false` | Allow `stdio` servers. |
| `MCP_TIMEOUT_SECONDS` | `30` | Connect and per-request timeout. |
| `MCP_SERVER_ENABLED` | `false` | Serve agents and workflows as MCP tools at `/mcp`. |

## This platform as an MCP server

With `MCP_SERVER_ENABLED=true` the backend also serves its own agents and workflows as MCP
tools at `/mcp` (Streamable HTTP, stateless; protocol 2026-07-28, older clients still work).
Claude, IDEs and other MCP clients can then call them.

- **Auth:** one of this platform's API keys (Settings > API keys), sent as
  `Authorization: Bearer <key>` or `X-API-Key: <key>`. Requests without a valid key get 401.
- **What a caller sees:** active agents if the key's owner has `agent.execute`, active
  workflows if they have `workflow.execute`. A key with its own permission list is limited
  further to that list.
- **Tools:** `agent_<name>` takes `message` and an optional `session_id`. `chain_<name>` takes
  the workflow's input schema, or `message` if it has none. Names that clash get a short id
  suffix.
- **Runs** go through the normal execution path, so guardrails, tool limits, audit logging and
  tracing apply. A blocked or failed run comes back as a tool error. A run waiting for a tool
  approval comes back as a normal result with `status: awaiting_approval` and the pending calls;
  workflows can then be polled at `GET /api/v1/chains/executions/{id}/status`.

Example client config (Claude Desktop, Claude Code and most clients use this shape):

```json
{
  "mcpServers": {
    "orchestrator": {
      "type": "http",
      "url": "https://your-host/mcp/",
      "headers": {"Authorization": "Bearer <api key>"}
    }
  }
}
```

## Not done yet

- OAuth for remote servers (the SDK supports it; the settings screens don't yet).
- The frontend screens still use the old layout; they will be rebuilt around standard MCP
  server configs.
- OAuth for the MCP server (API keys only for now).
