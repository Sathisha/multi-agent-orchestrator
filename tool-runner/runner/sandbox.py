"""Start one hardened, throwaway container per tool call.

Standard library only. Talks to the container engine through the ``docker``
CLI, so the runner image needs the CLI and access to the engine socket; the
backend never gets either.
"""

from __future__ import annotations

import json
import logging
import os
import re
import subprocess
import threading
import uuid
from dataclasses import dataclass, field
from typing import Any

from . import egress_events
from .egress import CALL_ID_RE, mint_credentials, normalize_allowed_hosts

logger = logging.getLogger("tool_runner.sandbox")

HARNESS_PATH = "/opt/tool-harness/harness.py"
STARTUP_GRACE_SECONDS = 10
MAX_STDOUT_BYTES = 1_000_000
MAX_STDERR_BYTES = 64_000
MIN_EGRESS_KEY_LENGTH = 32

_MEMORY_RE = re.compile(r"^\d+[kmg]?$", re.IGNORECASE)
_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]*$")


# Why a call ended, as recorded in the audit log.
EXIT_SUCCESS = "success"
EXIT_ERROR = "error"  # the tool raised or returned an error
EXIT_TIMEOUT = "timeout"
EXIT_KILLED = "killed"  # memory or process limit
EXIT_OUTPUT_TOO_LARGE = "output_too_large"
EXIT_CRASHED = "crashed"  # the harness produced no result
EXIT_START_FAILED = "start_failed"
EXIT_REFUSED = "refused"  # the runner would not start it (network config)


class SandboxError(Exception):
    """The sandbox could not run the tool, or the tool failed."""

    def __init__(
        self,
        message: str,
        reason: str = EXIT_ERROR,
        egress: list[dict[str, Any]] | None = None,
    ):
        super().__init__(message)
        self.reason = reason
        self.egress = egress or []


@dataclass
class ToolRun:
    """A finished call: the tool's result and the egress the proxy saw."""

    result: Any
    egress: list[dict[str, Any]] = field(default_factory=list)


def new_call_id() -> str:
    return uuid.uuid4().hex


@dataclass(frozen=True)
class SandboxConfig:
    image: str = "multi-agent-orchestrator-tool-sandbox:local"
    runtime: str = ""  # "runsc" for gVisor; empty uses the engine default (runc)
    egress_network: str = "tool-egress"
    egress_proxy_url: str = "http://tool-egress-proxy:3128"
    egress_key: bytes | None = field(default=None, repr=False)
    memory: str = "256m"
    cpus: str = "0.5"
    pids_limit: int = 64
    tmp_size: str = "16m"
    max_timeout: int = 120
    docker_bin: str = "docker"
    events_dir: str = ""  # shared with the egress proxy; empty: no egress events
    extra_labels: dict[str, str] = field(default_factory=dict)

    @classmethod
    def from_env(cls, env: dict[str, str] | None = None) -> SandboxConfig:
        env = os.environ if env is None else env
        cfg = cls(
            image=env.get("TOOL_SANDBOX_IMAGE", cls.image),
            runtime=env.get("TOOL_SANDBOX_RUNTIME", cls.runtime).strip(),
            egress_network=env.get("TOOL_SANDBOX_EGRESS_NETWORK", cls.egress_network),
            egress_proxy_url=env.get("TOOL_EGRESS_PROXY_URL", cls.egress_proxy_url),
            egress_key=_egress_key(env.get("TOOL_EGRESS_PROXY_KEY", "")),
            memory=env.get("TOOL_SANDBOX_MEMORY", cls.memory),
            cpus=env.get("TOOL_SANDBOX_CPUS", cls.cpus),
            pids_limit=int(env.get("TOOL_SANDBOX_PIDS_LIMIT", cls.pids_limit)),
            tmp_size=env.get("TOOL_SANDBOX_TMP_SIZE", cls.tmp_size),
            max_timeout=int(env.get("TOOL_SANDBOX_MAX_TIMEOUT", cls.max_timeout)),
            docker_bin=env.get("DOCKER_BIN", cls.docker_bin),
            events_dir=env.get("TOOL_EGRESS_EVENTS_DIR", cls.events_dir).strip(),
        )
        cfg.validate()
        return cfg

    def validate(self) -> None:
        if not _MEMORY_RE.match(self.memory) or not _MEMORY_RE.match(self.tmp_size):
            raise ValueError(
                "TOOL_SANDBOX_MEMORY and TOOL_SANDBOX_TMP_SIZE look like 256m"
            )
        float(self.cpus)
        for value in (self.runtime, self.egress_network):
            if value and not _NAME_RE.match(value):
                raise ValueError(f"Invalid runtime or network name: {value!r}")
        if not re.match(r"^http://[A-Za-z0-9_.-]+:\d+$", self.egress_proxy_url):
            raise ValueError(
                "TOOL_EGRESS_PROXY_URL looks like http://tool-egress-proxy:3128"
            )
        if self.pids_limit < 8 or self.max_timeout < 1:
            raise ValueError("pids limit must be >= 8 and max timeout >= 1")


