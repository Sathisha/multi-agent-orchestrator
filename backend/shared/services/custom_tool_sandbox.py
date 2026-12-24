"""
Execution policy and backends for custom (Python code) tools.

Custom tools are Python source stored in the database. Policy:

* Code that ships with this repository (the built-in tools in
  ``builtin_tools.py`` and the sample tools in ``seed_data.py``) is trusted and
  always runs, matched by a SHA-256 hash of its exact source.
* Any other code (written or edited by a user) runs only when the operator
  sets ``CUSTOM_TOOLS_ENABLED=true``. The default is off.

Where the code runs is set by ``TOOL_SANDBOX_BACKEND``:

* ``runner`` sends each call to the tool-runner service (``tool-runner/``),
  which starts a throwaway container with no network (unless the tool needs
  it), a read-only root, no capabilities, no secrets and hard resource limits.
  This is the backend to use whenever user code is enabled.
* ``local`` (the default outside Docker Compose) runs the code in a child
  process of the backend with best-effort hardening (scrubbed environment,
  isolated interpreter, timeout, resource limits). It is NOT a security
  boundary: the child runs as the same OS user on the same network.

See docs/CUSTOM_TOOL_SANDBOX.md.
"""

from __future__ import annotations

import ast
import asyncio
import hashlib
import json
import logging
import os
import sys
import tempfile
import uuid
import warnings
from collections.abc import Iterable
from functools import lru_cache
from pathlib import Path
from typing import Any

ENABLE_ENV_VAR = "CUSTOM_TOOLS_ENABLED"
BACKEND_ENV_VAR = "TOOL_SANDBOX_BACKEND"
RUNNER_URL_ENV_VAR = "TOOL_RUNNER_URL"
RUNNER_TOKEN_ENV_VAR = "TOOL_RUNNER_TOKEN"
BACKENDS = ("local", "runner")
RUNNER_HTTP_GRACE_SECONDS = 20

DEFAULT_TIMEOUT_SECONDS = 30
MAX_TIMEOUT_SECONDS = 300
MAX_OUTPUT_BYTES = 1_000_000
MEMORY_LIMIT_BYTES = 512 * 1024 * 1024
FILE_SIZE_LIMIT_BYTES = 10 * 1024 * 1024

# Only these variables reach the child process. Everything else (database
# URLs, API keys, secret keys) is dropped.
_ENV_ALLOWLIST = (
    "PATH",
    "LANG",
    "LC_ALL",
    "TZ",
    "HTTP_PROXY",
    "HTTPS_PROXY",
    "NO_PROXY",
    "http_proxy",
    "https_proxy",
    "no_proxy",
    "SSL_CERT_FILE",
    "SSL_CERT_DIR",
    "REQUESTS_CA_BUNDLE",
)

_SEED_DATA_PATH = Path(__file__).resolve().parents[2] / "seed_data.py"

# The harness reads {"inputs", "context"} as JSON from stdin, runs the tool,
# and writes one JSON object to the real stdout. Anything the tool prints goes
# to stderr so it cannot forge the result.
_HARNESS = r"""
import importlib.util, json, sys
real_stdout = sys.stdout
sys.stdout = sys.stderr
def emit(obj):
    real_stdout.write(json.dumps(obj, default=str))
    real_stdout.flush()
try:
    payload = json.load(sys.stdin)
    spec = importlib.util.spec_from_file_location("tool_module", sys.argv[1])
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    entry = getattr(module, sys.argv[2], None)
    if not callable(entry):
        emit({"status": "error", "error": "Tool does not define '%s'" % sys.argv[2]})
    else:
        emit({"status": "success", "result": entry(payload["inputs"], payload["context"])})
except BaseException as e:
    emit({"status": "error", "error": "%s: %s" % (type(e).__name__, e)})
"""


class CustomToolsDisabledError(Exception):
    """Raised when user-supplied tool code is run while custom tools are disabled."""


class CustomToolRunError(Exception):
    """Raised when tool code fails, times out or returns unreadable output.

    ``reason`` is the exit reason recorded in the audit log (see EXIT_*).
    """

    def __init__(self, message: str, reason: str = "error"):
        super().__init__(message)
        self.reason = reason


# Why a tool call ended, as recorded in the audit log. The runner reports the
# same values (tool-runner/runner/sandbox.py), plus "runner_error".
EXIT_SUCCESS = "success"
EXIT_ERROR = "error"
EXIT_TIMEOUT = "timeout"
EXIT_OUTPUT_TOO_LARGE = "output_too_large"
EXIT_CRASHED = "crashed"
EXIT_REFUSED = "refused"
EXIT_RUNNER_UNAVAILABLE = "runner_unavailable"
EXIT_INTERRUPTED = "interrupted"


