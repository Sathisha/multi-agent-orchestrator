# Multi-Agent Orchestrator

A self-hosted platform for building AI agents, connecting them to tools and knowledge, and chaining them into multi-agent workflows. Runs on Docker Compose, with local models through Ollama or cloud models from OpenAI, Anthropic, Azure OpenAI and Google Gemini.

> **New here?** [docs/QUICKSTART.md](docs/QUICKSTART.md) gets you from `git clone` to a working agent on a local model in about 5 minutes, with no API key.
>
> **Upgrading an existing install?** Read [docs/UPGRADING.md](docs/UPGRADING.md) first: there are steps to take before you pull.

## 🚀 Key Features

- **Agents**: pick a model, write a system prompt, add tools and knowledge, and test it in a chat.
- **Workflows (chains)**: a visual editor for multi-agent graphs with sequential, parallel and conditional steps, run from the UI or the REST API.
- **Multiple LLM providers**: OpenAI, Anthropic, Azure OpenAI, Google Gemini and Ollama. Local Ollama models are discovered and imported in one click, and a playground tests any model.
- **Tools**: built-in tools (web search, Wikipedia and more), custom Python tools run in a locked-down sandbox, and native tool calling for OpenAI, Azure OpenAI, Anthropic, Gemini and Ollama.
- **Knowledge base (RAG)**: PDFs and web pages, chunked and embedded into ChromaDB, shared per agent.
- **Memory**: agents recall relevant earlier exchanges.
- **Guardrails on every run**: a rule pre-filter plus a classifier (Llama Guard by default, or OpenAI moderation) on input, retrieved context and output. They fail closed and every decision is audited.
- **Access control**: login on every API route, four roles with fine-grained permissions, per-user API keys and encrypted provider keys.
- **MCP servers**: register Model Context Protocol servers and discover their tools, resources and prompts. Agents can't call MCP tools yet (see [Status](#-status)).

## 📸 Architecture & Flow Diagrams

```mermaid
flowchart LR
    User((User)) --> UI[Web UI<br/>React, nginx]
    Client((API client)) -->|X-API-Key, workflow execute| API
    UI -->|Bearer token| API[Backend API<br/>FastAPI<br/>login + role checks]
    API --> Chains[Chain orchestrator]
    Chains -->|each agent node| Exec
    API --> Exec[Agent executor]
    Exec --> Guard[Guardrails<br/>input, context, output]
    Guard --> Ollama
    Exec --> RAG[RAG + memory]
    RAG --> Chroma[(ChromaDB)]
    Exec --> LLM[LLM providers]
    LLM --> Ollama[Ollama<br/>local models]
    LLM --> Cloud[OpenAI, Azure,<br/>Anthropic, Gemini]
    Exec --> Tools[Tool registry]
    Tools -->|token, internal network| Runner[tool-runner]
    Runner --> Sandbox[Sandbox container<br/>per call]
    Sandbox -->|allowed hosts only| Proxy[Egress proxy] --> Internet((Internet))
    API --> PG[(PostgreSQL)]
    API --> Redis[(Redis)]
```

Every agent run, alone or as a chain step, goes through the same path:

```mermaid
sequenceDiagram
    participant C as Client
    participant A as API (auth + permissions)
    participant E as Agent executor
    participant G as Guardrails
    participant M as Model
    participant T as Tools (sandbox)
    C->>A: execute (token)
    A->>E: run
    E->>G: input check
    G-->>E: allow / block (fail closed)
    E->>G: screen RAG, memory
    E->>M: prompt (+ tool definitions)
    M-->>E: tool calls
    E->>T: run tool
    T-->>E: result
    E->>G: screen tool result
    E->>M: continue
    M-->>E: answer
    E->>G: output check
    E-->>C: answer, or status "blocked"
```

PlantUML versions with more detail are in [docs/diagrams/](docs/diagrams/README.md).

### Interactive Multi-Agent Workflows

The platform supports multi-agent workflows with conditional routing and conversational interactions. Here's an example of the **Interactive Smartphone Buying Guide**:

![Interactive Workflow](docs/diagrams/interactive-workflow.png)
_Question-driven workflow with conditional routing to specialized agents_

- **Question-Driven**: a qualifier agent asks clarifying questions before recommending anything
- **Conditional Routing**: a router agent sends the conversation to the right specialist
- **Specialized Agents**: each specialist (Budget, Camera, Gaming, Business) gives targeted advice
- **Personalized Output**: a summarizer compiles the recommendations
- **Conversational Flow**: context is kept across messages

Smaller examples, each with a script that builds and runs it for you, show routing (support triage), parallel steps (review panel) and human approval with a cost budget (approved reply): see [Workflow examples](docs/examples/README.md).

## 🏗️ Architecture