def _egress_key(text: str) -> bytes | None:
    """The proxy signing key, or None (network calls are then refused)."""
    return text.encode() if len(text) >= MIN_EGRESS_KEY_LENGTH else None


def proxy_env(
    cfg: SandboxConfig,
    allowed_hosts: list[str],
    ttl: int,
    call_id: str | None = None,
) -> dict[str, str]:
    """Proxy settings for one call, with credentials that carry its allow-list
    and its call id."""
    if cfg.egress_key is None:
        raise SandboxError(
            "Network access is not configured: set TOOL_EGRESS_PROXY_KEY on the "
            "tool runner and the egress proxy",
            EXIT_REFUSED,
        )
    user, password = mint_credentials(
        cfg.egress_key, allowed_hosts, ttl, call_id=call_id
    )
    scheme, _, rest = cfg.egress_proxy_url.partition("://")
    url = f"{scheme}://{user}:{password}@{rest}"
    return {
        "HTTP_PROXY": url,
        "HTTPS_PROXY": url,
        "http_proxy": url,
        "https_proxy": url,
        "NO_PROXY": "",
        "no_proxy": "",
    }


def build_run_command(
    cfg: SandboxConfig,
    container_name: str,
    network: bool,
    env: dict[str, str] | None = None,
    warm: bool = False,
) -> list[str]:
    """The `docker run` command for one tool call.

    ``env`` (proxy settings) is only used with ``network``. The egress network
    is internal, so the proxy is the only way out. ``warm`` starts a warm pool
    container: same flags, but the harness waits for its one call (see
    warm_pool.py), which brings its proxy settings in the payload.
    """
    cmd = [
        cfg.docker_bin, "run", "--rm", "-i",
        "--name", container_name,
        "--label", "managed-by=tool-runner",
        "--network", cfg.egress_network if network else "none",
        "--read-only",
        "--tmpfs", f"/tmp:rw,noexec,nosuid,nodev,size={cfg.tmp_size}",
        "--cap-drop", "ALL",
        "--security-opt", "no-new-privileges",
        "--pids-limit", str(cfg.pids_limit),
        "--memory", cfg.memory,
        "--memory-swap", cfg.memory,
        "--cpus", cfg.cpus,
        "--ulimit", "nofile=256:256",
        "--ulimit", "core=0",
        "--user", "65534:65534",
        "--workdir", "/tmp",
        "--log-driver", "none",
        "--env", "PYTHONDONTWRITEBYTECODE=1",
        "--env", "HOME=/tmp",
    ]  # fmt: skip
    if network:
        for key, value in (env or {}).items():
            cmd += ["--env", f"{key}={value}"]
    for key, value in cfg.extra_labels.items():
        cmd += ["--label", f"{key}={value}"]
    if warm:
        cmd += ["--label", "tool-runner-pool=warm"]
    if cfg.runtime:
        cmd += ["--runtime", cfg.runtime]
    cmd += [cfg.image, "python", "-I", HARNESS_PATH]
    if warm:
        cmd.append("--warm")
    return cmd


def _read_capped(stream, limit: int, sink: list[bytes]) -> None:
    """Keep the first `limit` bytes, drain and drop the rest."""
    kept = 0
    while True:
        chunk = stream.read(65536)
        if not chunk:
            break
        if kept < limit:
            sink.append(chunk[: limit - kept])
        kept += len(chunk)
    sink.append(b"" if kept <= limit else b"\x00TRUNCATED")


def _kill(cfg: SandboxConfig, name: str) -> None:
    subprocess.run(
        [cfg.docker_bin, "kill", name],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        timeout=15,
        check=False,
    )


