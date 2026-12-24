# Configuration

All settings are environment variables. Docker Compose reads them from `.env` next to the compose file: copy `.env.example` (development, repository root) or `deployment/.env.example` (production package) and fill it in. Never commit `.env`.

## Set these before you expose the stack

| Variable | Why |
|---|---|
| `SECURITY_SECRET_KEY` | **Required.** Signs login tokens. Compose refuses to start without it, and outside `ENVIRONMENT=development` (also `dev`, `local`, `test`) the backend refuses an empty key, one shorter than 32 characters, or a placeholder from this repository. Use `openssl rand -hex 32`. |
| `SECURITY_ENCRYPTION_KEY` | Fernet key that encrypts stored LLM API keys. Generate with `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`. If unset, a key is derived from `SECURITY_SECRET_KEY`. If it changes, stored keys can't be decrypted and must be entered again. |
| `POSTGRES_PASSWORD` | **Required.** Database password; Compose refuses to start without it. Use `openssl rand -hex 32`: it goes into a URL, so stick to letters and digits. Postgres stores it when the database volume is first created, so changing `.env` alone later locks the backend out; see [UPGRADING.md](UPGRADING.md#set-the-database-password). |
| `TOOL_RUNNER_TOKEN` | Shared secret between the backend and the tool sandbox, at least 32 characters (`openssl rand -hex 32`). Without it, user-written tools are refused and built-in tools run in-process. |
| `SEED_ADMIN_EMAIL`, `SEED_ADMIN_PASSWORD` | The admin account the seed creates (`FORCE_SEEDING`, default `true`). Email defaults to `admin@example.com`. With no password, a random one is generated and printed **once** in the backend log (`docker compose logs backend`). A password under 12 characters is refused outside development. |

The first administrator can also be created by hand:

```bash
docker compose exec backend python -m shared.cli.create_superuser --email you@example.com --password '<strong password>'
```

## Core

| Variable | Default | Meaning |
|---|---|---|
| `ENVIRONMENT` | `development` (`production` in Compose) | Development also seeds data on every start |
| `DEBUG` | `false` | FastAPI debug mode |
| `LOG_LEVEL` | `INFO` | |
| `LOG_FORMAT` | `json` | `json` or `console` |
| `DATABASE_URL`, `DATABASE_ASYNC_URL` | local Postgres | Set by Compose from `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB` |
| `REDIS_URL` | `redis://localhost:6379/0` | |
| `API_CORS_ORIGINS` | `["http://localhost:3000"]` | JSON list of allowed browser origins |

## Authentication and access

| Variable | Default | Meaning |
|---|---|---|
| `SECURITY_SECRET_KEY` | none (required) | See above |
| `SECURITY_ENCRYPTION_KEY` | derived | See above |
| `SECURITY_ACCESS_TOKEN_EXPIRE_MINUTES` | `30` | Access token lifetime |
| `SECURITY_ALLOW_SELF_REGISTRATION` | `false` | Let anyone create an account at `/api/v1/auth/register`. When `false`, admins create users on the Users page. |

The `SECURITY_KEYCLOAK_*` variables are not used for login: sign-in is the backend's own JWT. See [ACCESS_CONTROL.md](ACCESS_CONTROL.md) for roles and permissions.

## Outbound requests

| Variable | Default | Meaning |
|---|---|---|
| `OUTBOUND_ALLOWED_PRIVATE_HOSTS` | `mcp-bridge,ai-agent-framework-mcp-bridge` | Knowledge-base website sources, MCP server URLs and the approval alert webhook may only reach public addresses (no private, loopback, link-local/metadata or CGNAT ranges). Host names or CIDRs listed here are trusted anyway, for internal MCP servers. |

## LLM providers and embeddings

Provider API keys for agents are entered per model on the **Models** page and stored encrypted. For an OpenAI-compatible server such as LM Studio or vLLM, choose the provider `openai` and enter the server's address, including `/v1`, as **API Base** (for example `http://host.docker.internal:1234/v1`); the API key can be any text if the server doesn't check it. Leave **API Base** empty for OpenAI itself.

These variables cover embeddings and Ollama:

| Variable | Default | Meaning |
|---|---|---|
| `OLLAMA_BASE_URL` | `http://ollama:11434` | |
| `MEMORY_EMBEDDING_PROVIDER` | `ollama` | `ollama`, `openai` or `local` (needs the `local-embeddings` build extra) |
| `MEMORY_EMBEDDING_MODEL` | `nomic-embed-text` | |
| `OPENAI_API_KEY` | | For OpenAI embeddings and, as a fallback, OpenAI moderation |
| `MEMORY_VECTOR_DB_PATH` | `./data/chroma` | ChromaDB files |

See [MEMORY.md](MEMORY.md).

## Guardrails

Guardrails run on every agent run and fail closed. Details in [GUARDRAILS.md](GUARDRAILS.md).

| Variable | Default | Meaning |
|---|---|---|
| `GUARDRAILS_CLASSIFIER` | `llama_guard` | `llama_guard` (local, via Ollama), `openai_moderation` or `none` |
| `GUARDRAILS_LLAMA_GUARD_MODEL` | `llama-guard3:1b` | Must be pulled into Ollama |
| `GUARDRAILS_OPENAI_API_KEY` | `OPENAI_API_KEY` | For `openai_moderation` |
| `GUARDRAILS_INJECTION_CLASSIFIER` | `none` | `prompt_guard` screens retrieved documents, memories and tool results. Needs the `prompt-guard` Compose profile and `HF_TOKEN`; see [GUARDRAILS.md](GUARDRAILS.md#prompt-guard). |
| `GUARDRAILS_PROMPT_GUARD_MODEL` | `meta-llama/Llama-Prompt-Guard-2-86M` | Model the `prompt-guard` service downloads |
| `GUARDRAILS_PROMPT_GUARD_URL` | `http://prompt-guard:80` | Prompt Guard server |
| `GUARDRAILS_PROMPT_GUARD_THRESHOLD` | `0.5` | Malicious score from which an item is dropped |
| `GUARDRAILS_TIMEOUT_SECONDS` | `15` | Per-check classifier timeout; the run is blocked when it passes |
| `HF_TOKEN` | empty | Hugging Face read token; only passed to the `prompt-guard` service |
| `GUARDRAILS_PII_MODE` | `redact` | `redact`, `block` or `allow`; agents can override |
| `GUARDRAILS_ALLOW_RULES_ONLY` | `false` | Required before `none` is accepted. Local development only. |

Both Compose files pass `GUARDRAILS_CLASSIFIER` and `GUARDRAILS_LLAMA_GUARD_MODEL` to the backend and to the Ollama service, whose entrypoint pulls the model on start (skipped when the classifier isn't `llama_guard`). The production Compose file doesn't pass `GUARDRAILS_ALLOW_RULES_ONLY`, so `none` is refused there.

## Agent runtime

| Variable | Default | Meaning |
|---|---|---|
| `AGENT_RUNTIME_MAX_STEPS` | `5` | Model calls per run before tools are switched off (1 to 20) |
| `AGENT_RUNTIME_MAX_TOOL_CALLS` | `10` | Tool executions per run (1 to 50) |

**Agents with tools need a model that can call tools.** Tools run through the provider's own tool calling (OpenAI, Azure OpenAI, Anthropic, Google, Ollama). A run of an agent that has tools ends as `failed`, with an error naming the model, when:

- the provider has no tool calling in this platform (anything other than the five above);
- the model or endpoint rejects tools, for example an Ollama model without tool support (`gemma3`, `deepseek-r1`), a Gemini model without function calling, or an OpenAI-compatible server started without a tool parser.

Choose another model for the agent, or remove its tools. Agents without tools run on any model.

Azure OpenAI deployments are called with API version `2024-10-21`; the `2023-05-15` version used before has no tool calling.

**OpenAI and Anthropic models.** Three things depend on the model or endpoint:

- **Temperature** is only sent to models that take one: OpenAI's GPT-4 family and Claude 4.6 and earlier. Newer models reject a custom value, so an agent's temperature has no effect on them.
- **`max_tokens` includes reasoning.** Newer models think before they answer. If a run uses up `max_tokens` before any answer, or the model declines the request, the run goes to the agent's fallback model, or fails with an error that says so. Raise `max_tokens` (up to 128000) for such an agent.
- **OpenAI is called through its Responses API**, which GPT-6 models need for tools, with `store: false`. If `OPENAI_BASE_URL` points at another server (LM Studio, vLLM), Chat Completions is used instead.

To check tool calling against your own models before relying on it, run `backend/scripts/check_native_tools.py` with the providers' keys in the environment (instructions at the top of the file). It makes a short two-tool conversation per provider and reports pass or fail.

## Tool approvals

A tool can be marked **Needs approval** (tool page, or `requires_approval: true` in `POST`/`PUT /api/v1/tools`). When an agent calls it, the call does not run: the run stops with status `awaiting_approval` and the call appears on the **Approvals** page (`GET /api/v1/tool-approvals`). A user with the `tool.approve` permission approves or rejects it, optionally with a reason, and the run carries on by itself:

- **Approved:** the tool runs once with the arguments shown, and the agent continues with the result.
- **Rejected or expired:** the tool does not run; the agent is told so (with the reason) and finishes its answer.

Users with `tool.approve` see how many approvals are waiting as a badge on the **Approvals** icon in the navigation bar, on every page. It refreshes every 30 seconds while the browser tab is visible.

This works for agent runs, workflow (chain) runs, chat and the MCP server. In a workflow the agent node waits, other branches carry on, and the workflow waits once nothing else can run; in chat the answer is posted to the conversation after the decision. Paused runs are stored in the database (`tool_approvals`), so they survive a restart; the backend checks every 30 minutes for decisions whose run never picked up again and for calls past their deadline.

The run continues exactly where it stopped. (A run that was already waiting for approval when you upgraded from a version with the prompt-based tool picker, and used that picker, starts again from the top; the decided call is answered from the stored decision if the model asks for it again with the same arguments, and any other call needs its own approval.)

Tools discovered on an MCP server need approval by default unless the server marks them read-only (`readOnlyHint`); an admin can change that per tool, and later refreshes keep the choice. Other tools default to not needing approval. A caller that can't pause (for example `POST /api/v1/tools/{id}/execute`, which a person runs directly) is not affected; any other code path refuses to run such a tool.

| Variable | Default | Meaning |
|---|---|---|
| `TOOL_APPROVAL_TIMEOUT_HOURS` | `24` | Hours a call waits before it counts as rejected (`expired`). `0` means it waits until someone decides. |
| `TOOL_APPROVAL_ALLOW_SELF_APPROVAL` | `true` | Whether the user who started the run may decide its calls. Set `false` to require a second person. |

Both settings also apply to approval and input steps in workflows; a step can set its own expiry.

Every request and decision is written to the audit log (`tool_approval_requested`, `tool_approval_decided`; arguments are recorded as a SHA-256 hash only), and the `tool_executed` record of an approved call carries `approval_id` and `approved_by`.

### Alerts outside the app

The backend can send an email, call a webhook, or both when something starts waiting: a tool call, an approval step or an input step. Both are off until configured, and an alert goes out within about 10 seconds.

| Variable | Default | Meaning |
|---|---|---|
| `NOTIFICATIONS_APP_URL` | `http://localhost:3000` | Address of the app as users reach it, for the link to the **Approvals** page. |
| `NOTIFICATIONS_SMTP_HOST` | none | Mail server. Setting it turns email alerts on. |
| `NOTIFICATIONS_SMTP_PORT` | `587` | |
| `NOTIFICATIONS_SMTP_SECURITY` | `starttls` | `starttls`, `tls` (usually port 465) or `none` (only for a mail server on a trusted network). |
| `NOTIFICATIONS_SMTP_USERNAME`, `NOTIFICATIONS_SMTP_PASSWORD` | none | Login; leave empty if the server needs none. |
| `NOTIFICATIONS_EMAIL_FROM` | none | Sender, such as `Orchestrator <alerts@example.com>`. Required for email. |
| `NOTIFICATIONS_EMAIL_TO` | none | Comma-separated recipients. Empty means every active user with `tool.approve`, except the person who started the run when `TOOL_APPROVAL_ALLOW_SELF_APPROVAL=false`. |
| `NOTIFICATIONS_WEBHOOK_URL` | none | Gets a JSON `POST`. Setting it turns the webhook on. Private addresses are refused unless listed in `OUTBOUND_ALLOWED_PRIVATE_HOSTS`, and redirects are not followed. |
| `NOTIFICATIONS_WEBHOOK_SECRET` | none | Base64 key to sign webhooks with (`openssl rand -base64 32`), optionally with `whsec_` in front. |

Restart the backend after changing them, then send a test over each configured channel:

```bash
docker compose exec backend python -m shared.cli.send_test_alert --to you@example.com
```

Alerts say what is waiting, for which agent or workflow, until when, and an approval or input step's instructions. They never contain the call's arguments or the data that reached the step; reviewers see those in the app after signing in.

The webhook body is `{"type": "approval.requested", "timestamp", "text", "data"}`. `text` is a one-line summary with the link. `data` has `approval_id`, `kind`, `name` (the tool, or the step's label), `agent_name`, `workflow_name`, `instructions`, `agent_execution_id`, `chain_execution_id`, `requested_by` (a user id), `created_at`, `expires_at` and `url`. The request follows the [Standard Webhooks](https://www.standardwebhooks.com/) format: with a secret set, check the `webhook-signature` header with one of its libraries, or compute the HMAC-SHA256 of `{webhook-id}.{webhook-timestamp}.{body}`.

Any answer outside 200 to 299 counts as a failure. A failed alert is tried six times over about 100 minutes, also across a restart, and dropped once the request is decided or expires. An alert can arrive twice if the backend stops while sending it; both have the same `webhook-id` (or `Message-ID`). Alerts and their last error are in the table `approval_alerts`.

### Approval steps in workflows

A workflow can have a step of type `approval`: it waits there until someone with `tool.approve` approves or rejects it on the same **Approvals** page and API (`kind` is `workflow_step`, `tool_name` the step's label, `arguments` the data that reached the step). Set it up in the workflow editor or in the node's `config`:

| Key | Default | Meaning |
|---|---|---|
| `instructions` | none | What the reviewer should check. |
| `on_reject` | `stop` | `stop` ends the run as `cancelled`, with the reviewer's reason. `continue` goes on with the decision in the step's output. An expired step counts as rejected. |
| `timeout_hours` | `TOOL_APPROVAL_TIMEOUT_HOURS` | Hours until the step expires; `0` waits until someone decides. |

The step passes its input on and adds `approval`: `{"decision": "approved" | "rejected" | "expired", "reason", "decided_by", "decided_at"}`. With `on_reject: continue`, put a condition on the outgoing edges (field `approval.decision`, equals `approved` or `rejected`); an edge without a condition is followed whatever the decision.

### Input steps in workflows

A step of type `input` waits until someone with `tool.approve` fills in its fields. It shows on the same page and API (`kind` is `workflow_input`, `input_fields` the form) and takes the same config as an approval step, where `on_reject` applies when the person declines, plus:

| Key | Default | Meaning |
|---|---|---|
| `fields` | required | 1 to 20 fields, each `{"name", "label", "type", "required", "options", "default"}`. `type` is `text` (default), `multiline`, `number`, `boolean` or `select` (needs `options`). Only `name` is required: letters, digits and `_`; `approval` is reserved. |

A field named like a key of the data that reached the step starts with that value, if it fits the field's type, and the answer replaces it. That is how a person edits something: a `multiline` field called `content` edits the answer of the agent before it.

Answer over the API with `POST /api/v1/tool-approvals/{id}/approve` and `{"values": {"name": answer}}`. A field left out keeps its default, `null` clears it, and answers that don't fit get a 422 while the step keeps waiting.

The step passes its input on with the answers added under their names, so edges can route on them, and `approval` as above with `answers` in it. An agent reads only the `message` (or `input`) of its data when there is one, so the other answers are added below that message for the next agent. The answers are stored with the request and in the run's results; the audit log keeps only their SHA-256 hash.

## Step timeouts and retries

An agent step in a workflow can have its own time limit and be tried again when it fails. Set them under **Advanced Settings** in the workflow editor's step panel, or in the node's `config`:

| Key | Default | Meaning |
|---|---|---|
| `timeout` | none | Seconds one attempt may take. Empty or `0` means no limit of its own. Time spent waiting for a person's approval doesn't count; the clock starts again after the decision. |
| `retryAttempts` | `0` | How often the step is tried again after it failed or timed out, 0 to 5. |
| `retryDelay` | `1` | Seconds to wait before each new attempt, 0 to 60. |

- **The whole run is limited to 300 seconds**, which includes every attempt and delay.
- **Tool calls are not repeated.** A new attempt carries on after the last tool call instead of starting the step again. If the timeout cut off a tool call, the agent is told that its result was lost and that it may have taken effect, as after a [restart](#runs-and-restarts). The agent can still decide to call the tool again.
- **Every attempt counts towards the budgets** (tokens and cost, of the step and of the workflow). A model call cut off by the timeout is the exception: it returned no usage, so it is not counted, although the provider may bill it.
- **Not tried again:** steps blocked by guardrails or out of budget, and errors that would come back every time (credentials refused, a request the model rejects as invalid, a model without tool calling for an agent with tools).
- After a restart the step goes on with the attempt it was at.
- If the last attempt fails too, the workflow goes on as it does for any failed step: the next step gets `{"error": true, "error_message": ..., "status": "failed"}`, which an edge condition can route on.

Each new attempt adds a `node_retry` entry to the run's log.

## Runs and restarts

A run that is in progress when the backend stops (deploy, crash, out of memory) carries on by itself: at once after a clean shutdown, and within about 75 seconds of a crash. With several backend processes on one database, any of them can take it over.

- **Agents** continue from their last tool call. Results the agent already had are kept, and their tokens and cost still count towards its budgets. An agent that hadn't called a tool yet starts again.
- **Workflows** keep the steps that finished and continue with the ones that hadn't. The run's log gets an `execution_resumed` entry. If the run came from a chat, the answer is posted to the conversation.
- **A tool call that was running at that moment is not repeated**, because it may already have taken effect. The agent is told that its result was lost and decides what to do. The same goes for a call a person had approved.

Not resumed: runs started through the MCP server's agent tools, because the caller waiting for the answer is gone, and runs you cancelled.

| Variable | Default | Meaning |
|---|---|---|
| `RUN_RECOVERY_MAX_ATTEMPTS` | `5` | How often one run is resumed before it fails, so a run that crashes the backend can't do so forever. `0` never resumes: interrupted runs fail with a message that says so. |
| `RUN_RECOVERY_MAX_AGE_HOURS` | `24` | An interrupted run that started longer ago than this fails instead of resuming. `0` means no limit. |

Progress is kept in the table `run_checkpoints`. It includes the agent's conversation and tool results, is not returned by the API, and is deleted when the run ends or pauses for approval.

## MCP servers

Details in [MCP_SERVERS.md](MCP_SERVERS.md).

| Variable | Default | Meaning |
|---|---|---|
| `MCP_STDIO_ENABLED` | `false` | Allow MCP servers that run as local commands on the backend host |
| `MCP_TIMEOUT_SECONDS` | `30` | Connect and per-request timeout for MCP servers |
| `MCP_SERVER_ENABLED` | `false` | Serve this platform's agents and workflows as MCP tools at `/mcp` (API key required) |
| `MCP_OAUTH_REDIRECT_URL` | `http://localhost:3000/mcp/oauth/callback` | Where OAuth authorization servers send the browser back after a user authorizes an MCP server: the frontend's `/mcp/oauth/callback` page as users reach it. Set it to your public URL in production. |
| `MCP_OAUTH_CLIENT_METADATA_URL` | unset | Public HTTPS URL of `/api/v1/mcp-oauth/client-metadata.json`, used as the OAuth client ID with authorization servers that support Client ID Metadata Documents. Unset means dynamic client registration. |
| `MCP_OAUTH_CLIENT_NAME` | `Multi-Agent Orchestrator` | Client name shown on OAuth consent screens |

## Tracing

Details in [TRACING.md](TRACING.md).

| Variable | Default | Meaning |
|---|---|---|
| `TRACING_ENABLED` | `false` | Export OpenTelemetry traces for chain runs, agent runs, model calls and tool calls |
| `TRACING_EXPORTER` | `otlp` | `otlp` (gRPC) or `console` (stdout, for debugging) |
| `TRACING_SAMPLE_RATIO` | `1.0` | Share of new traces to keep (0 to 1) |
| `OTEL_EXPORTER_OTLP_ENDPOINT` | `http://localhost:4317` | Collector address (standard OpenTelemetry variable; `OTEL_EXPORTER_OTLP_HEADERS` works too) |

## Custom tools and the sandbox

Details in [CUSTOM_TOOL_SANDBOX.md](CUSTOM_TOOL_SANDBOX.md).

| Variable | Default | Meaning |
|---|---|---|
| `CUSTOM_TOOLS_ENABLED` | `false` | Allow user-written tool code. Built-in and sample tools always run. |
| `TOOL_SANDBOX_BACKEND` | `runner` in Compose, `local` otherwise | `runner` sends each call to the tool-runner sandbox; `local` runs it as a child process of the backend, which is **not** a security boundary |
| `TOOL_RUNNER_URL` | `http://tool-runner:8080` | Set by Compose |
| `TOOL_RUNNER_TOKEN` | | See above |
| `TOOL_SANDBOX_RUNTIME` | | `runsc` to run tools under gVisor (Linux hosts with gVisor installed) |
| `TOOL_EGRESS_PROXY_KEY` | `TOOL_RUNNER_TOKEN` | Signs each call's network allow-list, at least 32 characters |
| `TOOL_EGRESS_DENY_CIDRS` | | Extra ranges tools may never reach, comma separated. Private, loopback, link-local and metadata ranges are always blocked. Add the host's public IP if services publish ports on it. |
| `TOOL_RUNNER_MAX_CONCURRENCY` | `4` | Sandboxes running at once (tool-runner service) |

## Other services in Compose

| Variable | Used by |
|---|---|
| `PUBLIC_BIND_ADDRESS` | Host address the web UI (3000) listens on: `127.0.0.1` in the dev compose, `0.0.0.0` in prod |
| `BACKEND_BIND_ADDRESS` | Host address the API (8001) listens on, default `127.0.0.1`; the UI proxies `/api` |
| `INTERNAL_BIND_ADDRESS` | Dev compose: where Postgres, Redis, Ollama, the MCP bridge, Prometheus and the extras are published, default `127.0.0.1`. The prod compose doesn't publish them. |
| `SUPERSET_SECRET_KEY`, `SUPERSET_ADMIN_EMAIL`, `SUPERSET_ADMIN_PASSWORD` | Superset (`--profile extras`), which nothing in the application uses (see [DOCKER_IMAGES.md](../DOCKER_IMAGES.md)). Superset won't start without the secret key and admin password, and connects to Postgres with `POSTGRES_USER`/`POSTGRES_PASSWORD`. |
| `KEYCLOAK_ADMIN`, `KEYCLOAK_ADMIN_PASSWORD` | Keycloak (`--profile extras`, dev compose), also unused; no default password |
| `GITHUB_REPOSITORY_OWNER` | Production compose: which GHCR namespace to pull images from (default `sathisha`) |
| `MCP_BRIDGE_URL` | Backend: where the MCP bridge runs (default the Compose container) |
