# Roadmap

Where Multi-Agent Orchestrator is heading. Priorities can change; the [issue tracker](https://github.com/Sathisha/multi-agent-orchestrator/issues) has the detail. Want to help? Look for [`good first issue`](https://github.com/Sathisha/multi-agent-orchestrator/labels/good%20first%20issue) and [`help wanted`](https://github.com/Sathisha/multi-agent-orchestrator/labels/help%20wanted), and read [CONTRIBUTING.md](CONTRIBUTING.md).

The plan is: secure it, then shrink it, then modernise it.

## ✅ Done (on `master`, December 2026)

**Security**
- Login required on every API route, role-based permissions on every router, self-registration off by default
- LLM API keys encrypted at rest and never returned; MCP secrets masked
- Custom tool code runs in a sandbox (one container per call, no secrets, resource limits, optional gVisor), with an egress proxy and per-tool host allow-lists; user-written tools off by default
- Guardrails on every agent run and chain node: rule pre-filter plus Llama Guard or OpenAI moderation, fail closed, every decision audited; blocked runs shown in the UI

**Clean-up and quality**
- Multi-tenant, billing, BPMN and other dead code removed; schema and seed data only through Alembic
- Dependencies locked (`uv.lock`, synced `package-lock.json`), Python 3.13, TanStack Query v5, PyJWT
- CI on every pull request: backend unit tests, tool-runner tests, `pip-audit`, `npm audit`; generated SOUP register and SBOMs
- Frontend hides pages and actions the user's role can't use

**Modernisation**
- Native tool calling for OpenAI, Azure OpenAI and Anthropic, behind `AGENT_RUNTIME_NATIVE_TOOLS`

## 🔜 Next

**Security release follow-ups**
- Refuse to start outside development with the sample `SECURITY_SECRET_KEY` or the seeded `admin` / `admin` account
- Publish only the web UI and API ports; bind Postgres, Redis, Ollama and the rest to the internal network
- Run the backend container as a non-root user; pin images by digest
- Block private addresses for knowledge-base website sources and MCP server URLs, which the backend fetches itself (SSRF). Tools already go through the egress proxy.
- Pull the guardrail model in the published Ollama image and pass guardrail settings in the production compose
- Move Kong, Keycloak, Superset and Fluentd to an optional profile, or remove them
- Settle the Redis licence (`redis:7-alpine` is now RSALv2/SSPLv1): pin 7.2, or move to Valkey or Redis 8

**Tools**
- Per-tool secrets and the network settings in the tool editor (built, not yet merged to `master`)
- Audit record for each tool run; approval step for side-effecting tools

**Runtime**
- One `AgentRuntime` for agents and chains, replacing the prompt-based tool picker
- Native tool calling for Gemini and Ollama; structured output through each provider's JSON-schema mode
- Per-step model choice, fallback model and token/cost budgets

**Quality**
- Frontend lint (ESLint 9 flat config), more frontend tests
- Collapse and mark the integration tests that need live models
- Regenerate the OpenAPI document in CI on `master` (the publish and API-docs workflows still trigger on `main`)

## 🧭 Later

- MCP on the current spec (2026-07-28): standard client over Streamable HTTP and stdio, and an MCP server that exposes agents and workflows as tools
- Human-in-the-loop steps: pause a workflow for approval, with notifications and timeouts
- Durable, replayable runs; OpenTelemetry traces per run with tokens, cost and guardrail decisions
- Memory management UI
- Per-template evaluation sets run in CI against each configured model
- A 5-minute quickstart and more worked workflow examples

## 💡 Ideas

Have a use case that doesn't fit? Open a [feature request](https://github.com/Sathisha/multi-agent-orchestrator/issues/new?template=feature_request.yml).
