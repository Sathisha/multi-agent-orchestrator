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

logger = logging.getLogger("tool_runner.sandbox")

HARNESS_PATH = "/opt/tool-harness/harness.py"
STARTUP_GRACE_SECONDS = 10
MAX_STDOUT_BYTES = 1_000_000
MAX_STDERR_BYTES = 64_000

_MEMORY_RE = re.compile(r"^\d+[kmg]?$", re.IGNORECASE)
_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]*$")


class SandboxError(Exception):
    """The sandbox could not run the tool, or the tool failed."""


@dataclass(frozen=True)
class SandboxConfig:
    image: str = "multi-agent-orchestrator-tool-sandbox:local"
    runtime: str = ""  # "runsc" for gVisor; empty uses the engine default (runc)
    egress_network: str = "tool-egress"
    memory: str = "256m"
    cpus: str = "0.5"
    pids_limit: int = 64
    tmp_size: str = "16m"
    max_timeout: int = 120
    docker_bin: str = "docker"
    extra_labels: dict[str, str] = field(default_factory=dict)

    @classmethod
    def from_env(cls, env: dict[str, str] | None = None) -> SandboxConfig:
        env = os.environ if env is None else env
        cfg = cls(
            image=env.get("TOOL_SANDBOX_IMAGE", cls.image),
            runtime=env.get("TOOL_SANDBOX_RUNTIME", cls.runtime).strip(),
            egress_network=env.get("TOOL_SANDBOX_EGRESS_NETWORK", cls.egress_network),
            memory=env.get("TOOL_SANDBOX_MEMORY", cls.memory),
            cpus=env.get("TOOL_SANDBOX_CPUS", cls.cpus),
            pids_limit=int(env.get("TOOL_SANDBOX_PIDS_LIMIT", cls.pids_limit)),
            tmp_size=env.get("TOOL_SANDBOX_TMP_SIZE", cls.tmp_size),
            max_timeout=int(env.get("TOOL_SANDBOX_MAX_TIMEOUT", cls.max_timeout)),
            docker_bin=env.get("DOCKER_BIN", cls.docker_bin),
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
        if self.pids_limit < 8 or self.max_timeout < 1:
            raise ValueError("pids limit must be >= 8 and max timeout >= 1")


def build_run_command(
    cfg: SandboxConfig, container_name: str, network: bool
) -> list[str]:
    """The `docker run` command for one tool call."""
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
    for key, value in cfg.extra_labels.items():
        cmd += ["--label", f"{key}={value}"]
    if cfg.runtime:
        cmd += ["--runtime", cfg.runtime]
    cmd += [cfg.image, "python", "-I", HARNESS_PATH]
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
) -> Any:
    """Run one tool call in a fresh container and return its result."""
    timeout = max(1, min(int(timeout), cfg.max_timeout))
    name = f"tool-{uuid.uuid4().hex[:16]}"
    payload = json.dumps(
        {
            "code": code,
            "entry_point": entry_point or "execute",
            "inputs": inputs,
            "context": context or {},
            "timeout": timeout,
        },
        default=str,
    ).encode()

    proc = subprocess.Popen(
        build_run_command(cfg, name, network),
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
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
        raise SandboxError(f"Tool timed out after {timeout} seconds")
    finally:
        for t in readers:
            t.join(timeout=5)

    stdout = b"".join(out)
    stderr = b"".join(err).decode("utf-8", errors="replace")
    if stdout.endswith(b"\x00TRUNCATED"):
        raise SandboxError("Tool output is too large")
    try:
        result = json.loads(stdout.decode("utf-8", errors="replace"))
    except json.JSONDecodeError:
        if proc.returncode in (125, 126, 127):
            logger.error("docker run failed (%s): %s", proc.returncode, stderr[-2000:])
            raise SandboxError("Sandbox could not start the tool container")
        if proc.returncode == 137:
            raise SandboxError("Tool was killed (memory or process limit)")
        raise SandboxError(
            f"Tool process failed (exit code {proc.returncode}): {stderr[-2000:]}"
        )
    if result.get("status") != "success":
        error = result.get("error") or "Tool failed"
        if error == "Tool timed out":
            error = f"Tool timed out after {timeout} seconds"
        raise SandboxError(error)
    return result.get("result")
