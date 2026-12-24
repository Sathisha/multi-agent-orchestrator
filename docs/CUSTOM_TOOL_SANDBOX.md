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
  * `--network none`, or the internal `tool-egress` network, whose only way
    out is the egress proxy, for tools that need the internet (see below);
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

* User tools get no network unless `network_access` is `true`, and then only
  to the hosts in `allowed_hosts` (`POST/PUT /tools`, both stored in
  `tool_metadata`). The API refuses `network_access: true` with an empty list.
* Built-in and sample tools may reach any public host (`allowed_hosts: ["*"]`):
  `http_fetch` takes any URL. Private addresses are still refused, which closes
  the SSRF path in `http_fetch`.
* `allowed_hosts` entries:

  | Entry | Allows |
  |---|---|
  | `api.example.com` | that host, ports 80 and 443 |
  | `*.example.com` | any subdomain (not `example.com` itself), ports 80 and 443 |
  | `api.example.com:8443` | that host, that port only |
  | `203.0.113.7`, `[2001:db8::1]:443` | a public IP literal |
  | `*` | any public host, ports 80 and 443 |

### The egress proxy

```
sandbox ──tool-egress (internal)──► tool-egress-proxy ──tool-egress-out──► internet
```

* `tool-egress` is an **internal** Docker network. A tool container on it has
  no route out: raw sockets, DNS to the outside and the host's published ports
  (Postgres on 5432 and so on) are all unreachable. The only other member is
  `tool-egress-proxy` (`tool-runner/runner/egress_proxy.py`, standard library
  only, same image as the runner, no Docker socket, read-only, UID 65534).
* For each call the runner sets `HTTP(S)_PROXY` to the proxy with credentials
  that carry the call's allow-list and an expiry, signed with HMAC-SHA256
  (`TOOL_EGRESS_PROXY_KEY`, default `TOOL_RUNNER_TOKEN`). The proxy needs no
  state and no channel back to the runner. A tool can read its own
  credentials, but can't widen them, and they expire with the call.
  `requests`, `httpx` and `urllib` pick the proxy up on their own.
* The proxy checks the signature, the host and the port, resolves the name
  itself and refuses if **any** address is private, loopback, link-local
  (including `169.254.169.254`), CGNAT, multicast, NAT64 or in
  `TOOL_EGRESS_DENY_CIDRS`. It then connects to the address it checked, so
  DNS rebinding can't swap one in. HTTPS goes through `CONNECT` (end to end
  TLS, the proxy sees only the host name); plain HTTP is forwarded.
* Every allowed and refused connection is logged with host, port and reason.
* If the host has a public IP and services publish ports on it, add that IP
  to `TOOL_EGRESS_DENY_CIDRS`.

**Upgrading:** `tool-egress` is now internal, and Docker can't change that on
an existing network. Run `docker compose down` and `docker network rm
tool-egress` once before `docker compose up`.

### Per-tool secrets

A tool that calls an API usually needs a key. Store it on the tool instead of
in its code:

```json
PUT /tools/{id}
{"name": "...", "secrets": {"WEATHER_API_KEY": "sk-...", "OLD_KEY": null}}
```

* A string sets a secret, `null` (or `""`) deletes it, and names you leave out
  stay as they are. Names are letters, digits and underscores; at most 20 per
  tool, 8 KB each.
* Values are encrypted with the same key as LLM API keys
  (`SECURITY_ENCRYPTION_KEY`, see `shared/core/encryption.py`) and kept in
  `tool_metadata["secrets"]`. The API only ever returns `secret_names`.
* For each call the backend decrypts the tool's own secrets and passes them in
  `context["secrets"]` (`context["secrets"]["WEATHER_API_KEY"]`). They travel
  on the runner's stdin, never in environment variables or logs, and the
  container is gone after the call. Anything a caller puts in
  `context["secrets"]` is replaced.
* Secret values are replaced with `[secret NAME]` in the tool's result and in
  error messages, so they don't reach the model or the caller by mistake.
* A tool can still send its secrets to any host in its `allowed_hosts`. Keep
  that list to the API the key is for.

### Warm pool

Starting a container is most of a call's overhead. The runner keeps
`TOOL_SANDBOX_WARM_POOL` containers without network (Compose default 2) and
`TOOL_SANDBOX_WARM_POOL_NETWORK` on the egress network (default 1) started
and waiting. Measured on one host, a trivial tool went from about 215 ms to
about 65 ms. Set both to 0 to turn the pool off.

What does not change:

* A warm container is started with the same `docker run` flags as a cold one
  (same limits, user, read-only root, network, runtime), plus a label.
* No tool code is in it until a call arrives. Its harness writes `READY` and
  waits on stdin.
* **Each container runs one call and is removed** (`--rm`). Containers never
  go back to the pool, so no files, processes, imported modules or
  environment pass from one call to the next. A live test checks this.
* Network containers sit on the internal `tool-egress` network with no proxy
  credentials. The call sends its own (signed for that call, with its
  allow-list and expiry) in the payload. The harness accepts only the
  `HTTP(S)_PROXY` and `NO_PROXY` variables from there.

