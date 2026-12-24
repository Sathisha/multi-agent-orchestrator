# Authentication and access control

## Sign-in

The backend issues its own JWTs. `POST /api/v1/auth/login` with `{"email", "password"}` returns an access token (`SECURITY_ACCESS_TOKEN_EXPIRE_MINUTES`, default 30) and a refresh token for `POST /api/v1/auth/refresh`. Send the access token as `Authorization: Bearer <token>`.

Keycloak still runs in Docker Compose but the application does not use it.

Self-registration is off (`SECURITY_ALLOW_SELF_REGISTRATION=false`): an admin creates users on the **Users** page, or through `POST /api/v1/auth/users`. New users get the `standard_user` role unless you pick others. Only accounts with the status *active* can sign in: suspending or deactivating one also ends its open sessions. Admins can't deactivate themselves.

## Every route needs a login

Only these are public: `POST /api/v1/auth/register` (when self-registration is on), `login` and `refresh`, `GET /api/v1/mcp-oauth/client-metadata.json` (the OAuth client document MCP authorization servers fetch; 404 unless configured), plus `GET /health`, `GET /` and the Prometheus `GET /metrics` on the app itself. Every other route is mounted on a protected router (`backend/shared/api/__init__.py`) and returns 401 without a valid token. New routers added there are protected by default.

## Roles and permissions

Admins manage roles on the **Roles** tab of the Users page. Built-in roles can't be renamed or deleted, but their permissions can be changed.

Roles and permissions are seeded by the Alembic migrations `b7c1d2e3f4a5_seed_default_roles.py` and `b4d8e2f6a1c3_tool_approvals.py` (`tool.approve`).

| Permission | view_user | standard_user | service_user | super_admin |
|---|:-:|:-:|:-:|:-:|
| `agent.view`, `workflow.view` | ✓ | ✓ | ✓ | ✓ |
| `agent.execute`, `workflow.execute` | | ✓ | ✓ | ✓ |
| `agent.create`, `agent.manage`, `workflow.create`, `workflow.manage` | | | ✓ | ✓ |
| `tool.approve` | | | ✓ | ✓ |
| `user.manage`, `role.manage`, `system.configure` | | | | ✓ |

`standard_user` is the default role. Users flagged `is_superuser`, and holders of `super_admin`, pass every check.

Each router has a read permission (for GET) and a write permission (for other methods); single endpoints can override it with `@requires_permission`:

| Area | Read | Write |
|---|---|---|
| Agents, agent memories, knowledge base | `agent.view` | `agent.manage` |
| Agent execution, chat, guardrail checks | `agent.view` | `agent.execute` |
| Agent templates | `agent.view` | `agent.create` |
| Workflows (chains) | `workflow.view` | `workflow.manage`; execute needs `workflow.execute`; restoring one together with its deleted agents also needs `agent.manage` |
| Tools, LLM models, MCP servers | `agent.view` | `system.configure` |
| Users (`/auth/users`) | system admin (`is_system_admin`) | system admin |
| Roles | any user | `role.manage` |
| Audit logs, monitoring | `system.configure` | `system.configure` |
| Tool approvals (`/tool-approvals`: list, approve, reject) | `tool.approve` | `tool.approve` |
| Own API keys | any user | any user |

The frontend asks `GET /api/v1/auth/me/permissions` and hides pages and buttons the user can't use. Its table in `frontend/src/auth/permissions.ts` must match the backend's `_mount` calls.

`tool.approve` lets a user decide on tool calls and workflow approval steps that wait for approval, and answer workflow input steps (see [CONFIGURATION.md](CONFIGURATION.md#tool-approvals)). With `TOOL_APPROVAL_ALLOW_SELF_APPROVAL=false` the user who started a run can't decide its own calls (403). Marking a tool as needing approval is a tool change, so it needs `system.configure`.

Agents, workflows and knowledge-base sources can also be shared with specific roles (`/agents/{id}/roles`, `/workflows/{id}/roles`, `/rag/sources/{id}/roles`).

## API keys

Users create API keys at `/api/v1/api-keys/` (or **Use as API** on a workflow). A key acts with its owner's permissions, and only on endpoints marked `@accepts_api_key`. Today that is `POST /api/v1/chains/{chain_id}/execute`, `GET /api/v1/chains/executions/{execution_id}/status` and `GET /api/v1/chains/executions/{execution_id}`. The two read endpoints only show a key the runs its owner started (`triggered_by`); other runs answer 404. A run waiting for a tool approval has status `awaiting_approval`, and the status response lists the calls in `pending_approvals`. Send it as `X-API-Key: <key>`.

## Secrets at rest

- LLM provider API keys are encrypted with Fernet (`SECURITY_ENCRYPTION_KEY`) and never returned by the API.
- MCP server secrets (`auth_config` secrets, `env_vars`) and OAuth tokens are encrypted with the same key and masked or left out of API responses.
- Passwords are hashed.
