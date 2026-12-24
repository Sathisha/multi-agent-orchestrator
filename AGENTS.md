# Notes for coding assistants

Guidance for AI coding assistants (Claude Code, Codex, Gemini CLI, Copilot and others) and for people new to the code. Read [README.md](README.md) first.

## What this is

A self-hosted platform for building AI agents and chaining them into workflows. Single-tenant.

- `backend/`: FastAPI, SQLAlchemy (async), PostgreSQL, Redis, ChromaDB. Entry point `backend/main.py`; routers in `backend/shared/api/`, services in `backend/shared/services/`, models in `backend/shared/models/`, migrations in `backend/alembic/versions/`.
- `frontend/`: React 18, TypeScript, Material-UI, React Flow, TanStack Query v5, Vite.
- `tool-runner/`: standard-library Python service that runs custom tool code in throwaway containers, plus the egress proxy.
- `infrastructure/docker/`: images for Ollama and the MCP bridge, and config for Prometheus, Kong, Superset and Fluentd (the last three are not used by the application and only start with a Compose profile: `extras` or `logging`).

There is no Camunda, BPMN engine, Kong routing or multi-tenancy any more, whatever older text says. Workflows ("chains") run in `backend/shared/services/chain_orchestrator.py`.

## Rules that are easy to break

- **Auth on every route.** Mount new routers with `_mount(router, read_perm, write_perm)` in `backend/shared/api/__init__.py`, never on `api_router` directly. Override single endpoints with `@requires_permission`. Mirror any change in `frontend/src/auth/permissions.ts`. See [docs/ACCESS_CONTROL.md](docs/ACCESS_CONTROL.md).
- **One execution path.** Every agent run, including chain nodes, goes through `AgentExecutorService._execute_agent_logic`, where guardrails run. Don't add a second path that calls a model directly. Guardrails fail closed; don't add fallbacks that return "valid". See [docs/GUARDRAILS.md](docs/GUARDRAILS.md).
- **Tools marked "needs approval" run only through `ToolGate`** (`backend/shared/services/tool_approval.py`): the run pauses as `awaiting_approval` and continues after a `tool.approve` holder decides. Don't add a path that calls such a tool without a gate. Workflow approval and input steps (node types `approval` and `input`) use the same table, service and page. See [docs/CONFIGURATION.md](docs/CONFIGURATION.md#tool-approvals).
- **Runs are leased and checkpointed** (`backend/shared/services/run_recovery.py`) so a restart doesn't lose them. New code that ends or pauses a run must go through `_update_execution_result` (agents) or `run_recovery.finish` (workflows), and must let `RunLeaseLost` pass: it means someone else runs or cancelled this run. A retried workflow step (`retry_step`) carries on from the same checkpoint, so don't start a failed step again with `execute_agent`: that would repeat its tool calls.
- **Tool code runs in the sandbox.** Don't execute user code in the backend process. See [docs/CUSTOM_TOOL_SANDBOX.md](docs/CUSTOM_TOOL_SANDBOX.md).
- **Schema and seed data change only through Alembic migrations.** New migrations chain after the current head (`cd backend && uv run alembic heads`).
- **Secrets:** LLM API keys are Fernet-encrypted at rest and never returned by the API. Keep it that way for anything new.
- **API contract.** The frontend's types come from the backend's OpenAPI spec. Give every route a `response_model` and typed request bodies, call the API from the frontend through `api` in `frontend/src/api/typed.ts` (not raw axios), and run `make api-client` after changing a route or schema; commit `docs/api/openapi.json` and `frontend/src/api/generated/schema.ts`. CI fails if they are stale.
- **Dependencies** change together with their lock file: `backend/pyproject.toml` + `make lock`, or `npm install` + `package-lock.json`. Add new direct dependencies to `scripts/deps/soup-metadata.toml` and run `make soup`.

## Build and test

```bash
# Backend unit tests (no Docker, network or Ollama needed) and lint
cd backend && uv sync --frozen && uv run --frozen pytest tests/unit -q && uv run --frozen ruff check .

# Frontend
cd frontend && npm ci && npm run lint && npx tsc --noEmit && npm test && npm run build

# Browser tests (need a throwaway Postgres database, see frontend/README.md)
cd frontend && E2E_DATABASE_URL=postgresql://... npm run test:e2e

# API contract (after changing routes or schemas)
make api-client

# Tool runner
cd tool-runner && uv run --no-project --with pytest python -m pytest tests -q

# Whole stack
cp .env.example .env   # then set POSTGRES_PASSWORD and SECURITY_SECRET_KEY
docker compose up -d --build
```

CI runs the backend, frontend, browser and tool-runner checks above (`.github/workflows/`). `tests/integration/` and `tests/e2e/` mostly need a running stack; tests that call a real model carry the `llm` marker (`pytest tests/integration -m "not llm"`). Markers come from the folder, see `tests/conftest.py`.

A new or changed agent template needs an evaluation set in `backend/evals/cases/` ([docs/EVALS.md](docs/EVALS.md)).

## Where to look

| Topic | Doc |
|---|---|
| Settings and environment | [docs/CONFIGURATION.md](docs/CONFIGURATION.md) |
| Upgrading an install | [docs/UPGRADING.md](docs/UPGRADING.md) |
| API | [API.md](API.md), and `/docs` on a running backend |
| Containers | [DOCKER_IMAGES.md](DOCKER_IMAGES.md) |
| Plans | [ROADMAP.md](ROADMAP.md) |