| Part | Technology |
|---|---|
| Backend | Python 3.13, FastAPI, SQLAlchemy (async), Alembic, PostgreSQL 15, Valkey 9 (Redis-compatible cache) |
| Frontend | React 18, TypeScript, Material-UI, React Flow, Monaco Editor, TanStack Query v5, Vite, served by nginx |
| Workflows | Built-in graph engine (`chain_orchestrator.py`) with parallel and conditional steps |
| Vector store | ChromaDB (embedded), embeddings from Ollama, OpenAI or SentenceTransformers |
| Local models | Ollama (`llama3.2`, `nomic-embed-text` and `llama-guard3:1b` pulled on first start) |
| Tool sandbox | `tool-runner` service: one throwaway container per tool call, egress proxy with per-tool host allow-lists, optional gVisor |
| Auth | Backend-issued JWTs, role-based permissions in PostgreSQL, Fernet-encrypted secrets |
| Monitoring | Prometheus metrics at `/metrics`, structured JSON logs, audit log table |

Keycloak, Kong and Superset are not used by the application and start only with `docker compose --profile extras up`; Fluentd log collection is opt-in too (`--profile logging`, see [DOCKER_IMAGES.md](DOCKER_IMAGES.md#optional-services)). See [DOCKER_IMAGES.md](DOCKER_IMAGES.md).

## 📋 Status

Active development, single-tenant. What works and what doesn't yet:

| Area | Status |
|---|---|
| Agents, chat, templates, chains | Works |
| LLM providers (5) and Ollama discovery | Works |
| RAG knowledge base | Works |
| Guardrails | Enforced on every agent run and chain node; fail closed |
| Access control | Enforced on every route; frontend hides what a role can't use |
| Custom tools | Sandboxed. User-written tools are off until you set `CUSTOM_TOOLS_ENABLED=true`. Per-tool secrets and the network settings in the tool editor are not on `master` yet. |
| Native tool calling | OpenAI, Azure OpenAI, Anthropic, Gemini and Ollama; agents with tools need a model that can call tools |
| MCP | Servers can be registered and introspected; agents can't call MCP tools yet. A move to the current MCP spec is planned. |
| Memory | Recall and store work; no UI to manage memories |
| Human approval steps | For tool calls marked "Needs approval" and as steps in workflows, which can also ask a person for input |

See the [Roadmap](ROADMAP.md) for what's next.

## 🚀 Getting Started

### Prerequisites

- Docker Engine or Docker Desktop with Compose v2
- 16 GB RAM recommended (Ollama alone reserves 4 to 8 GB); an NVIDIA GPU is optional
- `make` (optional)

### Quick Start

```bash
git clone https://github.com/Sathisha/multi-agent-orchestrator.git
cd multi-agent-orchestrator
cp .env.example .env
```

Edit `.env` and set at least `POSTGRES_PASSWORD`, `SECURITY_SECRET_KEY`, `SECURITY_ENCRYPTION_KEY` and `TOOL_RUNNER_TOKEN` (commands to generate each are in the file and in [docs/CONFIGURATION.md](docs/CONFIGURATION.md)). Then:

```bash
docker compose up -d --build     # or: make build && make deploy
```

The first start pulls three Ollama models (about 4 GB), so give it a few minutes.

| Service | URL |
|---|---|
| Web UI | http://localhost:3000 |
| Backend API | http://localhost:8001 |
| API docs (Swagger) | http://localhost:8001/docs |
| Prometheus | http://localhost:9090 |

Sign in as **`admin@example.com`**. The password is `SEED_ADMIN_PASSWORD` from `.env`, or, if you left it empty, a random one printed once in the backend log (`docker compose logs backend | grep -A1 "generated password"`). To use your own admin account instead, create it with `docker compose exec backend python -m shared.cli.create_superuser --email you@example.com --password '<password>'` and set `FORCE_SEEDING=false`.

No NVIDIA GPU? Add `COMPOSE_PATH_SEPARATOR=:` and `COMPOSE_FILE=docker-compose.yml:docker-compose.cpu.yml` to `.env` (Compose 2.24 or later).

### Make targets

```bash
make help          # list targets
make build         # build all images
make deploy        # start the stack
make stop          # stop it
make logs          # backend logs
make shell         # shell in the backend container
make clean         # stop and delete containers and volumes (all data)
make lock          # re-lock backend dependencies after editing pyproject.toml
make audit         # vulnerability check of all lock files
make sbom          # CycloneDX SBOMs into sbom/
make soup          # regenerate docs/SOUP.md
make api-client    # export docs/api/openapi.json and regenerate the frontend's typed client
```

Some targets (`clean`, `diagrams`) still use Windows shell commands.

### Development without Docker

```bash
cd backend && uv sync --frozen && uv run --frozen pytest tests/unit -q
cd frontend && npm ci && npx tsc --noEmit && npm test && npm run dev
```

See [CONTRIBUTING.md](CONTRIBUTING.md) and [AGENTS.md](AGENTS.md).

### Production

Use the self-contained [deployment/](deployment/README.md) package, which pulls pre-built images from GHCR. See [DEPLOYMENT.md](DEPLOYMENT.md).

## 📡 API

Every route except login, registration, token refresh and `/health` needs `Authorization: Bearer <token>`. Workflows can also be started with an API key (`X-API-Key`). The live reference is at http://localhost:8001/docs; [API.md](API.md) covers authentication and the common calls.

## 📚 Documentation

| Doc | For |
|---|---|
| [Quickstart](docs/QUICKSTART.md) | First agent on a local model in about 5 minutes |
| [Workflow examples](docs/examples/README.md) | Three workflows with scripts: routing, parallel review, human approval |
| [User Guide](docs/USER_GUIDE.md) | Models, agents, knowledge base, workflows |
| [Workflow Usage](docs/workflow_usage.md) | Building workflows and calling them through the API |
| [Configuration](docs/CONFIGURATION.md) | Every environment variable |
| [Upgrade notes](docs/UPGRADING.md) | Moving an existing install to the current version |
| [Access control](docs/ACCESS_CONTROL.md) | Login, roles, permissions, API keys |
| [Guardrails](docs/GUARDRAILS.md) | What is checked, classifiers, audit trail |
| [Tools](docs/TOOLS.md), [Tools Quickstart](docs/TOOLS_QUICKSTART.md), [Available Tools](docs/AVAILABLE_TOOLS.md) | Built-in and custom tools |
| [Custom tool sandbox](docs/CUSTOM_TOOL_SANDBOX.md) | How tool code is isolated |
| [Memory](docs/MEMORY.md) | Agent memory and embeddings |
| [API](API.md) | REST API overview |
| [Deployment](DEPLOYMENT.md), [Docker Images](DOCKER_IMAGES.md) | Running it for real |
| [Template evals](docs/EVALS.md) | Checking the agent templates against real models |
| [SOUP register](docs/SOUP.md) | Every third-party package and image, generated from the lock files |

## 📄 License & Attribution

### Project License

Copyright 2025-2026 Sathisha NS. This project is licensed under the **Apache License, Version 2.0**. See the [LICENSE](LICENSE) file for the full license text and [NOTICE](NOTICE) for attributions.

Dependencies for this project are predominantly under permissive licenses (MIT, Apache 2.0, BSD) that are safe for commercial use and monetization.

### Third-Party Software

This project incorporates and extends the following open-source software:

**Core Infrastructure:**
- **Ollama** - MIT License - Copyright (c) Ollama
  - Source: https://github.com/ollama/ollama
  - We extend the official Ollama Docker image with custom model management
  - See `deployment/LICENSES/OLLAMA-LICENSE` for full license text

**Docker Base Images:**
- Python (PSF License), Node.js (MIT)
- PostgreSQL (PostgreSQL License)
- Valkey (`valkey/valkey:9.2.1-alpine`, BSD 3-Clause), used as the Redis-compatible cache in place of Redis, whose 7.4+ images are RSALv2/SSPLv1 or AGPLv3
- Prometheus (Apache 2.0)
- nginx (2-Clause BSD)
- Keycloak, Kong Gateway, Apache Superset (Apache 2.0), Fluentd (Apache 2.0); optional Compose profiles, not used by the application

The full list, with versions and licences, is in [docs/SOUP.md](docs/SOUP.md).

### LLM Model Licensing

> **⚠️ Important**: LLM models have separate licenses from the Ollama software and this project.

**Pre-configured Models** (auto-downloaded on first startup):
- `nomic-embed-text` - Apache License 2.0
- `llama3.2` - Llama 3.2 Community License (Meta)
- `llama-guard3:1b` - Llama 3.2 Community License (Meta), used by the guardrails

**User Responsibility**: When you pull additional models using `ollama pull <model>`, you are responsible for:
1. Reviewing the model's license (available at https://ollama.com/library/<model>)
2. Ensuring it permits your intended use (commercial, research, etc.)
3. Complying with any attribution or usage requirements

Some models (e.g., Meta Llama) have proprietary licenses with specific terms for commercial use and attribution requirements.

**For Complete Details**: See `deployment/LICENSES/THIRD-PARTY-NOTICES.md`

## 🤝 Contributing

Contributions are welcome! Please read [CONTRIBUTING.md](CONTRIBUTING.md) for setup and pull-request guidelines, and follow the [Code of Conduct](CODE_OF_CONDUCT.md).

See the [Roadmap](ROADMAP.md) for what's planned, and issues labelled [`good first issue`](https://github.com/Sathisha/multi-agent-orchestrator/labels/good%20first%20issue) for an easy way in.

To report a security vulnerability, please see [SECURITY.md](SECURITY.md) instead of opening a public issue.