# Upgrade notes

## From v0.1.0 to the December 2026 `master`

This release closes the open API, sandboxes custom tools, makes guardrails mandatory and replaces the dependency setup. Most of it needs no action, but a few steps must happen in order, and some API clients will need changes.

### Before you pull

1. **Back up** the database and the ChromaDB volume:
   ```bash
   docker compose exec postgres pg_dump -U postgres ai_agent_framework > backup.sql
   docker run --rm -v multi-agent-orchestrator_chroma_data:/data -v "$(pwd)":/backup alpine tar czf /backup/chroma.tar.gz /data
   ```
   (Volume names start with your Compose project name; check `docker volume ls`.)
2. **Set the encryption key first.** A migration encrypts every stored LLM API key with `SECURITY_ENCRYPTION_KEY` (or, if that is empty, a key derived from `SECURITY_SECRET_KEY`). Decide on both values now and keep them: if either changes later, stored keys can't be decrypted and must be typed in again.
   ```bash
   python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"   # SECURITY_ENCRYPTION_KEY
   openssl rand -hex 32                                                                        # SECURITY_SECRET_KEY, if still the default
   ```
   Changing `SECURITY_SECRET_KEY` signs everyone out once. `SECURITY_SECRET_KEY` is now required: Compose stops without it, and the backend refuses the old placeholder outside `ENVIRONMENT=development`.
