# Roadmap

Where Multi-Agent Orchestrator is heading. Priorities can change; the [issue tracker](https://github.com/Sathisha/multi-agent-orchestrator/issues) has the current detail. Want to help? Look for [`good first issue`](https://github.com/Sathisha/multi-agent-orchestrator/labels/good%20first%20issue) and [`help wanted`](https://github.com/Sathisha/multi-agent-orchestrator/labels/help%20wanted), and read [CONTRIBUTING.md](CONTRIBUTING.md).

## ✅ Available in v0.1.0

- VS Code-style workspace for agents, workflows, tools, MCP servers and knowledge bases
- Workflow orchestration with branching, parallel execution and conditional routing
- LLM management: OpenAI, Anthropic, Azure OpenAI, Google Gemini and local Ollama, with a model test playground
- MCP integration for tool, resource and prompt discovery
- RAG knowledge bases (PDF upload, web scraping, vector search with ChromaDB)
- RBAC (Casbin), Keycloak authentication, guardrails and audit logs
- REST API for running workflows; Docker-first deployment with images on GHCR

## 🔜 Next (v0.2)

**Reliability and quality**
- Continuous integration: run backend unit tests and frontend type checks on every pull request
- Broader test coverage: data models, agent configuration and versioning, workflow ordering and dependency validation, LLM provider fallback
- Fix the Docker publish workflow so images also build on pushes to the default branch, not only on tags

**Security**
- Enforce sign-in in the frontend for all workspace routes, with clear errors for failed logins
- Property tests for access-control enforcement and permission updates

**Workflows**
- Human-in-the-loop steps: pause a workflow for approval, with notifications and timeouts
- Template library: ready-made agents and workflows to start from

**Docs**
- A 5-minute quickstart with a local Ollama model
- More worked workflow examples alongside the Smartphone Buying Guide

## 🧭 Later

- MCP server catalog in the UI, with connection checks and a tool test panel
- Observability: richer traces, metrics dashboards and cost tracking per run
- Plugin packaging for custom tools
- Production hardening: performance tuning, backup and restore guides

## 💡 Ideas

Have a use case that doesn't fit? Open a [feature request](https://github.com/Sathisha/multi-agent-orchestrator/issues/new?template=feature_request.yml).