def run_tool(
    cfg: SandboxConfig,
    code: str,
    inputs: dict[str, Any],
    context: dict[str, Any] | None,
    entry_point: str = "execute",
    timeout: int = 30,
    network: bool = False,
    allowed_hosts: list[str] | None = None,
    call_id: str | None = None,
    pool: Any = None,
) -> ToolRun:
    """Run one tool call in a fresh container.

    With ``network``, the call can reach only ``allowed_hosts`` (``"*"`` for
    any public host), through the egress proxy. Every connection the proxy
    allowed or refused for this call comes back in ``ToolRun.egress`` (or
    ``SandboxError.egress``) when ``cfg.events_dir`` is set.

    With a ``pool`` (warm_pool.WarmPool), the call uses an already started
    container when one is ready, else starts one as usual.
    """
    if call_id is None or not CALL_ID_RE.fullmatch(call_id):
        call_id = new_call_id()
    timeout = max(1, min(int(timeout), cfg.max_timeout))
    env: dict[str, str] | None = None
    if network:
        try:
            hosts = normalize_allowed_hosts(allowed_hosts or [])
        except ValueError as e:
            raise SandboxError(str(e), EXIT_REFUSED)
        if not hosts:
            raise SandboxError(
                "Tool has network access but no allowed hosts", EXIT_REFUSED
            )
        env = proxy_env(cfg, hosts, timeout + STARTUP_GRACE_SECONDS, call_id)
    try:
        result = _run_container(cfg, call_id, code, inputs, context, entry_point,
                                timeout, network, env, pool)  # fmt: skip
    except SandboxError as e:
        if network:
            e.egress = egress_events.collect(cfg.events_dir, call_id)
        raise
    egress = egress_events.collect(cfg.events_dir, call_id) if network else []
    return ToolRun(result, egress)


def _run_container(
    cfg: SandboxConfig,
    call_id: str,
    code: str,
    inputs: dict[str, Any],
    context: dict[str, Any] | None,
    entry_point: str,
    timeout: int,
    network: bool,
    env: dict[str, str] | None,
    pool: Any = None,
) -> Any:
    body = {
        "code": code,
        "entry_point": entry_point or "execute",
        "inputs": inputs,
        "context": context or {},
        "timeout": timeout,
    }
    warm = pool.take(network) if pool is not None else None
    if warm is not None:
        # Already started, on the right network, has run nothing. The proxy
        # settings for this call go in the payload instead of --env.
        proc, name = warm.proc, warm.name
        if network:
            body["env"] = env or {}
    else:
        name = f"tool-{call_id[:16]}-{uuid.uuid4().hex[:8]}"
        proc = subprocess.Popen(
            build_run_command(cfg, name, network, env),
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
    payload = json.dumps(body, default=str).encode()
    out: list[bytes] = []
    err: list[bytes] = []
    readers = [
        threading.Thread(
            target=_read_capped, args=(proc.stdout, MAX_STDOUT_BYTES, out)
        ),
        threading.Thread(
            target=_read_capped, args=(proc.stderr, MAX_STDERR_BYTES, err)
        ),
    ]
    for t in readers:
        t.daemon = True
        t.start()
    try:
        proc.stdin.write(payload)
        proc.stdin.close()
    except BrokenPipeError:
        pass

    try:
        proc.wait(timeout=timeout + STARTUP_GRACE_SECONDS)
    except subprocess.TimeoutExpired:
        _kill(cfg, name)
        proc.kill()
        proc.wait()
        raise SandboxError(f"Tool timed out after {timeout} seconds", EXIT_TIMEOUT)
    finally:
        for t in readers:
            t.join(timeout=5)

    stdout = b"".join(out)
    stderr = b"".join(err).decode("utf-8", errors="replace")
    if stdout.endswith(b"\x00TRUNCATED"):
        raise SandboxError("Tool output is too large", EXIT_OUTPUT_TOO_LARGE)
    try:
        result = json.loads(stdout.decode("utf-8", errors="replace"))
    except json.JSONDecodeError:
        if proc.returncode in (125, 126, 127):
            logger.error("docker run failed (%s): %s", proc.returncode, stderr[-2000:])
            raise SandboxError(
                "Sandbox could not start the tool container", EXIT_START_FAILED
            )
        if proc.returncode == 137:
            raise SandboxError("Tool was killed (memory or process limit)", EXIT_KILLED)
        raise SandboxError(
            f"Tool process failed (exit code {proc.returncode}): {stderr[-2000:]}",
            EXIT_CRASHED,
        )
    if not isinstance(result, dict):
        raise SandboxError("Tool produced no result", EXIT_CRASHED)
    if result.get("status") != "success":
        error = result.get("error") or "Tool failed"
        if error == "Tool timed out":
            raise SandboxError(f"Tool timed out after {timeout} seconds", EXIT_TIMEOUT)
        raise SandboxError(error)
    return result.get("result")
