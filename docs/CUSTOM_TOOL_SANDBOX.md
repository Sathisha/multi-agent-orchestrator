# Custom tool sandbox: status and plan

## Where things stand

Custom tools are Python source stored in the `tools` table and run by
`ToolRegistryService._execute_custom_tool`. Before this change the backend ran
that code with `python -c` inside its own container, with the full process
environment (database URL, LLM API keys, secret key), no timeout, and the same
network access as the API (Postgres, Redis, Ollama, Keycloak).

What the code does now (`backend/shared/services/custom_tool_sandbox.py`):

| Code | Runs when | Why |
|---|---|---|
| Built-in tools (`builtin_tools.py`) and sample tools (`seed_data.py`) | Always | Shipped with the repo and reviewed. Matched by SHA-256 of the exact source, so an edited copy is treated as user code. |
| Anything else (written or edited by a user) | Only with `CUSTOM_TOOLS_ENABLED=true` | Not sandboxed yet. Default is `false`. |

Every run, trusted or not, also gets best-effort hardening:

* a separate interpreter started with `-I` in a throwaway temp directory;
* an environment reduced to `PATH`, locale, proxy and CA-bundle variables, so
  database URLs and API keys are not inherited;
* inputs passed as JSON on stdin (not pasted into source), the result read from
  a private channel the tool cannot forge by printing;
* a wall-clock timeout (tool setting or override, capped at 300 s) that kills
  the process group, plus CPU, memory (512 MB), file-size and core-dump limits.

**This is not a security boundary.** The child runs as the same OS user on the
same network. Malicious code can still read `/proc/<pid>/environ` of the API
process, read files the backend can read (including any `.env`), and connect to
Postgres or Redis. That is why user code stays off by default.

## Target design

Run tool code in a separate, disposable sandbox that holds no secrets and has
no route to internal services.

```
backend ──(HTTP, internal network, shared token)──► tool-runner ──► one sandbox per call
                                                                    (gVisor container or microVM)
```

### 1. A `ToolSandbox` interface in the backend

```python
class ToolSandbox(Protocol):
    async def run(self, code: str, entry_point: str, inputs: dict,
                  context: dict, limits: Limits, egress: list[str]) -> Any: ...
```

Implementations, picked by `TOOL_SANDBOX_BACKEND`:

* `local` – today's hardened subprocess. Development only, user code still
  gated by `CUSTOM_TOOLS_ENABLED`.
* `runner` – calls the `tool-runner` service below. The production default.
* `remote` (optional) – a hosted sandbox API (E2B, Modal, Daytona and similar)
  for deployments that cannot run their own isolation.

### 2. A separate `tool-runner` service

A small service with its own image and **no** database, Redis or LLM
credentials. The backend never gets the Docker socket; only the runner talks to
the container runtime. For each call the runner starts a fresh container:

* runtime `runsc` (gVisor) where the host supports it, plain `runc` with the
  flags below as the fallback (for example Docker Desktop on Windows);
* `--network none` by default, `--read-only` root with a small `tmpfs` for
  `/tmp`, `--cap-drop ALL`, `--security-opt no-new-privileges`, default
  seccomp profile, non-root UID;
* `--memory`, `--cpus`, `--pids-limit` and a hard wall-clock kill;
* a pinned image with an allow-listed set of packages (`httpx`, `requests`,
  standard library). No `pip install` at run time.

A pool of pre-warmed containers can come later if start-up latency matters.
Firecracker microVMs give a stronger boundary but need KVM on the host, so they
fit a Linux server deployment rather than a laptop; the interface allows either.

### 3. Network egress per tool

Tools such as weather or Wikipedia need the internet but never the internal
network. Give each tool an `allowed_hosts` list. When it is non-empty, attach
the sandbox to an egress-only network whose only route out is a filtering proxy
that allows those hosts and blocks private, link-local and metadata address
ranges. This also fixes the SSRF path for the built-in `http_fetch` tool.

### 4. Secrets per tool, never from the environment

If a tool needs an API key, store it encrypted against that tool and pass it in
`context["secrets"]` for that call only. Nothing is inherited from the runner's
environment.

### 5. Guardrails and audit

* Treat tool output as untrusted input to the model (ties in with the
  guardrails work).
* Log every run: tool id and code hash, caller, duration, exit reason, bytes
  out, blocked egress attempts.
* Only owners or admins can create or edit custom tools; a code change resets
  the tool to `draft` until it is validated again.

## Re-enabling user tools

Turn `CUSTOM_TOOLS_ENABLED` into "allowed when the sandbox backend is not
`local`" once all of these hold:

1. The `runner` backend is deployed and is the default in Compose files.
2. Tests show a tool cannot read backend environment variables, reach
   Postgres/Redis/Ollama/Keycloak or cloud metadata, write outside `/tmp`,
   fork-bomb, or outlive its timeout.
3. Egress allow-lists and per-tool secrets are in place.
4. Create/edit endpoints require authentication and ownership (tracked in the
   endpoint auth work).

## Suggested order

1. (done) Default-off flag, trusted-code allow-list, hardened local runner.
2. `ToolSandbox` interface plus `runner` service with Docker hardening flags.
3. gVisor runtime where available, escape tests in CI.
4. Egress proxy and per-tool `allowed_hosts`.
5. Per-tool secrets, audit log, then flip the default.
