# Custom tool sandbox

Custom tools are Python source stored in the `tools` table. This page covers
who may run them, where they run, and what is still to do.

## Policy

| Code | Runs when |
|---|---|
| Built-in tools (`builtin_tools.py`) and sample tools (`seed_data.py`) | Always. Matched by SHA-256 of the exact shipped source, so an edited copy is user code. |
| Anything else (written or edited by a user) | Only with `CUSTOM_TOOLS_ENABLED=true`. Default `false`. |

Policy lives in `backend/shared/services/custom_tool_sandbox.py`.

## Where tool code runs

`TOOL_SANDBOX_BACKEND` picks the backend:

| Backend | Used by | Isolation |
|---|---|---|
| `runner` | Docker Compose (dev and prod) | One throwaway container per call, started by the `tool-runner` service. A real boundary. |
| `local` | Default outside Compose, unit tests | Child process of the backend with a scrubbed environment, timeout and rlimits. **Not** a boundary: same user, same network. |

If `TOOL_SANDBOX_BACKEND=runner` but `TOOL_RUNNER_TOKEN` is not set, built-in
tools fall back to `local` (as before the runner existed) and user-written tools
are refused. Nothing silently runs user code outside the sandbox.

### The runner

```
backend ──HTTP + bearer token──► tool-runner ──docker run──► sandbox container (one per call)
         (tool-runner-net,        (no DB or LLM               (tool-sandbox image)
          internal only)           secrets)
```

* **`tool-runner/`** is a small, standard-library-only Python service. It
  checks the bearer token (`TOOL_RUNNER_TOKEN`, at least 32 characters; without
  it every call gets 503), validates the request, limits concurrency and starts
  a container through the Docker CLI.
* **Each sandbox container** runs with:
  * `--network none`, or the isolated `tool-egress` network for tools that need
    the internet (see below);
  * `--read-only` root, a 16 MB `noexec` tmpfs at `/tmp`, nothing mounted;
  * `--cap-drop ALL`, `no-new-privileges`, the default seccomp profile, UID 65534;
  * 256 MB memory with no swap, half a CPU, 64 processes, 256 open files;
  * a wall-clock limit inside (`SIGALRM`) and outside (`docker kill`), capped at
    120 s; output capped at 1 MB;
  * `--runtime runsc` (gVisor) when `TOOL_SANDBOX_RUNTIME=runsc`.
* **The sandbox image** (`tool-runner/Dockerfile.sandbox`) is
  `python:3.11-slim` plus `httpx`, `requests`, `beautifulsoup4` and `pytz`,
  installed with `--require-hashes` from `sandbox-requirements.txt`. That is
  every package the shipped tools import. Tools cannot `pip install`.
* **The harness** reads the call as JSON on stdin and writes one JSON result to
  stdout. Tool `print` output goes to stderr, so a tool cannot forge a result.

### Network access

* Built-in and sample tools get network access (web search, Wikipedia, weather).
* User tools get none unless their `network_access` field is `true`
  (`POST/PUT /tools`, stored in `tool_metadata`).
* With network access, the container joins `tool-egress`, a bridge network
  that no other service is on. Names such as `postgres`, `redis` or `ollama` do
  not resolve, and Docker isolates bridge networks from each other.
* Ports published on the host (for example Postgres on 5432) can still be
  reached through the host's address. The egress proxy below closes that gap.

### gVisor

On a Linux host, install gVisor
([docs](https://gvisor.dev/docs/user_guide/install/)), register `runsc` with
Docker, and set `TOOL_SANDBOX_RUNTIME=runsc`. Tools then run against gVisor's
user-space kernel instead of the host kernel. Docker Desktop on Windows and
macOS has no `runsc`; leave the variable empty there and the hardened `runc`
settings above apply.

### The Docker socket

The runner needs the engine socket, which is equivalent to root on the host.
That is why it is only on `tool-runner-net` (internal, backend-only), needs the
token, has no other secrets and only ever runs the configured image with fixed
flags. For more defence, run Docker rootless or put a socket proxy that only
allows `containers/create|start|attach|kill` in front of it.

## Testing

* `backend/tests/unit/test_custom_tool_sandbox.py`: policy, local runner,
  runner client and fallback rules.
* `tool-runner/tests/test_runner.py`: command flags, request validation, auth.
* `tool-runner/tests/test_sandbox_live.py`: escape tests against real
  containers. They cover these cases: no secrets in the environment, UID
  65534, no network, internal names don't resolve, read-only root, fork-bomb
  contained, memory limit, timeout and output cap. CI runs them in the
  *Tool runner tests* workflow.

## Turning user tools on

1. Set `TOOL_RUNNER_TOKEN` in `.env` (`openssl rand -hex 32`) and keep
   `TOOL_SANDBOX_BACKEND=runner`.
2. On Linux, install gVisor and set `TOOL_SANDBOX_RUNTIME=runsc`.
3. Set `CUSTOM_TOOLS_ENABLED=true` and restart the backend.

## Still to do

1. **Egress proxy.** Per-tool `allowed_hosts`, enforced by a filtering proxy
   that blocks private, link-local and metadata ranges. This also fixes the
   SSRF path in the built-in `http_fetch` tool.
2. **Per-tool secrets.** Store API keys encrypted against the tool and pass
   them in `context["secrets"]` for that call only.
3. **Audit log.** Record tool id, code hash, caller, duration, exit reason
   and blocked egress for each run.
4. **UI.** Add a "Network access" switch to the tool editor. The API already
   accepts `network_access`.
5. **Warm pool.** Keep pre-started containers ready, if the ~0.3 s start-up
   cost per call matters.
