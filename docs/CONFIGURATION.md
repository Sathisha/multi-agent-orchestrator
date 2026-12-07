# Configuration

All settings are environment variables. Docker Compose reads them from `.env` next to the compose file: copy `.env.example` (development, repository root) or `deployment/.env.example` (production package) and fill it in. Never commit `.env`.

## Set these before you expose the stack

| Variable | Why |
|---|---|
| `SECURITY_SECRET_KEY` | Signs login tokens. The default `your-secret-key-change-in-production` is public, and the backend still starts with it. Use a long random string (`openssl rand -hex 32`). |
| `SECURITY_ENCRYPTION_KEY` | Fernet key that encrypts stored LLM API keys. Generate with `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`. If unset, a key is derived from `SECURITY_SECRET_KEY`. If it changes, stored keys can't be decrypted and must be entered again. |
| `POSTGRES_PASSWORD` | Database password, default `postgres`. |
| `TOOL_RUNNER_TOKEN` | Shared secret between the backend and the tool sandbox, at least 32 characters (`openssl rand -hex 32`). Without it, user-written tools are refused and built-in tools run in-process. |
| `FORCE_SEEDING` | Default `true`: on start the backend seeds sample data **and an admin account `admin@example.com` / `admin`**. Sign in and change that password at once, or create your own admin first (see below) and set `FORCE_SEEDING=false`. |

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
| `SECURITY_SECRET_KEY` | sample value | See above |
| `SECURITY_ENCRYPTION_KEY` | derived | See above |
| `SECURITY_ACCESS_TOKEN_EXPIRE_MINUTES` | `30` | Access token lifetime |
| `SECURITY_ALLOW_SELF_REGISTRATION` | `false` | Let anyone create an account at `/api/v1/auth/register`. When `false`, admins create users on the Users page. |

The `SECURITY_KEYCLOAK_*` variables are not used for login: sign-in is the backend's own JWT. See [ACCESS_CONTROL.md](ACCESS_CONTROL.md) for roles and permissions.

## LLM providers and embeddings

Provider API keys for agents are entered per model on the **Models** page and stored encrypted. These variables cover embeddings and Ollama:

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
| `GUARDRAILS_PII_MODE` | `redact` | `redact`, `block` or `allow`; agents can override |
| `GUARDRAILS_ALLOW_RULES_ONLY` | `false` | Required before `none` is accepted. Local development only. |

`deployment/docker-compose.prod.yml` doesn't pass the `GUARDRAILS_*` variables to the backend yet, so production uses the defaults.

## Agent runtime

| Variable | Default | Meaning |
|---|---|---|
| `AGENT_RUNTIME_NATIVE_TOOLS` | `false` | Use the provider's own tool calling (OpenAI, Azure OpenAI, Anthropic, Google, Ollama) instead of a prompt that picks the tool. Other providers keep the prompt-based path. |
| `AGENT_RUNTIME_MAX_STEPS` | `5` | Model calls per run before tools are switched off (1 to 20) |
| `AGENT_RUNTIME_MAX_TOOL_CALLS` | `10` | Tool executions per run (1 to 50) |

## MCP servers

Details in [MCP_SERVERS.md](MCP_SERVERS.md).

| Variable | Default | Meaning |
|---|---|---|
| `MCP_STDIO_ENABLED` | `false` | Allow MCP servers that run as local commands on the backend host |
| `MCP_TIMEOUT_SECONDS` | `30` | Connect and per-request timeout for MCP servers |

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
| `SUPERSET_SECRET_KEY` | Superset, which nothing in the application uses (see [DOCKER_IMAGES.md](../DOCKER_IMAGES.md)) |
| `KEYCLOAK_ADMIN`, `KEYCLOAK_ADMIN_PASSWORD` | Keycloak, also unused by the application |
| `GITHUB_REPOSITORY_OWNER` | Production compose: which GHCR namespace to pull images from (default `sathisha`) |
| `MCP_BRIDGE_URL` | Backend: where the MCP bridge runs (default the Compose container) |
