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

Give an agent MCP tools the same way as any other tool, by adding them to its tool list. With
`AGENT_RUNTIME_NATIVE_TOOLS=true` the model calls them through the provider's own tool calling.
Tool results pass through the guardrail screen like any other tool output.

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

## Not done yet

- OAuth for remote servers (the SDK supports it; the settings screens don't yet).
- The frontend screens still use the old layout; they will be rebuilt around standard MCP
  server configs.
- Exposing this project's agents and chains as an MCP server (planned for v0.3).
