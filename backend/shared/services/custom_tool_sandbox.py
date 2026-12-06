"""
Execution policy and runner for custom (Python code) tools.

Custom tools are Python source stored in the database. Until a real sandbox
exists (see docs/CUSTOM_TOOL_SANDBOX.md), running that code means running it
inside the backend container, next to the database credentials and API keys.
So this module enforces a simple policy:

* Code that ships with this repository (the built-in tools in
  ``builtin_tools.py`` and the sample tools in ``seed_data.py``) is trusted and
  always runs, matched by a SHA-256 hash of its exact source.
* Any other code (written or edited by a user) runs only when the operator
  sets ``CUSTOM_TOOLS_ENABLED=true``. The default is off.

The runner below applies best-effort hardening (scrubbed environment, isolated
interpreter, temporary working directory, timeout, resource limits). It is NOT
a security boundary: the child process runs as the same OS user, on the same
network, and can still read files and other processes' environments that this
user can read. Only enable user code on a single-user, trusted deployment.
"""

from __future__ import annotations

import ast
import asyncio
import hashlib
import json
import os
import sys
import tempfile
import warnings
from collections.abc import Iterable
from functools import lru_cache
from pathlib import Path
from typing import Any

ENABLE_ENV_VAR = "CUSTOM_TOOLS_ENABLED"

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
    """Raised when tool code fails, times out or returns unreadable output."""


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
        f"An operator can set {ENABLE_ENV_VAR}=true on a trusted, single-user deployment."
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
            raise CustomToolRunError(f"Tool timed out after {timeout} seconds")

    if len(stdout) > MAX_OUTPUT_BYTES:
        raise CustomToolRunError("Tool output is too large")
    try:
        result = json.loads(stdout.decode("utf-8", errors="replace"))
    except json.JSONDecodeError:
        tail = stderr.decode("utf-8", errors="replace")[-2000:]
        raise CustomToolRunError(
            f"Tool process failed (exit code {proc.returncode}): {tail}"
        )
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
