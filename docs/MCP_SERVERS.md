# MCP servers

Agents can use tools from any [Model Context Protocol](https://modelcontextprotocol.io) server.
The backend is the MCP client (`backend/shared/services/mcp_client.py`, on the official
`mcp` Python SDK 2.x). It speaks protocol version 2026-07-28 and falls back to the older
`initialize` handshake for servers that don't support it yet.

## Adding a server

In the web UI: **MCP Servers > Add server** (needs `system.configure`). Through the API,
`POST /api/v1/mcp-servers/` with:

| Field | Meaning |
| --- | --- |
| `name` | Unique name. Tools are registered as `<name>_<tool>`. |
| `protocol` | `streamable-http` (default), `sse` (legacy servers), `stdio`, or `websocket` (bundled mcp-bridge only). `http` and `https` mean `streamable-http`. |
| `base_url` | The server URL, for example `https://example.com/mcp`. For `stdio`, the command line to run. |
| `auth_config` | `{"type": "oauth"}` (see [OAuth](#oauth)), `{"type": "bearer", "token": ...}`, `{"type": "api_key", "api_key": ..., "key_name": "X-API-Key"}`, `{"type": "basic", "username": ..., "password": ...}`, and optionally `"headers": {...}`. |
| `env_vars` | Environment for `stdio` servers. |

Secrets in `auth_config` (everything except `type`, `key_name`, `header_name`, `username`,
`client_id`, `scope` and `token_endpoint_auth_method`) and all `env_vars` values are encrypted
at rest with `SECURITY_ENCRYPTION_KEY` and come back from the API as `********`. Sending
`********` back in an update keeps the stored value. `PUT /mcp-servers/{id}` is a partial
update: fields you leave out keep their value.

Saving a server connects once, lists its tools, resources and prompts, and creates one tool
per MCP tool (type `mcp_server`). `POST /mcp-servers/{id}/introspect` (**Reconnect** in the UI)
refreshes the list: new tools are added, changed descriptions and schemas are updated, and
tools the server no longer offers are set to `inactive`. Deleting a server deletes its tools.

## OAuth

Remote servers that follow the [MCP authorization spec](https://modelcontextprotocol.io/specification/2026-07-28/basic/authorization)
(OAuth 2.1, 2025-06-18 and later) use `{"type": "oauth"}`. The SDK's OAuth client does the
spec's steps: protected resource metadata discovery (RFC 9728), authorization server metadata
(RFC 8414 or OpenID Connect discovery), PKCE, the `resource` parameter (RFC 8707), issuer checks
on the response (RFC 9207), scope step-up and token refresh.

1. Add the server with authentication **OAuth**. It is saved with status
   `authorization_required`.
2. On the server's page, choose **Authorize**. The backend sends one request to the server,
   follows its 401 to the authorization server, registers this install as a client if needed,
   and returns the authorization URL. The browser goes there and the user signs in.
3. The authorization server sends the browser back to `MCP_OAUTH_REDIRECT_URL` (the frontend's
   `/mcp/oauth/callback` page), which posts the response to
   `POST /api/v1/mcp-servers/oauth/callback`. The backend checks that the state is known, unused,
   less than 10 minutes old and was started by the same user, checks the issuer, exchanges the
   code and stores the tokens. It then connects and lists the server's tools.

Tokens are renewed with the refresh token when they expire. If the server stops accepting them
(revoked, refresh failed), the server's status becomes `authorization_required` and tool calls
fail with a message to authorize again. **Disconnect** (`DELETE /mcp-servers/{id}/oauth`)
forgets the tokens and the client registration. Changing the server's URL or authentication
settings does the same.

**Whose grant is it?** Tokens belong to the server entry, not to a user: every agent that uses
the server's tools acts with the access of the person who authorized it, the same as a bearer
token in `auth_config`. Authorize with an account whose access suits every agent that can use
the tools.

**Client registration**, in the spec's order of preference:

| How | When | Configure |
| --- | --- | --- |
| Pre-registered client | You registered an OAuth client with the authorization server yourself. | `client_id` and, for confidential clients, `client_secret` in `auth_config` (sent with `client_secret_post`; set `token_endpoint_auth_method` to `client_secret_basic` if needed). Register `MCP_OAUTH_REDIRECT_URL` as its redirect URI. |
| Client ID Metadata Document | The authorization server advertises `client_id_metadata_document_supported` and this install is reachable over public HTTPS. | Set `MCP_OAUTH_CLIENT_METADATA_URL` to `https://<public host>/api/v1/mcp-oauth/client-metadata.json`. The backend serves that document (no login needed). |
| Dynamic client registration | Otherwise, if the authorization server supports it (RFC 7591). | Nothing. |

`auth_config.scope` adds scopes to the ones the server asks for in its 401 challenge.

OAuth works with the `streamable-http` and `sse` transports. Every request the OAuth flow makes
(metadata, registration, token) goes through the same private-address guard as the MCP traffic,
so an authorization server on an internal host needs `OUTBOUND_ALLOWED_PRIVATE_HOSTS`.

Storage: table `mcp_server_oauth`, one row per server, deleted with it. Tokens, the client
registration and the pending PKCE verifier are Fernet-encrypted; the API only returns
`oauth: {authorized, authorized_at, expires_at, refreshable, scope, issuer, registration}`.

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
| `MCP_OAUTH_REDIRECT_URL` | `http://localhost:3000/mcp/oauth/callback` | Where authorization servers send the browser back: the frontend's `/mcp/oauth/callback` page, as users reach it. |
| `MCP_OAUTH_CLIENT_METADATA_URL` | unset | Public HTTPS URL of this install's Client ID Metadata Document. Unset: dynamic client registration. |
| `MCP_OAUTH_CLIENT_NAME` | `Multi-Agent Orchestrator` | Client name on consent screens. |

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

- OAuth for this platform's own MCP server at `/mcp` (API keys only for now).
- Per-user OAuth grants for remote servers (today one grant per server).
- Two backend workers refreshing the same expired token at the same moment can race if the
  authorization server rotates refresh tokens; the loser then needs a new authorization.