def custom_tools_enabled() -> bool:
    """Whether the operator has opted in to running user-supplied tool code."""
    return os.getenv(ENABLE_ENV_VAR, "false").strip().lower() in {
        "1",
        "true",
        "yes",
        "on",
    }


def code_hash(code: str) -> str:
    return hashlib.sha256(code.strip().encode("utf-8")).hexdigest()


def _seed_tool_sources(path: Path = _SEED_DATA_PATH) -> Iterable[str]:
    """Read the sample tools' code from seed_data.py without importing it."""
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", SyntaxWarning)
            warnings.simplefilter("ignore", DeprecationWarning)
            tree = ast.parse(path.read_text(encoding="utf-8"))
    except (OSError, SyntaxError):
        return []
    sources = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and getattr(node.func, "id", None) == "Tool":
            for kw in node.keywords:
                if (
                    kw.arg == "code"
                    and isinstance(kw.value, ast.Constant)
                    and isinstance(kw.value.value, str)
                ):
                    sources.append(kw.value.value)
    return sources


@lru_cache(maxsize=1)
def trusted_code_hashes() -> frozenset[str]:
    """Hashes of tool code that ships with this repository."""
    from . import builtin_tools  # local import keeps this module light to load

    sources = [t["code"] for t in builtin_tools.BUILTIN_TOOLS if t.get("code")]
    sources.extend(_seed_tool_sources())
    return frozenset(code_hash(s) for s in sources)


def is_trusted_code(code: str | None) -> bool:
    return bool(code) and code_hash(code) in trusted_code_hashes()


def ensure_execution_allowed(code: str | None, tool_name: str = "") -> None:
    """Raise CustomToolsDisabledError unless this code may run."""
    if is_trusted_code(code) or custom_tools_enabled():
        return
    raise CustomToolsDisabledError(
        f"Custom tool '{tool_name}' was not run: user-supplied tool code is disabled on this "
        f"server because it would run without a sandbox. Built-in tools still work. "
        f"An operator can set {ENABLE_ENV_VAR}=true, with {BACKEND_ENV_VAR}=runner so "
        f"tools run in the sandboxed tool runner."
    )


def _child_env() -> dict[str, str]:
    env = {k: os.environ[k] for k in _ENV_ALLOWLIST if k in os.environ}
    env.setdefault("PATH", "/usr/local/bin:/usr/bin:/bin")
    return env


def _limit_resources(cpu_seconds: int):
    def apply():  # runs in the child before exec (POSIX only)
        import resource

        for limit, value in (
            (resource.RLIMIT_CPU, cpu_seconds),
            (resource.RLIMIT_AS, MEMORY_LIMIT_BYTES),
            (resource.RLIMIT_FSIZE, FILE_SIZE_LIMIT_BYTES),
            (resource.RLIMIT_CORE, 0),
        ):
            try:
                resource.setrlimit(limit, (value, value))
            except (ValueError, OSError):
                pass

    return apply


def resolve_timeout(timeout_override: int | None, tool_timeout: int | None) -> int:
    value = timeout_override or tool_timeout or DEFAULT_TIMEOUT_SECONDS
    return max(1, min(int(value), MAX_TIMEOUT_SECONDS))


async def run_tool_code(
    code: str,
    inputs: dict[str, Any],
    context: dict[str, Any] | None = None,
    timeout: int = DEFAULT_TIMEOUT_SECONDS,
    entry_point: str = "execute",
) -> Any:
    """Run tool code in a separate, hardened (not sandboxed) Python process."""
    payload = json.dumps(
        {"inputs": inputs, "context": context or {}}, default=str
    ).encode()

    with tempfile.TemporaryDirectory(prefix="tool_") as workdir:
        tool_file = Path(workdir) / "tool_module.py"
        tool_file.write_text(code, encoding="utf-8")

        kwargs: dict[str, Any] = {}
        if os.name == "posix":
            kwargs["preexec_fn"] = _limit_resources(timeout + 1)
            kwargs["start_new_session"] = True

        proc = await asyncio.create_subprocess_exec(
            sys.executable,
            "-I",
            "-c",
            _HARNESS,
            str(tool_file),
            entry_point or "execute",
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            cwd=workdir,
            env=_child_env(),
            **kwargs,
        )
        try:
            stdout, stderr = await asyncio.wait_for(
                proc.communicate(payload), timeout=timeout
            )
        except TimeoutError:
            _kill(proc)
            await proc.wait()
            raise CustomToolRunError(
                f"Tool timed out after {timeout} seconds", EXIT_TIMEOUT
            )
        except asyncio.CancelledError:
            _kill(proc)  # the run was stopped or its step ran out of time
            raise

    if len(stdout) > MAX_OUTPUT_BYTES:
        raise CustomToolRunError("Tool output is too large", EXIT_OUTPUT_TOO_LARGE)
    try:
        result = json.loads(stdout.decode("utf-8", errors="replace"))
    except json.JSONDecodeError:
        tail = stderr.decode("utf-8", errors="replace")[-2000:]
        raise CustomToolRunError(
            f"Tool process failed (exit code {proc.returncode}): {tail}", EXIT_CRASHED
        )
    if not isinstance(result, dict):
        raise CustomToolRunError("Tool produced no result", EXIT_CRASHED)
    if result.get("status") != "success":
        raise CustomToolRunError(result.get("error") or "Tool failed")
    return result.get("result")


