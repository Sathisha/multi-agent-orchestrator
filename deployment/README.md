# Multi-Agent Orchestrator: production deployment package

Everything needed to run the platform from pre-built images on GitHub Container Registry, without cloning the whole repository. The full guide, including a hardening checklist, is [DEPLOYMENT.md](../DEPLOYMENT.md).

## What's included

```
deployment/
├── docker-compose.prod.yml   # pulls images from ghcr.io
├── .env.example              # settings template
├── LICENSES/                 # Ollama licence and third-party notices
└── infrastructure/docker/    # config mounted by Prometheus, Kong and Superset
```

## Quick start

Prerequisites: Docker 20.10+ with Compose v2, 16 GB RAM recommended, NVIDIA GPU optional.

1. **Configure**

   ```bash
   cd deployment
   cp .env.example .env
   ```

   Set at least:

   - `SECURITY_SECRET_KEY`: `openssl rand -hex 32`
   - `SECURITY_ENCRYPTION_KEY`: `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`. Keep it with your backups; stored LLM API keys can't be read without it.
   - `POSTGRES_PASSWORD`: `openssl rand -hex 32` (letters and digits only). For an existing database, see [docs/UPGRADING.md](../docs/UPGRADING.md#set-the-database-password).
   - `TOOL_RUNNER_TOKEN`: `openssl rand -hex 32`. Without it, custom tools don't run in the sandbox.

   Every variable is described in [docs/CONFIGURATION.md](../docs/CONFIGURATION.md).

2. **Start**

   ```bash
   docker compose -f docker-compose.prod.yml up -d
   ```

   On first start Ollama pulls the guardrail model (`llama-guard3:1b`) before the other models. Agent runs are blocked until it is there, usually a few minutes; `docker compose -f docker-compose.prod.yml exec ollama ollama list` shows progress.

3. **Sign in** at http://localhost:3000 as `admin@example.com` (created by the sample data seed, `FORCE_SEEDING=true`) with the password from `SEED_ADMIN_PASSWORD`, or, if that was empty, the random one printed once in the backend log (`docker compose -f docker-compose.prod.yml logs backend | grep -A1 "generated password"`). Change the password at once. Or create your own admin first and set `FORCE_SEEDING=false`:

   ```bash
   docker compose -f docker-compose.prod.yml exec backend python -m shared.cli.create_superuser --email you@example.com --password '<strong password>'
   ```

| Service | URL |
|---|---|
| Web UI | http://localhost:3000 |
| Backend API and Swagger | http://localhost:8001, http://localhost:8001/docs |
| Prometheus | http://localhost:9090 |

Kong, Superset and Fluentd are optional and don't start unless you pass `--profile extras` or `--profile logging`; the application doesn't use them. Firewall every port except 3000 and 8001; see the hardening checklist in [DEPLOYMENT.md](../DEPLOYMENT.md).

## Configuration notes

- **OpenAI embeddings instead of Ollama:** set `MEMORY_EMBEDDING_PROVIDER=openai`, `MEMORY_EMBEDDING_MODEL=text-embedding-3-small` and `OPENAI_API_KEY`. Do this before storing data; switching later makes existing memories unsearchable.
- **Guardrails:** mandatory and fail closed. The default `GUARDRAILS_CLASSIFIER=llama_guard` uses the bundled Ollama; to use OpenAI moderation instead, set `GUARDRAILS_CLASSIFIER=openai_moderation` and `OPENAI_API_KEY` (or `GUARDRAILS_OPENAI_API_KEY`). `GUARDRAILS_PII_MODE` is `redact` (default), `block` or `allow`. The prod compose file doesn't accept `GUARDRAILS_CLASSIFIER=none`. To also screen documents, memories and tool results for prompt injection, turn on [Prompt Guard](../docs/GUARDRAILS.md#prompt-guard). See [docs/GUARDRAILS.md](../docs/GUARDRAILS.md).
- **No GPU:** remove the `deploy.resources.reservations.devices` blocks from the backend and Ollama services.
- **User-written tools:** off by default. Set `TOOL_RUNNER_TOKEN` and `CUSTOM_TOOLS_ENABLED=true` (and on Linux, gVisor with `TOOL_SANDBOX_RUNTIME=runsc`). See [docs/CUSTOM_TOOL_SANDBOX.md](../docs/CUSTOM_TOOL_SANDBOX.md).

## Updating

```bash
docker compose -f docker-compose.prod.yml pull
docker compose -f docker-compose.prod.yml up -d
```

Read [docs/UPGRADING.md](../docs/UPGRADING.md) first: the December 2026 release needs a one-time `docker network rm tool-egress` and an encryption key set before the first start.

## Stopping

```bash
docker compose -f docker-compose.prod.yml down        # keep data
docker compose -f docker-compose.prod.yml down -v     # delete all data
```

## Backups

```bash
docker compose -f docker-compose.prod.yml exec postgres pg_dump -U postgres ai_agent_framework > backup.sql
docker run --rm -v deployment_chroma_data:/data -v "$(pwd)":/backup alpine tar czf /backup/chroma.tar.gz /data
```

Back up `.env` too.

## Troubleshooting

- **Services won't start:** `docker compose -f docker-compose.prod.yml logs`. Check that ports 3000 and 8001 are free (and 8000, 8002, 8088 with `--profile extras`).
- **Every agent run is `blocked`:** the guardrail classifier isn't reachable. Check that `ollama list` (above) shows `llama-guard3:1b`; if it doesn't, run `docker compose -f docker-compose.prod.yml pull ollama && docker compose -f docker-compose.prod.yml up -d ollama` (the Ollama image published with v0.1.0 doesn't pull it), or pull it by hand with `docker compose -f docker-compose.prod.yml exec ollama ollama pull llama-guard3:1b`. Then check the backend log.
- **Out of memory:** lower `OLLAMA_MAX_LOADED_MODELS` in the compose file, or use a cloud provider.
- **Images fail to pull:** for private forks, `docker login ghcr.io` with a token that has `read:packages`, and set `GITHUB_REPOSITORY_OWNER`.

## Licensing

- **Ollama** (MIT): see `LICENSES/OLLAMA-LICENSE`.
- **Models** downloaded on first start: `nomic-embed-text` (Apache 2.0), `llama3.2` and `llama-guard3:1b` (Llama 3.2 Community License, which has conditions for commercial use and attribution). You are responsible for the licence of any model you pull.
- **Other images and packages:** see `LICENSES/THIRD-PARTY-NOTICES.md` and [docs/SOUP.md](../docs/SOUP.md).

Issues: https://github.com/Sathisha/multi-agent-orchestrator/issues
