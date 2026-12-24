# API

The backend is a FastAPI app. The complete, always-current reference is generated from the code:

- **Swagger UI:** http://localhost:8001/docs on a running stack
- **ReDoc:** http://localhost:8001/redoc
- **OpenAPI JSON:** http://localhost:8001/openapi.json, also committed as [docs/api/openapi.json](docs/api/openapi.json) (`make api-docs`). The frontend's TypeScript types are generated from that file, and CI checks both are current.

This page covers authentication and the most common calls. All paths are under `/api/v1`. Port 8001 is the Docker Compose default; inside the Compose network the backend listens on 8000.

## Authentication

Every route needs a login except `POST /api/v1/auth/login`, `POST /api/v1/auth/refresh`, `POST /api/v1/auth/register` (only when `SECURITY_ALLOW_SELF_REGISTRATION=true`), `GET /health` and `GET /metrics`. Without a token you get `401`; without the permission you get `403`. Roles and permissions are in [docs/ACCESS_CONTROL.md](docs/ACCESS_CONTROL.md).

### Sign in

```bash
curl -s -X POST http://localhost:8001/api/v1/auth/login \
  -H "Content-Type: application/json" \
  -d '{"email": "you@example.com", "password": "..."}'
```

```json
{ "access_token": "eyJ...", "refresh_token": "eyJ...", "token_type": "bearer", "expires_in": 1800 }
```

Send the access token on every call:

```bash
TOKEN=...   # access_token from above
curl http://localhost:8001/api/v1/agents -H "Authorization: Bearer $TOKEN"
```

Get a new access token with `POST /api/v1/auth/refresh` and `{"refresh_token": "..."}` as the JSON body. `GET /api/v1/auth/me/permissions` lists what the signed-in user may do.

### API keys

For machine-to-machine calls, create a key (shown once):

```bash
curl -X POST http://localhost:8001/api/v1/api-keys/ \
  -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -d '{"name": "CRM integration", "expires_at": "2027-12-31T23:59:59Z"}'
```

A key acts with its owner's permissions and is accepted only where an endpoint opts in. Today that is `POST /api/v1/chains/{chain_id}/execute` to start a run, and `GET /api/v1/chains/executions/{execution_id}/status` and `GET /api/v1/chains/executions/{execution_id}` to poll it. A key can only read runs its owner started; other runs answer 404. Send it as `X-API-Key: <key>`.

## Common calls

### Agents

```bash
# Create
curl -X POST http://localhost:8001/api/v1/agents \
  -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -d '{
    "name": "Q&A Agent",
    "type": "conversational",
    "system_prompt": "You are a helpful assistant.",
    "config": {"llm_provider": "ollama", "model_name": "llama3.2", "temperature": 0.7},
    "available_tools": []
  }'

# Run
curl -X POST http://localhost:8001/api/v1/agents/$AGENT_ID/execute \
  -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -d '{"input_data": {"message": "What is the capital of France?"}, "session_id": "demo-1"}'

# Past runs
curl http://localhost:8001/api/v1/agents/$AGENT_ID/executions -H "Authorization: Bearer $TOKEN"
```

A run can end with status `blocked` when a guardrail stops it; `output_data.guardrails` then holds the decision ([docs/GUARDRAILS.md](docs/GUARDRAILS.md)).

Other agent routes: `GET/PUT/DELETE /agents/{id}`, `/agents/{id}/activate|deactivate`, `/agents/{id}/memories`, `/agents/{id}/roles`, `/agents/refine-prompt`. Long-running and background runs live under `/agent-executor/`. `DELETE /agents/{id}` answers 409 while a workflow uses the agent and names the workflows; past runs are kept. `GET /agents/deleted` lists deleted agents and `POST /agents/{id}/restore` brings one back; if its name was taken, the answer has the new `name` and `renamed_from`.

### Workflows (chains)

```bash
# Start (returns 202 and an execution id)
curl -X POST http://localhost:8001/api/v1/chains/$CHAIN_ID/execute \
  -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -d '{"input_data": {"message": "Analyse this quarterly report..."}, "execution_name": "Q3 run"}'

# Poll
curl http://localhost:8001/api/v1/chains/executions/$EXECUTION_ID/status -H "Authorization: Bearer $TOKEN"

# Full result and logs
curl http://localhost:8001/api/v1/chains/executions/$EXECUTION_ID -H "Authorization: Bearer $TOKEN"
curl http://localhost:8001/api/v1/chains/executions/$EXECUTION_ID/logs -H "Authorization: Bearer $TOKEN"

# Guardrail checks of the run
curl http://localhost:8001/api/v1/chains/executions/$EXECUTION_ID/guardrails -H "Authorization: Bearer $TOKEN"
```

Status is one of `pending`, `running`, `paused`, `awaiting_approval`, `completed`, `failed`, `cancelled` or `blocked`. Cancel with `POST /chains/executions/{id}/cancel`, also while the run is `awaiting_approval`. `DELETE /chains/{id}` keeps past runs and answers 409 while a run is in progress.

`GET /chains/deleted` lists deleted workflows, `GET /chains/deleted/{id}` returns one with its steps, and `GET /chains/{id}/executions` still lists its runs. `POST /chains/{id}/restore` brings it back as it was. If it uses agents that are deleted too, the answer is 409 and names them; send `{"restore_agents": true}` to restore them with it, which also needs `agent.manage`. See [docs/workflow_usage.md](docs/workflow_usage.md).

### Chat

`POST /chat/sessions` with a `chain_id` (chat runs a workflow), then `POST /chat/sessions/{id}/messages`. History is at `GET /chat/sessions/{id}`.

### Models

```bash
curl -X POST http://localhost:8001/api/v1/llm-models/ \
  -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -d '{"name": "gpt-6-luna", "provider": "openai", "api_key": "sk-..."}'
```

The key is stored encrypted and is never returned. `GET /llm-models/discover-ollama` lists local Ollama models; `POST /llm-models/test` tries a model. Creating, changing and deleting models needs `system.configure`.

### Tools and MCP servers

- Tools: `GET/POST /tools`, `GET/PUT/DELETE /tools/{id}`, `POST /tools/{id}/execute`, `GET /tools/discover/`. See [docs/TOOLS.md](docs/TOOLS.md).
- MCP servers: `GET/POST /mcp-servers/`, `PUT/DELETE /mcp-servers/{id}`, `/mcp-servers/{id}/introspect`; OAuth with `POST /mcp-servers/{id}/oauth/authorize`, `POST /mcp-servers/oauth/callback` and `DELETE /mcp-servers/{id}/oauth`. Secrets are masked in responses. See [docs/MCP_SERVERS.md](docs/MCP_SERVERS.md).

### Knowledge base

`POST /rag/sources/pdf` (multipart upload) or `/rag/sources/website`, `GET /rag/sources`, `POST /rag/query`, and `POST /rag/agents/{agent_id}/sources/{source_id}` to attach a source to an agent.

### Admin

Users (`/auth/users`), roles (`/auth/roles`), audit logs (`/audit/logs`), monitoring (`/monitoring/...`) and guardrail statistics (`/guardrails/violations/stats`). Most need `super_admin`.

## Rate limits

The backend limits each client IP to 600 requests a minute, 10,000 an hour and bursts of 100, and returns `X-RateLimit-Limit` and `X-RateLimit-Remaining` headers. Over the limit you get `429`.

## Errors

Errors are JSON with a `detail` field. Validation errors (`422`) list each bad field.