3. **Add a tool-runner token** if you use custom tools: `TOOL_RUNNER_TOKEN=$(openssl rand -hex 32)` in `.env`.
4. **Set `POSTGRES_PASSWORD`**, which Compose now requires. See [below](#set-the-database-password) if you never set one.

See [CONFIGURATION.md](CONFIGURATION.md) for every variable.

#### Set the database password

Compose used to fall back to the password `postgres`. It now stops until `POSTGRES_PASSWORD` is in `.env`. If yours is already set there, nothing changes.

Postgres only reads the variable when it creates the volume, so an existing database keeps its old password until you change it inside Postgres. If you never set one:

1. Put the current password in `.env`, `POSTGRES_PASSWORD=postgres`, and start the stack as usual. That is enough to upgrade.
2. Then replace it. Generate one with `openssl rand -hex 32` (letters and digits only, because it goes into a URL) and set it in the database:
   ```bash
   docker compose exec postgres psql -U postgres -d ai_agent_framework -c "ALTER USER postgres PASSWORD '<new password>'"
   ```
3. Put the same value in `.env` and run `docker compose up -d`.

For the production package, add `-f docker-compose.prod.yml` to each command. If you changed `POSTGRES_USER` or `POSTGRES_DB`, use those names instead.

### Upgrade

```bash
git pull
docker compose down
docker network rm tool-egress   # once: the network is now internal, and Docker can't change an existing one
docker compose up -d --build
```

The backend runs the Alembic migrations on start (`ENABLE_MIGRATIONS=true`). They:

- seed the four roles and eleven permissions (replacing the old role seed scripts);
- **drop the `tenants` and `tenant_users` tables** left over from the removed multi-tenancy (nothing reads them; this can't be undone without the backup);
- widen and encrypt `llm_models.api_key`;
- encrypt the secrets already stored on MCP servers (`auth_config` secrets and `env_vars`) and add the `mcp_server_oauth` table;
- give every active user without a role the default `standard_user` role.

**Agent memories are kept.** Their Chroma collections were named `tenant_<t>_agent_<agent_id>` and are now `agent_<agent_id>`. Nothing needs doing: each agent's collection is renamed the first time the agent uses memory. To rename them all at once (for example before your next ChromaDB backup), run

```bash
docker compose exec backend python scripts/migrate_memory_collections.py --dry-run   # shows what would change
docker compose exec backend python scripts/migrate_memory_collections.py
```

It needs no embedding model and is safe to run twice. If an agent has more than one legacy collection, the `tenant_default_...` one is used and the others are listed and left in place; delete them once you've checked they aren't needed.

On first start Ollama also pulls `llama-guard3:1b` (about 1.6 GB). Agent runs are blocked until it is available.

For the production package, pull the new images and recreate:

```bash
cd deployment
docker compose -f docker-compose.prod.yml pull
docker compose -f docker-compose.prod.yml down
docker network rm tool-egress
docker compose -f docker-compose.prod.yml up -d   # Ollama pulls llama-guard3:1b on start; runs are blocked until it is there
```

Pull the images even if you only change `.env`: the Ollama image published with v0.1.0 doesn't pull `llama-guard3:1b`, and with it every agent run stays `blocked`. Check with `docker compose -f docker-compose.prod.yml exec ollama ollama list`. The production Compose file now also passes `AGENT_RUNTIME_MAX_STEPS` and `AGENT_RUNTIME_MAX_TOOL_CALLS` to the backend.

### What changes for users and API clients

| Change | What to do |
|---|---|
| **Every API route needs a login** except `/auth/login`, `/auth/register` (when enabled), `/auth/refresh` and `/health`. Role checks apply on every route. | Send `Authorization: Bearer <token>`. API keys (`X-API-Key`) only work on `POST /api/v1/chains/{id}/execute` and on polling that run's status and result. See [ACCESS_CONTROL.md](ACCESS_CONTROL.md). |
| **Self-registration is off.** | Admins create users on the Users page, or set `SECURITY_ALLOW_SELF_REGISTRATION=true`. |
| **Roles now matter.** `standard_user` can view and run agents and workflows but not edit them. | Give builders `service_user` and administrators `super_admin`. |
| **LLM API keys are never returned** by `/llm-models`. | Clients that read keys back must keep their own copy. |
| **OpenAI shuts down `gpt-4o`, `gpt-4o-mini`, `gpt-4.1` and `gpt-4.1-mini` on 14 January 2027**, and `gpt-4` and `gpt-3.5-turbo` are already gone ([list](https://developers.openai.com/api/docs/deprecations)). Claude 3, Claude Sonnet 4.5 and Claude Opus 4.1 are [retired](https://platform.claude.com/docs/en/about-claude/model-deprecations) too. | Agents keep the model they were saved with. Add a current model on the LLM Models page, such as `gpt-6-luna` or `claude-sonnet-5-6`, and select it in each agent that uses one of these. Check `max_tokens` as well: [it includes reasoning](CONFIGURATION.md#agent-runtime). |
| **Guardrails run on every agent run** and fail closed. Runs and chains can end with status `blocked`. | Handle `blocked` in API clients. For local development without a classifier, set `GUARDRAILS_CLASSIFIER=none` and `GUARDRAILS_ALLOW_RULES_ONLY=true`. See [GUARDRAILS.md](GUARDRAILS.md). |
| **User-written tools are off** (`CUSTOM_TOOLS_ENABLED=false`). Built-in and sample tools still run. | To turn them back on, set `TOOL_RUNNER_TOKEN` and `CUSTOM_TOOLS_ENABLED=true`. They then run in the sandbox with no network unless the tool has `network_access: true` and `allowed_hosts`. Tools that imported packages other than `httpx`, `requests`, `beautifulsoup4` and `pytz`, or reached internal services, need rewriting. See [CUSTOM_TOOL_SANDBOX.md](CUSTOM_TOOL_SANDBOX.md). |
| **No more `admin` / `admin`.** New installs get a generated admin password, printed once in the backend log, or `SEED_ADMIN_PASSWORD`. Existing accounts are unchanged; the seed warns if the admin still has password `admin`. | Change it: `POST /api/v1/auth/change-password`. |
| **Website sources and MCP server URLs can't reach private addresses** (400 on create). | List trusted internal hosts in `OUTBOUND_ALLOWED_PRIVATE_HOSTS`. |
| **Superset has no built-in secrets any more** (`--profile extras` only). It used to connect to Postgres as `postgres`/`postgres` whatever `.env` said, and fell back to the public `SUPERSET_SECRET_KEY` `your-secret-key-here`. It now uses `POSTGRES_USER`, `POSTGRES_PASSWORD` and `POSTGRES_DB`, and won't start without `SUPERSET_SECRET_KEY` and `SUPERSET_ADMIN_PASSWORD`. | If you run Superset, set `SUPERSET_SECRET_KEY=$(openssl rand -hex 32)` in `.env`. Changing it signs Superset users out and makes secrets Superset stored (database connection passwords) unreadable, so re-enter those. |
| **Only the web UI is published** (prod compose); the dev compose publishes everything on `127.0.0.1`. Kong, Keycloak and Superset need `--profile extras`; Fluentd needs `--profile logging` (and `docker-compose.logging.yml` to receive logs). | API callers on other machines use `http://<host>:3000/api/...` or set `BACKEND_BIND_ADDRESS`. To open the dev UI to your network, set `PUBLIC_BIND_ADDRESS=0.0.0.0`. |
| **Valkey replaces Redis** (`valkey/valkey:9.2.1-alpine`, BSD 3-Clause) in both compose files, on a new `valkey_data` volume. Valkey can't read files written by Redis 7.4+, and the cache only holds health checks and alert status, so it starts empty. | Nothing to change: the service is still called `redis` and `REDIS_URL` is the same. Remove the old volume when you like: `docker volume ls -q \| grep redis_data`, then `docker volume rm <name>`. |
| **Agents call tools through the provider's own tool calling** (OpenAI, Azure OpenAI, Anthropic, Google Gemini and Ollama). The model calls an agent's tools itself, can call several and see their results before answering. The prompt that used to pick one tool first is gone, and so are `AGENT_RUNTIME_NATIVE_TOOLS` (now ignored) and `output_data.tool_calling`. **An agent with tools on a model that can't call tools now fails**, with an error naming the model. Azure OpenAI is now called with API version `2024-10-21`. | Move agents that have tools off models without tool calling (for example `gemma3` or `deepseek-r1` on Ollama), or remove their tools. Remove `AGENT_RUNTIME_NATIVE_TOOLS` from `.env`. Agents whose prompts were tuned to the old picker may call tools more or differently. Run `backend/scripts/check_native_tools.py` to check your models. See [CONFIGURATION.md](CONFIGURATION.md#agent-runtime). |
| **OpenTelemetry tracing** of chain runs, agent runs, model calls and tool calls (GenAI semantic conventions, OTLP gRPC export). Off by default; prompts, model output and tool arguments are never put on spans. | Opt in with `TRACING_ENABLED=true` and point `OTEL_EXPORTER_OTLP_ENDPOINT` at your collector. Log lines then carry `trace_id` and `span_id`. See [TRACING.md](TRACING.md). |
| **`POST /api/v1/auth/refresh` takes a JSON body** `{"refresh_token": "..."}` instead of a `?refresh_token=` query parameter, so tokens stay out of URLs and logs. | Send the token in the body. |
| **`PUT /api/v1/tools/{id}` is a partial update**: only the fields you send change. Tool responses now include `code`, `entry_point`, `timeout_seconds`, `mcp_server_id` and `mcp_tool_name`. `POST /tools/{id}/execute` no longer needs `tool_id` in the body. | Nothing; full bodies still work. |
| **`GET /api/v1/agents/{id}/memories` returns `{items, total, limit, offset}`** instead of a bare list (it failed with a 500 before), and `limit` is capped at 200. New: `DELETE /agents/{id}/memories/{memory_id}` and `DELETE /agents/{id}/memories`. The old unmounted `/memory/*` routes are gone. | Read `items`. See [MEMORY.md](MEMORY.md). |
| **The agent page's "Context Memory Enabled" switch now works.** It used to be saved but ignored, so every agent stored memories. | Agents saved with the switch off stop storing and recalling memories. Turn it back on, or set `config.memory_enabled: true`, to keep the old behaviour. |
| **OAuth for remote MCP servers** (MCP authorization spec), and rebuilt MCP Servers screens. `PUT /api/v1/mcp-servers/{id}` is now a partial update; responses add `oauth` and `last_error`; status can be `authorization_required`. `POST /mcp-servers/{id}/introspect` answers 409 when a server needs authorization and 502 when it can't be reached. | In production set `MCP_OAUTH_REDIRECT_URL` to `https://<your host>/mcp/oauth/callback`. See [MCP_SERVERS.md](MCP_SERVERS.md#oauth). |
| **Tool approvals.** Tools can be marked "Needs approval": an agent's call then waits for a user with the new `tool.approve` permission (given to `service_user` and `super_admin`), on the new **Tool Approvals** page. Agent runs and workflow runs can end a request with status `awaiting_approval`; the chain status response has `pending_approvals`, and MCP callers get a non-error result saying the run is waiting. **Tools discovered on an MCP server from now on need approval unless the server marks them read-only;** existing tools are unchanged. Chat now runs workflows as the signed-in user (it used to run them with no user, which also skipped knowledge-base retrieval). | Handle `awaiting_approval` in API clients by polling until the run finishes. Mark side-effecting tools on their tool page. Optional: `TOOL_APPROVAL_TIMEOUT_HOURS` (default 24) and `TOOL_APPROVAL_ALLOW_SELF_APPROVAL` (default `true`). See [CONFIGURATION.md](CONFIGURATION.md#tool-approvals). |
| **Approval steps in workflows.** A new node type `approval` pauses a workflow until a `tool.approve` holder decides, on the same page (now called **Approvals**) and API as tool approvals. Entries have a `kind` (`tool_call` or `workflow_step`), and `agent_execution_id` is empty for a workflow step. A rejected step ends the run as `cancelled` unless the step is set to continue. | Run the migrations (`c5e9f3a7b2d4`). Clients of `/api/v1/tool-approvals` must accept entries without `agent_execution_id`. See [CONFIGURATION.md](CONFIGURATION.md#approval-steps-in-workflows). |
| **Input steps in workflows.** A new node type `input` pauses a workflow until a `tool.approve` holder fills in its fields, on the **Approvals** page and API. Entries can have the `kind` `workflow_input`, with `input_fields` and, once answered, `input_values`. | No migration. Clients of `/api/v1/tool-approvals` must accept the new `kind`. See [CONFIGURATION.md](CONFIGURATION.md#input-steps-in-workflows). |
| **Alerts for waiting approvals.** The backend can send an email or call a webhook when something waits for approval or input. Off by default. | Run the migrations (`b3d7f1a9c5e2`). Optional: the `NOTIFICATIONS_*` settings. See [CONFIGURATION.md](CONFIGURATION.md#alerts-outside-the-app). |
| **Runs survive a backend restart.** An agent or workflow run that is in progress when the backend stops is picked up again instead of staying `running`. A tool call that was running at that moment is not repeated. Workflow runs left `running` by earlier versions are marked `failed` an hour after they started. Cancelling a workflow now also stops it before its next step; it used to run on. | Run the migrations (`e7a2b5c9d4f6`). Optional: `RUN_RECOVERY_MAX_ATTEMPTS` and `RUN_RECOVERY_MAX_AGE_HOURS`. See [CONFIGURATION.md](CONFIGURATION.md#runs-and-restarts). |
| **Step timeouts and retries work.** The workflow editor always had these settings, but nothing used them. They now apply to agent steps (see [CONFIGURATION.md](CONFIGURATION.md#step-timeouts-and-retries)). The editor also stored a 30 second timeout on every step it saved; the migration `a9c4e6b8d2f1` removes exactly that value, so those steps keep running without a limit. | Run the migrations. If you typed in another timeout or retries, check them, because they now take effect. If you meant 30 seconds, set it again. A workflow whose values are out of range (more than 5 retries, a delay over 60 seconds) doesn't start until they are corrected. |
| **A workflow join no longer gets lost** when the last branch it waits for is skipped by a condition. The run used to end as completed without running the join and the steps after it. | Nothing. |
| **Saving a workflow in the editor keeps node settings and edge conditions.** The editor didn't load them, so opening a workflow and saving it erased both. | Check workflows that were re-saved in the editor for missing edge conditions. |
| **`POST /api/v1/agents` keeps `status`.** It used to ignore it and save every new agent as `draft`, so an agent made with the create wizard (Status: Active) couldn't be run from Chat & Test until its status was saved again. Without `status` an agent is still `draft`. | Nothing. Agents created earlier are unchanged: set them to Active on their Configuration tab. |
| **Workflow edge conditions set to Equals, Starts With or Ends With now work.** The edge dialog saved operators the engine didn't know, so those edges never fired. The dialog now saves `eq`, adds Not Equals and Exists, and takes nested fields such as `data.category`. | Check workflows that have such edges: they will now route as drawn, where before the edge was always skipped. |
| **Deleting a workflow that has run, or an agent, no longer fails with a 500.** Both disappear from lists and can't be opened or run, but their runs, chats and memories stay in the database and readable by id through the API. An agent that a workflow uses isn't deleted: the answer is 409 and names the workflows. Neither is a workflow with a run in progress (409). Chats of a deleted workflow take no more messages (409). Saving a workflow with an agent that doesn't exist now answers 400 instead of 500. | Handle 409 on `DELETE /agents/{id}` and `DELETE /chains/{id}`. To erase what an agent remembers, clear its memories before you delete it. SQL reports on `agents` and `chains` should skip rows with `is_deleted`. |
| **Deleted workflows and agents can be restored**, from **Deleted** on the Workflows and Agents pages or with `POST /chains/{id}/restore` and `POST /agents/{id}/restore`. The Deleted page also shows the past runs of a deleted workflow. A deleted agent now keeps its roles and knowledge sources. | No migration. An agent deleted before this change comes back without its roles and knowledge sources: assign them again, because an agent with no source assigned searches all sources of the user who runs it. |
| **Role and permission responses** under `/auth/roles` and `/auth/permissions` now include `display_name`, `is_system_role`, `permission_level`, `resource` and `action`; user responses include `status`. | Nothing. |

### What changes for developers

- **Python 3.13.** The backend image is `python:3.13-slim`; `requires-python` is `<3.14`.
- **uv and `uv.lock` replace `requirements.txt`.** Edit `backend/pyproject.toml`, run `make lock`, commit both. Local environment: `cd backend && uv sync --frozen`.
- **`npm ci`** works again in `frontend/`; `package-lock.json` is in sync.
- **TanStack Query v5** replaces `react-query` v3 in the frontend. Query `onSuccess` callbacks are gone; use an effect on `data`.
- **PyJWT replaces python-jose** for tokens (same HS256 tokens; nothing to migrate).
- **CI** runs backend unit tests, tool-runner tests, `pip-audit` and `npm audit` on every pull request.
- **Tool approvals** add the `tool_approvals` table and the `tool.approve` permission (migration `b4d8e2f6a1c3`, after `f1a5b6c7d8e9`). MCP OAuth adds `mcp_server_oauth` (migration `a2b6c7d8e9f0`, after `b4d8e2f6a1c3`). `AgentRuntime.run_tool_loop` can stop on `ToolApprovalRequired` and resume from a checkpoint; tool calls that need approval go through `ToolGate` in `shared/services/tool_approval.py`, and `ToolExecutorService` refuses them when no gate is given. Chat reply parsing moved to `shared/services/chat_response.py`.
- **Dead code removed:** the multi-tenant, billing, quota and BPMN leftovers, the unmounted routers and the manual schema and seed scripts. Use Alembic migrations for schema and seed changes; new migrations chain after `e0f4a5b6c7d8`.
- **Typed API client.** `docs/api/openapi.json` is exported from the backend and `frontend/src/api/generated/schema.ts` is generated from it. Frontend calls go through `api` in `frontend/src/api/typed.ts`, which checks paths, parameters and bodies at compile time. After changing a route or schema, run `make api-client` and commit both files; CI fails when they are stale.
- **`docs/SOUP.md`** is generated from the lock files (`make soup`); every new direct dependency needs an entry in `scripts/deps/soup-metadata.toml`.
