# Deployment Guide

How to run Multi-Agent Orchestrator on a server with Docker Compose. Upgrading an existing install? Start with [docs/UPGRADING.md](docs/UPGRADING.md).

## Option 1: the deployment package (recommended)

[`deployment/`](deployment/README.md) is self-contained: a compose file that pulls pre-built images from GHCR, an `.env.example` and the config files the services mount.

```bash
cd deployment
cp .env.example .env        # then fill it in, see below
docker compose -f docker-compose.prod.yml up -d
```

On first start the Ollama service pulls the guardrail model (`llama-guard3:1b`) before `nomic-embed-text` and `llama3.2`. Agent runs are blocked until it is there, usually a few minutes; `docker compose -f docker-compose.prod.yml exec ollama ollama list` shows progress.

## Option 2: build from source

```bash
git clone https://github.com/Sathisha/multi-agent-orchestrator.git
cd multi-agent-orchestrator
cp .env.example .env
docker compose up -d --build
```

`docker-compose.yml` mounts `./backend` into the backend container for live reload, so it suits development more than production.

## Settings you must change

| Variable | |
|---|---|
| `SECURITY_SECRET_KEY` | Signs login tokens. The sample value is public. `openssl rand -hex 32` |
| `SECURITY_ENCRYPTION_KEY` | Encrypts stored LLM API keys. Keep it: if it changes, stored keys are lost. `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"` |
| `POSTGRES_PASSWORD` | Database password, letters and digits only. Compose stops without it. `openssl rand -hex 32` |
| `TOOL_RUNNER_TOKEN` | Backend to tool sandbox secret, at least 32 characters. `openssl rand -hex 32` |
| `FORCE_SEEDING` | `true` by default, which creates sample data and the `SEED_ADMIN_EMAIL` admin account (default `admin@example.com`) with `SEED_ADMIN_PASSWORD`, or a random password printed once in the backend log. Create your own admin and set it to `false`, or change that password at once. |

The full list is in [docs/CONFIGURATION.md](docs/CONFIGURATION.md).

Create the first administrator:

```bash
docker compose exec backend python -m shared.cli.create_superuser --email you@example.com --password '<strong password>'
```

Then add other users on the **Users** page. New users get `standard_user` (view and run agents and workflows). Give `service_user` to people who build agents and workflows, and `super_admin` to administrators. See [docs/ACCESS_CONTROL.md](docs/ACCESS_CONTROL.md).

## Accessing the application

| Service | Default |
|---|---|
| Web UI | http://localhost:3000 |
| Backend API | http://localhost:8001 (`/docs` for Swagger) |
| Prometheus | http://localhost:9090 |

## Hardening checklist

Before exposing a server:

- **Put a TLS reverse proxy** (nginx, Traefik, Caddy) in front of the web UI and API.
- **Ports.** The prod compose publishes only the web UI (`PUBLIC_BIND_ADDRESS`, default all interfaces, port 3000) and the API on loopback (`BACKEND_BIND_ADDRESS`, port 8001; the UI proxies `/api`). Postgres, Redis, Ollama, the MCP bridge and Prometheus are reachable on the Docker network only; Fluentd and the Kong admin API listen on loopback. The dev compose publishes everything on `127.0.0.1`.
- **Optional services.** Kong, Keycloak and Superset start only with `--profile extras`; Superset then needs `SUPERSET_ADMIN_PASSWORD`. Fluentd starts only with `--profile logging`.
- **Add the host's public IP to `TOOL_EGRESS_DENY_CIDRS`** so sandboxed tools can't reach published ports on it.
- **On Linux, install gVisor** and set `TOOL_SANDBOX_RUNTIME=runsc` before enabling user-written tools.
- **The tool runner mounts the Docker socket**, which is root-equivalent on the host. Consider rootless Docker or a socket proxy ([docs/CUSTOM_TOOL_SANDBOX.md](docs/CUSTOM_TOOL_SANDBOX.md)).

## Updating

```bash
docker compose -f docker-compose.prod.yml pull
docker compose -f docker-compose.prod.yml up -d
```

Migrations run automatically on start. Read [docs/UPGRADING.md](docs/UPGRADING.md) for steps a release needs before you pull.

## Images

`.github/workflows/docker-publish.yml` builds and pushes these to `ghcr.io/<owner>/` on version tags (`v*.*.*`):

- `multi-agent-orchestrator-backend`
- `multi-agent-orchestrator-frontend`
- `multi-agent-orchestrator-ollama`
- `multi-agent-orchestrator-mcp-bridge`
- `multi-agent-orchestrator-tool-runner` (also runs the egress proxy)
- `multi-agent-orchestrator-tool-sandbox`

Every push to `master` publishes `:latest` and a `sha-<commit>` tag; `v*.*.*` tags publish versioned images. For private forks, log in on the server first: `docker login ghcr.io -u <user>` with a PAT that has `read:packages`.

## Resources

- 16 GB RAM recommended; Ollama reserves 4 GB and may use 8 GB.
- GPU optional. Without an NVIDIA GPU, remove the `deploy.resources.reservations.devices` blocks from the backend and Ollama services.
- Disk: about 4 GB for the default models, plus data.

## Backups

```bash
# Database
docker compose -f docker-compose.prod.yml exec postgres pg_dump -U postgres ai_agent_framework > backup.sql

# Vector store and models (volume names start with the Compose project name; see `docker volume ls`)
docker run --rm -v deployment_chroma_data:/data -v "$(pwd)":/backup alpine tar czf /backup/chroma.tar.gz /data
```

Keep `.env` (above all `SECURITY_ENCRYPTION_KEY`) with the backup: the database alone can't decrypt stored API keys.

## Support

- Issues: https://github.com/Sathisha/multi-agent-orchestrator/issues
- Security problems: see [SECURITY.md](SECURITY.md)
