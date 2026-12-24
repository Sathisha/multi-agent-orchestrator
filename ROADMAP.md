# Roadmap

Where Multi-Agent Orchestrator is heading. Priorities can change; the [issue tracker](https://github.com/Sathisha/multi-agent-orchestrator/issues) has the detail. Want to help? Look for [`good first issue`](https://github.com/Sathisha/multi-agent-orchestrator/labels/good%20first%20issue) and [`help wanted`](https://github.com/Sathisha/multi-agent-orchestrator/labels/help%20wanted), and read [CONTRIBUTING.md](CONTRIBUTING.md).

The plan was: secure it, then shrink it, then modernise it. The first pass of all three is on `master`; what's left is below.

## ✅ Done (on `master`, December 2026)

**Security**
- Login required on every API route, role-based permissions on every router, self-registration off by default; the frontend hides pages and actions the user's role can't use
- Refuses to start outside development with the sample `SECURITY_SECRET_KEY`; the seeded admin gets a random password unless `SEED_ADMIN_PASSWORD` is set
- Every published port binds to `127.0.0.1` by default (`PUBLIC_`, `BACKEND_` and `INTERNAL_BIND_ADDRESS` to change it)
- Backend container drops to a non-root user before starting
- Private addresses blocked for knowledge-base website sources and MCP server URLs fetched by the backend (SSRF)
- LLM API keys and MCP secrets encrypted at rest and never returned
- Custom tool code runs in a sandbox (one container per call, no secrets, resource limits, optional gVisor, warm pool), with an egress proxy, per-tool host allow-lists and per-tool secrets, all editable on the tool page; user-written tools off by default
- Audit record for every tool run, including blocked network requests
- Approval step for side-effecting tools: the run pauses until someone with `tool.approve` decides, with a timeout
- Approval steps in workflows: a run pauses for a reviewer, then continues, stops or takes another branch
- Input steps in workflows: a run pauses until someone fills in or edits the step's fields, and the answers go to the next steps
- Alerts by email and webhook when something waits for approval or input, off by default ([docs/CONFIGURATION.md](docs/CONFIGURATION.md#alerts-outside-the-app))
- Third-party container images pinned by digest in the compose files and Dockerfiles, kept current by Dependabot
- Guardrails on every agent run and chain node: rule pre-filter plus Llama Guard or OpenAI moderation, fail closed, every decision audited; blocked runs shown in the UI. The published Ollama image pulls the guardrail model and the production compose passes the guardrail settings.
- Every guardrail decision of a run listed in the agent test chat, the workflow test view and the workflow run history, from the audit log
- Optional prompt-injection classifier (Llama Prompt Guard 2) for retrieved documents, memories and tool results, next to the rule pre-filter

**Clean-up and quality**
- Multi-tenant, billing, BPMN and other dead code removed; schema and seed data only through Alembic
- Dependencies locked (`uv.lock`, synced `package-lock.json`), Python 3.13, TanStack Query v5, PyJWT
- CI on every pull request: backend unit tests, ruff, ESLint, type check, frontend tests and build, tool-runner tests, `pip-audit`, `npm audit`, a check that the generated API client is up to date; generated SOUP register and SBOMs
- Typed frontend API client generated from the backend's OpenAPI spec
- Evaluation set for every agent template, run in CI against each configured model ([docs/EVALS.md](docs/EVALS.md))
- A [5-minute quickstart](docs/QUICKSTART.md) and [worked workflow examples](docs/examples/README.md) with scripts: routing, parallel review, human approval with a cost budget
- Valkey (BSD) replaces Redis 7.4 (RSALv2/SSPLv1); Kong, Keycloak, Superset and Fluentd are optional Compose profiles

**Modernisation**
- Native tool calling for OpenAI, Azure OpenAI, Anthropic, Gemini and Ollama; the old prompt-based tool picker is gone
- MCP on the current spec (2026-07-28): standard client over Streamable HTTP and stdio, OAuth for remote servers, rebuilt MCP screens, and an MCP server at `/mcp` that exposes agents and workflows as tools
- OpenTelemetry traces per run (GenAI semantic conventions), opt-in
- Memory tab on the agent page: view, delete and clear an agent's memories
- Structured output through each provider's JSON-schema mode, validated, for agents and workflow steps
- Fallback model, a token budget and a cost budget (USD) per agent or workflow step (per-step model choice through a node's `model_name`), and a cost budget for a whole workflow run
- Durable runs: agent and workflow runs interrupted by a restart or crash carry on from their last checkpoint, without repeating tool calls ([docs/CONFIGURATION.md](docs/CONFIGURATION.md#runs-and-restarts))
- A timeout and retries per workflow step, without repeating tool calls ([docs/CONFIGURATION.md](docs/CONFIGURATION.md#step-timeouts-and-retries))
- Tokens and cost per run on the agent test chat, the agent's Performance card, workflow run history and each workflow node (cost only for models with a known price)

## 🔜 Next

**Runtime**

**Quality**
- Frontend tests for the remaining screens (tools, knowledge base, users and roles, monitoring); the workflow editor and agent pages have them
- Widen the lint rules (ruff beyond pyflakes errors, ESLint `no-explicit-any`) as the code is cleaned up

## 💡 Ideas

Have a use case that doesn't fit? Open a [feature request](https://github.com/Sathisha/multi-agent-orchestrator/issues/new?template=feature_request.yml).