def _kill(proc: asyncio.subprocess.Process) -> None:
    try:
        if os.name == "posix":
            import signal

            os.killpg(proc.pid, signal.SIGKILL)
        else:
            proc.kill()
    except (ProcessLookupError, PermissionError):
        pass


def sandbox_backend() -> str:
    """The configured execution backend: "local" or "runner"."""
    value = os.getenv(BACKEND_ENV_VAR, "local").strip().lower() or "local"
    if value not in BACKENDS:
        raise CustomToolRunError(
            f"{BACKEND_ENV_VAR} must be one of {', '.join(BACKENDS)}, not {value!r}"
        )
    return value


async def _run_in_runner(
    code: str,
    inputs: dict[str, Any],
    context: dict[str, Any] | None,
    timeout: int,
    entry_point: str,
    network: bool,
    transport: Any = None,
    allowed_hosts: list[str] | None = None,
    report: dict[str, Any] | None = None,
) -> Any:
    """Run one call on the tool runner. ``report`` (if given) receives the
    runner's audit fields: call_id, exit_reason, duration_ms, code_sha256 and
    egress (connections the egress proxy allowed or refused)."""
    import httpx  # local import: only needed for the runner backend

    report = {} if report is None else report
    call_id = uuid.uuid4().hex
    report["call_id"] = call_id

    url = os.getenv(RUNNER_URL_ENV_VAR, "http://tool-runner:8080").rstrip("/")
    token = os.getenv(RUNNER_TOKEN_ENV_VAR, "")
    if not token:
        raise CustomToolRunError(
            f"{RUNNER_TOKEN_ENV_VAR} is not set, so the tool runner cannot be called",
            EXIT_RUNNER_UNAVAILABLE,
        )
    body = {
        "call_id": call_id,
        "code": code,
        "entry_point": entry_point or "execute",
        "inputs": inputs,
        "context": context or {},
        "timeout": timeout,
        "network": network,
        "allowed_hosts": list(allowed_hosts or []) if network else [],
    }
    try:
        async with httpx.AsyncClient(
            transport=transport, timeout=timeout + RUNNER_HTTP_GRACE_SECONDS
        ) as client:
            response = await client.post(
                f"{url}/run",
                content=json.dumps(body, default=str),
                headers={
                    "Authorization": f"Bearer {token}",
                    "Content-Type": "application/json",
                },
            )
    except httpx.HTTPError as e:
        raise CustomToolRunError(
            f"Tool runner is unreachable: {type(e).__name__}", EXIT_RUNNER_UNAVAILABLE
        ) from e
    if response.status_code != 200:
        raise CustomToolRunError(
            f"Tool runner refused the call (HTTP {response.status_code})",
            EXIT_RUNNER_UNAVAILABLE,
        )
    try:
        result = response.json()
    except ValueError as e:
        raise CustomToolRunError(
            "Tool runner returned an unreadable response", EXIT_RUNNER_UNAVAILABLE
        ) from e
    if not isinstance(result, dict):
        raise CustomToolRunError(
            "Tool runner returned an unreadable response", EXIT_RUNNER_UNAVAILABLE
        )
    _copy_runner_audit(result, report)
    if result.get("status") != "success":
        raise CustomToolRunError(
            result.get("error") or "Tool failed", report.get("exit_reason", EXIT_ERROR)
        )
    return result.get("result")


_MAX_EGRESS_EVENTS = 100