Unused containers are replaced after `TOOL_SANDBOX_WARM_MAX_AGE` seconds (600),
so an updated sandbox image is picked up. They exit on their own if the
runner stops, and the runner kills leftovers when it starts. If a warm
container can't start (for example, an old sandbox image without `--warm`
support), the pool waits 30 s before trying again and calls start cold.

**Upgrading:** rebuild the sandbox image (`docker compose build
tool-sandbox-image`) together with the runner, or the pool stays empty.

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

## Audit log

Every tool run, of any tool type and on either backend, writes one row to
`audit_logs` with `event_type = tool_executed`, `resource_type = tool` and
`resource_id` = the tool id. Admins read them through the audit API, for
example `GET /api/v1/audit/logs?event_types=tool_executed&resource_id=<tool id>`.

| Field | Holds |
|---|---|
| `event_id` | The `execution_id` returned by `POST /tools/{id}/execute` |
| `correlation_id` | The runner's `call_id` (in the runner and proxy logs), else `event_id` |
| `user_id` | Who ran it (API caller, or the user an agent ran for) |
| `outcome` / `error_code` | `success` / `failure`, and the exit reason when it failed |
| `severity` | `high` when egress was blocked or the code was refused, `medium` on other failures, else `low` |
| `error_message` | The error, with the tool's secrets already redacted, cut at 2,000 characters |
| `details.code_sha256` | SHA-256 of the exact code that ran; `trusted_code` says if it is shipped code |
| `details.caller` | `user_id` plus `source`, `agent_id`, `execution_id`, `chain_id`, `session_id` from the call context, when present |
| `details.backend`, `call_id`, `duration_ms`, `sandbox_duration_ms`, `timeout_seconds` | Where and how long it ran |
| `details.exit_reason` | `success`, `error` (the tool raised), `timeout`, `killed` (memory or process limit), `output_too_large`, `crashed`, `start_failed`, `refused`, `runner_unavailable`, `runner_error`, `interrupted` (the run was stopped or timed out during the call, which may still have taken effect) |
| `details.network`, `allowed_hosts` | The tool's network access for this call |
| `details.egress` | Every connection the egress proxy allowed or refused for this call: host, port, allowed, reason. At most 100 |
| `details.blocked_egress` | The refused ones, as `host:port` |

Inputs, outputs, secrets and URL paths or queries are never recorded.

How blocked egress reaches the record: the runner gives each call a
`call_id` and puts it in the signed proxy credentials. The proxy appends one
JSON line per allowed or refused connection to `<call_id>.jsonl` in the
`tool-egress-events` volume (`TOOL_EGRESS_EVENTS_DIR`), which only the proxy
and the runner mount. When the container exits, the runner reads and deletes
the file and returns the events with the result. Files are capped at 32 KB,
names must be a 32 character hex id, and the runner removes leftovers when it
starts. Connections without valid credentials have no call to file them
under and are only in the proxy's log.

The runner also logs one line per call (`run call=... code_sha256=...
exit_reason=... blocked=...`), so there is a second record outside the
database. If the backend can't write the audit row, it logs an error and still
returns the tool's result.

## Testing

* `backend/tests/unit/test_custom_tool_sandbox.py`: policy, local runner,
  runner client and fallback rules.
* `tool-runner/tests/test_runner.py`: command flags, request validation, auth.
* `tool-runner/tests/test_audit.py`: call ids in credentials, egress event
  files, the proxy recording events and exit reasons.
* `tool-runner/tests/test_warm_pool.py`: warm containers have the same
  flags, are used once, carry per-call proxy settings, are replaced when old,
  and calls fall back to cold starts.
* `backend/tests/unit/test_tool_audit.py`: one audit row per run, what it
  holds, and that inputs, outputs and secrets stay out.
* `tool-runner/tests/test_egress.py`: allow-list rules, address checks,
  signed credentials and the proxy against a local upstream.
* `tool-runner/tests/test_egress_live.py`: real sandbox and proxy containers.
  Allowed host reachable (CI), other hosts, private and metadata addresses,
  the Docker host and raw sockets refused.
* `tool-runner/tests/test_sandbox_live.py`: escape tests against real
  containers. They cover these cases: no secrets in the environment, UID
  65534, no network, internal names don't resolve, read-only root, fork-bomb
  contained, memory limit, timeout and output cap. CI runs them in the
  *Tool runner tests* workflow.

## In the UI

A tool's page (Tools, then the tool) has a **Network and secrets** card. In
edit mode it has the network switch, the allowed hosts (one per line) and the
secrets: add a name and value, or remove one. Values are never shown again.

## Turning user tools on

1. Set `TOOL_RUNNER_TOKEN` in `.env` (`openssl rand -hex 32`) and keep
   `TOOL_SANDBOX_BACKEND=runner`.
2. On Linux, install gVisor and set `TOOL_SANDBOX_RUNTIME=runsc`.
3. Set `CUSTOM_TOOLS_ENABLED=true` and restart the backend.

## Still to do

Nothing from the original plan. Possible next steps: an audit log view in
the UI, and a socket proxy in front of the Docker socket.
