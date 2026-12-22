# Docker images and services

What `docker-compose.yml` (development, builds from source) and `deployment/docker-compose.prod.yml` (pulls from GHCR) run. Versions and licences of every image are in [docs/SOUP.md](docs/SOUP.md).

## Used by the application

| Service | Image | Port (host) | Purpose |
|---|---|---|---|
| `backend` | built from `backend/Dockerfile` (`python:3.13-slim`) | 8001 → 8000 (loopback; `BACKEND_BIND_ADDRESS`) | FastAPI API, agent and chain execution, guardrails, RAG, memory. Runs Alembic migrations on start. Runs as user `app`: the entrypoint fixes volume ownership as root, then drops privileges. |
| `frontend` | built from `frontend/Dockerfile` (Node 22 build, nginx serve) | 3000 → 80 (`PUBLIC_BIND_ADDRESS`: loopback in dev, all interfaces in prod) | Web UI. nginx proxies `/api/` to `backend:8000`. |
| `postgres` | `postgres:15-alpine` | 5432 (dev, loopback only) | Application data |
| `redis` | `valkey/valkey:9.2.1-alpine` | 6379 (dev, loopback only) | Cache and short-lived state (health-check results, alert status). Valkey is the BSD-licensed fork of Redis 7.2 and speaks the same protocol; the service keeps the name `redis`. No password. |
| `ollama` | `ollama/ollama:0.40.21` (dev) or the `-ollama` image (prod, built from the same tag) | 11434 (dev, loopback only) | Local models: `llama3.2`, embeddings (`nomic-embed-text`) and the guardrail classifier (`llama-guard3:1b`, dev compose only for now) |
| `tool-runner` | built from `tool-runner/Dockerfile` | none | Starts one locked-down container per custom tool call. Holds the Docker socket, so it sits on the internal `tool-runner-net` only. |
| `tool-sandbox-image` | built from `tool-runner/Dockerfile.sandbox` | none | Builds or pulls the image tool calls run in, then exits |
| `tool-egress-proxy` | same image as `tool-runner` | none | The only way out for tools with network access; enforces each call's host allow-list and blocks private addresses |
| `mcp-bridge` | built from `infrastructure/docker/mcp-bridge` | 8090 → 8000 (dev, loopback only) | Exposes stdio MCP servers over HTTP for the backend |
| `prometheus` | `prom/prometheus:v2.47.0` | 9090 (dev, loopback only) | Scrapes the backend's `/metrics` |

## Optional services

These are left over from the first design and nothing in the application depends on them, so none of them start by default. Kong, Keycloak and Superset start with `docker compose --profile extras up -d`. Fluentd starts with `--profile logging`; to send container logs to it in the dev compose, add the override file: `docker compose -f docker-compose.yml -f docker-compose.logging.yml --profile logging up -d`. Without it, containers use Docker's default `json-file` driver and `docker compose logs` works as usual. Ports marked *dev* are published on `INTERNAL_BIND_ADDRESS` (default `127.0.0.1`) by the dev compose and not at all by the prod compose.

| Service | Image | Port | Note |
|---|---|---|---|
| `keycloak` (dev compose only) | `keycloak/keycloak:22.0` | 8080 (loopback) | Login is the backend's own JWT |
| `kong` | `kong:3.4` | 8000 (loopback), 8002 admin (always loopback) | The frontend talks to the backend directly |
| `superset` | `apache/superset:3.0.0` | 8088 (loopback) | Admin password from `SUPERSET_ADMIN_PASSWORD` (required); no default |
| `fluentd` | `fluent/fluentd:v1.16-debian-1` | 24224 (loopback) | `--profile logging`. Collects container logs into `./logs` when `docker-compose.logging.yml` is added; nothing reads them |

Prompt Guard is optional too, but the application does use it once it is on: `docker compose --profile prompt-guard up -d`, see [docs/GUARDRAILS.md](docs/GUARDRAILS.md#prompt-guard).

| Service | Image | Port | Note |
|---|---|---|---|
| `prompt-guard` | `ghcr.io/huggingface/text-embeddings-inference:cpu-1.10.1` | none | Prompt-injection classifier for retrieved documents, memories and tool results. Needs `HF_TOKEN`. amd64 only. |

## Pinned images

Every third-party image in `docker-compose.yml`, `deployment/docker-compose.prod.yml` and the Dockerfiles is pinned by digest as `name:tag@sha256:<digest>`. Docker pulls exactly that digest and only uses the tag as a label, so a re-pushed or hijacked tag can't change what you run. The digest is the multi-platform index, so the same line works on amd64 and arm64. The tables above list the tags; the digests are in the files.

Keycloak is pulled from Docker Hub (`keycloak/keycloak`), which the Keycloak project publishes alongside `quay.io/keycloak/keycloak`.

**Updating.** Dependabot (`.github/dependabot.yml`, `docker` and `docker-compose` ecosystems) opens weekly PRs that change the tag, the digest or both; review and merge them like any other dependency update. To update one by hand, take the digest of the tag you want and replace the whole reference:

```bash
docker buildx imagetools inspect postgres:15-alpine --format '{{json .Manifest.Digest}}'
# or, without buildx:
docker pull postgres:15-alpine && docker inspect --format '{{index .RepoDigests 0}}' postgres:15-alpine
```

Use the index digest (what `imagetools inspect` prints), not a single-platform one. Keep the tag in front of `@sha256:` so readers, Dependabot and `make soup` still see the version. When you add a new image, pin it the same way and add it to `scripts/deps/soup-metadata.toml`. Images built here (`multi-agent-orchestrator-*`) are not pinned; the prod compose takes them from GHCR, where each is signed by digest (see below).

## Volumes

`postgres_data`, `valkey_data` (cache; replaces `redis_data`, which Valkey can't read), `chroma_data` (vector store), `ollama_data` (models), `prompt_guard_data` (Prompt Guard model), `prometheus_data`, `superset_data`.

## Networks

| Network | Internal | Members |
|---|---|---|
| `ai-agent-network` | no | everything except the tool sandbox |
| `tool-runner-net` | yes | `backend`, `tool-runner` |
| `tool-egress` | yes | tool sandboxes with network access, `tool-egress-proxy` |
| `tool-egress-out` | no | `tool-egress-proxy` (its route out) |

`tool-egress` became internal in December 2026. An existing network has to be removed once (`docker network rm tool-egress`) before `docker compose up`; see [docs/UPGRADING.md](docs/UPGRADING.md).

## GPU

The backend and Ollama reserve all NVIDIA GPUs (`deploy.resources.reservations.devices`). That needs the NVIDIA Container Toolkit; without a GPU, delete those blocks.

## Published images

Pushes to `master` (tagged `latest`) and tags `v*.*.*` publish `backend`, `frontend`, `ollama`, `mcp-bridge`, `tool-runner` and `tool-sandbox` to `ghcr.io/<owner>/multi-agent-orchestrator-<name>`. Pull requests build the images without pushing them. See [DEPLOYMENT.md](DEPLOYMENT.md#images).

Each pushed image is signed by digest with keyless cosign, so you can check that an image came from this repository's workflow:

```bash
cosign verify ghcr.io/<owner>/multi-agent-orchestrator-backend:latest \
  --certificate-identity-regexp 'https://github.com/<owner>/multi-agent-orchestrator/.github/workflows/docker-publish.yml@.*' \
  --certificate-oidc-issuer https://token.actions.githubusercontent.com
```