def _copy_runner_audit(result: dict[str, Any], report: dict[str, Any]) -> None:
    """Copy the runner's audit fields into ``report``, keeping only sane values."""
    reason = result.get("exit_reason")
    if isinstance(reason, str) and reason.isidentifier() and len(reason) <= 40:
        report["exit_reason"] = reason
    elif result.get("status") == "success":
        report["exit_reason"] = EXIT_SUCCESS
    duration = result.get("duration_ms")
    if isinstance(duration, int) and not isinstance(duration, bool):
        report["sandbox_duration_ms"] = duration
    digest = result.get("code_sha256")
    if isinstance(digest, str) and len(digest) == 64:
        report["runner_code_sha256"] = digest
    egress = []
    for event in result.get("egress") or []:
        if not isinstance(event, dict):
            continue
        port = event.get("port")
        egress.append(
            {
                "host": str(event.get("host", ""))[:255],
                "port": port if isinstance(port, int) and not isinstance(port, bool) else None,
                "allowed": event.get("allowed") is True,
                "reason": str(event.get("reason", ""))[:200],
            }
        )
        if len(egress) >= _MAX_EGRESS_EVENTS:
            break
    report["egress"] = egress


async def execute_tool_code(
    code: str,
    inputs: dict[str, Any],
    context: dict[str, Any] | None = None,
    timeout: int = DEFAULT_TIMEOUT_SECONDS,
    entry_point: str = "execute",
    network: bool = False,
    allowed_hosts: list[str] | None = None,
    report: dict[str, Any] | None = None,
) -> Any:
    """Run tool code on the configured backend.

    ``network`` and ``allowed_hosts`` only have an effect on the runner
    backend, where the egress proxy enforces them; the local backend cannot
    restrict network access.

    ``report``, if given, is filled with what the audit log records about the
    run: backend, exit_reason and, on the runner, call_id, egress and timings.
    """
    report = {} if report is None else report
    if sandbox_backend() == "runner":
        if os.getenv(RUNNER_TOKEN_ENV_VAR) or not is_trusted_code(code):
            report["backend"] = "runner"
            return await _reporting(
                report,
                _run_in_runner(
                    code,
                    inputs,
                    context,
                    timeout,
                    entry_point,
                    network,
                    allowed_hosts=allowed_hosts,
                    report=report,
                ),
            )
        # Runner not configured: shipped tools keep working in a local child
        # process (as before the runner existed); user code still fails closed.
        _warn_runner_not_configured()
    report["backend"] = "local"
    return await _reporting(
        report, run_tool_code(code, inputs, context, timeout, entry_point)
    )


async def _reporting(report: dict[str, Any], run) -> Any:
    try:
        result = await run
    except CustomToolRunError as e:
        report.setdefault("exit_reason", e.reason)
        raise
    report.setdefault("exit_reason", EXIT_SUCCESS)
    return result


@lru_cache(maxsize=1)
def _warn_runner_not_configured() -> None:
    logging.getLogger(__name__).warning(
        "%s=runner but %s is not set: built-in tools run locally and "
        "user-written tools are refused",
        BACKEND_ENV_VAR,
        RUNNER_TOKEN_ENV_VAR,
    )


def redact_secrets(text: str, secrets: dict[str, str] | None) -> str:
    """Replace secret values in an error message with ``[secret NAME]``."""
    for name, value in sorted(
        (secrets or {}).items(), key=lambda kv: len(kv[1]), reverse=True
    ):
        if value and len(value) >= 4:
            text = text.replace(value, f"[secret {name}]")
    return text


def redact_secrets_in(value: Any, secrets: dict[str, str] | None) -> Any:
    """``redact_secrets`` applied to every string in a tool result, so a tool
    cannot hand its secrets to the model or the caller, even by mistake."""
    if not secrets:
        return value
    if isinstance(value, str):
        return redact_secrets(value, secrets)
    if isinstance(value, dict):
        return {
            redact_secrets_in(k, secrets): redact_secrets_in(v, secrets)
            for k, v in value.items()
        }
    if isinstance(value, (list, tuple)):
        return [redact_secrets_in(v, secrets) for v in value]
    return value


def tool_allowed_hosts(code: str | None, metadata: dict[str, Any] | None) -> list[str]:
    """Hosts a networked tool may reach through the egress proxy.

    Shipped tools may reach any public host (``http_fetch`` takes any URL);
    the proxy still refuses private, loopback, link-local and metadata
    addresses, which closes the SSRF path. User tools get the hosts in their
    ``allowed_hosts`` metadata, and none if it is missing.
    """
    if is_trusted_code(code):
        return ["*"]
    hosts = (metadata or {}).get("allowed_hosts")
    if not isinstance(hosts, list):
        return []
    return [h for h in hosts if isinstance(h, str)]


def tool_needs_network(code: str | None, metadata: dict[str, Any] | None) -> bool:
    """Shipped tools get network access; user tools only when they ask for it
    with ``"network_access": true`` in the tool's metadata."""
    if is_trusted_code(code):
        return True
    return bool((metadata or {}).get("network_access") is True)
