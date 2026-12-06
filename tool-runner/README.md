# tool-runner

Runs custom tool code for the backend in throwaway, locked-down containers.
Design and threat model: [docs/CUSTOM_TOOL_SANDBOX.md](../docs/CUSTOM_TOOL_SANDBOX.md).

Standard library only. It needs the Docker CLI and the engine socket.

| File | What it is |
|---|---|
| `runner/server.py` | HTTP API: `POST /run` (bearer token), `GET /health` |
| `runner/sandbox.py` | Builds the `docker run` command and runs one call |
| `runner/egress.py` | Allow-list rules, address checks and signed proxy credentials |
| `runner/egress_proxy.py` | Filtering forward proxy (`python -m runner.egress_proxy`), the only way out of `tool-egress` |
| `runner/harness.py` | Runs inside the sandbox; JSON in on stdin, JSON out on stdout |
| `Dockerfile` | Runner image (`docker:29-cli` + Python) |
| `Dockerfile.sandbox` | Image each tool call runs in |
| `sandbox-requirements.txt` | Hash-pinned packages available to tools (mirror `backend/uv.lock`) |

## Configuration

| Variable | Default | Meaning |
|---|---|---|
| `TOOL_RUNNER_TOKEN` | (none) | Shared with the backend; at least 32 characters. Without it every call gets 503. |
| `TOOL_SANDBOX_IMAGE` | `multi-agent-orchestrator-tool-sandbox:local` | Image for tool calls |
| `TOOL_SANDBOX_RUNTIME` | engine default | `runsc` for gVisor |
| `TOOL_SANDBOX_EGRESS_NETWORK` | `tool-egress` | Internal network for tools with network access |
| `TOOL_EGRESS_PROXY_URL` | `http://tool-egress-proxy:3128` | Egress proxy, as seen from that network |
| `TOOL_EGRESS_PROXY_KEY` | (none) | Signs each call's allow-list; same value on the proxy. At least 32 characters. Without it, calls with network access are refused. |
| `TOOL_SANDBOX_MEMORY` / `_CPUS` / `_PIDS_LIMIT` / `_TMP_SIZE` | `256m` / `0.5` / `64` / `16m` | Per-call limits |
| `TOOL_SANDBOX_MAX_TIMEOUT` | `120` | Upper bound on a call's timeout, in seconds |
| `TOOL_RUNNER_MAX_CONCURRENCY` | `4` | Calls running at once |
| `TOOL_SANDBOX_WARM_POOL` / `_NETWORK` | `0` / same | Pre-started containers without / with network access (0-32 each). See below. |
| `TOOL_SANDBOX_WARM_MAX_AGE` | `600` | Seconds before an unused warm container is replaced |
| `TOOL_EGRESS_EVENTS_DIR` | (none) | Directory shared with the egress proxy for per-call egress events (audit log). Empty: no events. |

Egress proxy (`python3 -m runner.egress_proxy`): `TOOL_EGRESS_PROXY_KEY`,
`TOOL_EGRESS_EVENTS_DIR` (same directory as the runner's),
`TOOL_EGRESS_DENY_CIDRS` (extra ranges to refuse, comma separated),
`TOOL_EGRESS_PROXY_PORT` (`3128`), `TOOL_EGRESS_MAX_CONNECTIONS` (`256`).

## Tests

```bash
cd tool-runner
uv run --no-project --python 3.11 --with pytest python -m pytest tests -q

# Escape tests against real containers
docker build -f Dockerfile.sandbox -t multi-agent-orchestrator-tool-sandbox:local .
docker network create --internal tool-egress
TOOL_SANDBOX_LIVE_TESTS=1 uv run --no-project --python 3.11 --with pytest python -m pytest tests/test_sandbox_live.py tests/test_egress_live.py -q
```

## Updating sandbox packages

Edit `sandbox-requirements.in`, keeping versions in step with `backend/uv.lock`, then:

```bash
uv pip compile --generate-hashes --python-version 3.11 sandbox-requirements.in -o sandbox-requirements.txt
```
