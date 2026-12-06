# tool-runner

Runs custom tool code for the backend in throwaway, locked-down containers.
Design and threat model: [docs/CUSTOM_TOOL_SANDBOX.md](../docs/CUSTOM_TOOL_SANDBOX.md).

Standard library only. It needs the Docker CLI and the engine socket.

| File | What it is |
|---|---|
| `runner/server.py` | HTTP API: `POST /run` (bearer token), `GET /health` |
| `runner/sandbox.py` | Builds the `docker run` command and runs one call |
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
| `TOOL_SANDBOX_EGRESS_NETWORK` | `tool-egress` | Network for tools with network access |
| `TOOL_SANDBOX_MEMORY` / `_CPUS` / `_PIDS_LIMIT` / `_TMP_SIZE` | `256m` / `0.5` / `64` / `16m` | Per-call limits |
| `TOOL_SANDBOX_MAX_TIMEOUT` | `120` | Upper bound on a call's timeout, in seconds |
| `TOOL_RUNNER_MAX_CONCURRENCY` | `4` | Calls running at once |

## Tests

```bash
cd tool-runner
uv run --no-project --python 3.11 --with pytest python -m pytest tests -q

# Escape tests against real containers
docker build -f Dockerfile.sandbox -t multi-agent-orchestrator-tool-sandbox:local .
docker network create tool-egress
TOOL_SANDBOX_LIVE_TESTS=1 uv run --no-project --python 3.11 --with pytest python -m pytest tests/test_sandbox_live.py -q
```

## Updating sandbox packages

Edit `sandbox-requirements.in`, keeping versions in step with `backend/uv.lock`, then:

```bash
uv pip compile --generate-hashes --python-version 3.11 sandbox-requirements.in -o sandbox-requirements.txt
```
