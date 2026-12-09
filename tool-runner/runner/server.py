"""HTTP API of the tool runner. Standard library only.

POST /run      {"code", "entry_point", "inputs", "context", "timeout", "network",
                "allowed_hosts", "call_id"}
               -> 200 {"status": "success", "result": ..., <audit fields>}
               -> 200 {"status": "error", "error": "...", <audit fields>}

Audit fields: "call_id" (the caller's, or a new one), "exit_reason" (see
sandbox.EXIT_*), "duration_ms", "code_sha256" and "egress" (connections the
proxy allowed or refused for this call).
GET  /health   -> 200 {"status": "ok"}

Every request except /health needs ``Authorization: Bearer <TOOL_RUNNER_TOKEN>``.
"""

from __future__ import annotations

import functools
import hashlib
import hmac
import subprocess
import json
import logging
import os
import threading
import time
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

from . import egress_events
from .egress import CALL_ID_RE, normalize_allowed_hosts
from .sandbox import (
    EXIT_SUCCESS,
    SandboxConfig,
    SandboxError,
    ToolRun,
    new_call_id,
    run_tool,
)
from .warm_pool import WarmPool

logger = logging.getLogger("tool_runner")

MAX_BODY_BYTES = 1_000_000
MIN_TOKEN_LENGTH = 32


class RequestError(Exception):
    def __init__(self, status: HTTPStatus, message: str):
        super().__init__(message)
        self.status = status


def parse_run_request(body: bytes) -> dict[str, Any]:
    try:
        data = json.loads(body)
    except (json.JSONDecodeError, UnicodeDecodeError):
        raise RequestError(HTTPStatus.BAD_REQUEST, "Body must be JSON")
    if not isinstance(data, dict):
        raise RequestError(HTTPStatus.BAD_REQUEST, "Body must be a JSON object")
    code = data.get("code")
    if not isinstance(code, str) or not code.strip():
        raise RequestError(HTTPStatus.BAD_REQUEST, "'code' must be a non-empty string")
    inputs = data.get("inputs", {})
    context = data.get("context", {})
    if not isinstance(inputs, dict) or not isinstance(context, dict):
        raise RequestError(
            HTTPStatus.BAD_REQUEST, "'inputs' and 'context' must be objects"
        )
    entry_point = data.get("entry_point") or "execute"
    if not isinstance(entry_point, str) or not entry_point.isidentifier():
        raise RequestError(
            HTTPStatus.BAD_REQUEST, "'entry_point' must be an identifier"
        )
    timeout = data.get("timeout", 30)
    if not isinstance(timeout, int) or isinstance(timeout, bool) or timeout < 1:
        raise RequestError(
            HTTPStatus.BAD_REQUEST, "'timeout' must be a positive integer"
        )
    network = data.get("network", False)
    if not isinstance(network, bool):
        raise RequestError(HTTPStatus.BAD_REQUEST, "'network' must be true or false")
    try:
        allowed_hosts = normalize_allowed_hosts(data.get("allowed_hosts", []))
    except ValueError as e:
        raise RequestError(HTTPStatus.BAD_REQUEST, str(e))
    if network and not allowed_hosts:
        raise RequestError(
            HTTPStatus.BAD_REQUEST,
            "'allowed_hosts' must list at least one host when 'network' is true",
        )
    call_id = data.get("call_id")
    if call_id is None:
        call_id = new_call_id()
    elif not isinstance(call_id, str) or not CALL_ID_RE.fullmatch(call_id):
        raise RequestError(
            HTTPStatus.BAD_REQUEST, "'call_id' must be 32 lowercase hex characters"
        )
    return {
        "call_id": call_id,
        "code": code,
        "inputs": inputs,
        "context": context,
        "entry_point": entry_point,
        "timeout": timeout,
        "network": network,
        "allowed_hosts": allowed_hosts,
    }


def make_handler(
    token: str | None, cfg: SandboxConfig, slots: threading.Semaphore, runner=run_tool
):
    expected = f"Bearer {token}".encode() if token else None

    class Handler(BaseHTTPRequestHandler):
        server_version = "tool-runner"
        sys_version = ""

        def log_message(self, fmt, *args):  # route access logs through logging
            logger.info("%s %s", self.address_string(), fmt % args)

        def _send(self, status: HTTPStatus, body: dict[str, Any]) -> None:
            data = json.dumps(body, default=str).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            if self.path == "/health":
                self._send(HTTPStatus.OK, {"status": "ok"})
            else:
                self._send(HTTPStatus.NOT_FOUND, {"error": "Not found"})

        def do_POST(self):
            if self.path != "/run":
                self._send(HTTPStatus.NOT_FOUND, {"error": "Not found"})
                return
            if expected is None:
                self._send(
                    HTTPStatus.SERVICE_UNAVAILABLE,
                    {"error": "Runner has no TOOL_RUNNER_TOKEN"},
                )
                return
            given = (self.headers.get("Authorization") or "").encode()
            if not hmac.compare_digest(given, expected):
                self._send(HTTPStatus.UNAUTHORIZED, {"error": "Unauthorized"})
                return
            try:
                length = int(self.headers.get("Content-Length") or 0)
                if length <= 0 or length > MAX_BODY_BYTES:
                    raise RequestError(
                        HTTPStatus.REQUEST_ENTITY_TOO_LARGE, "Body too large or empty"
                    )
                req = parse_run_request(self.rfile.read(length))
            except RequestError as e:
                self._send(e.status, {"error": str(e)})
                return
            except ValueError:
                self._send(HTTPStatus.BAD_REQUEST, {"error": "Bad Content-Length"})
                return

            if not slots.acquire(timeout=30):
                self._send(HTTPStatus.SERVICE_UNAVAILABLE, {"error": "Runner is busy"})
                return
            started = time.monotonic()
            egress: list[dict[str, Any]] = []
            try:
                run = runner(cfg, **req)
                if not isinstance(run, ToolRun):
                    run = ToolRun(run)
                egress = run.egress
                body = {"status": "success", "result": run.result,
                        "exit_reason": EXIT_SUCCESS}  # fmt: skip
            except SandboxError as e:
                egress = e.egress
                body = {"status": "error", "error": str(e), "exit_reason": e.reason}
            except Exception:
                logger.exception("Tool run failed")
                body = {"status": "error", "error": "Internal runner error",
                        "exit_reason": "runner_error"}  # fmt: skip
            finally:
                slots.release()
            body.update(
                call_id=req["call_id"],
                duration_ms=int((time.monotonic() - started) * 1000),
                code_sha256=hashlib.sha256(req["code"].strip().encode()).hexdigest(),
                egress=egress,
            )
            blocked = [e for e in egress if not e.get("allowed")]
            # The runner's own audit line, independent of the backend's record.
            logger.info(
                "run call=%s code_sha256=%s status=%s exit_reason=%s network=%s "
                "allowed_hosts=%s egress=%d blocked=%s duration_ms=%d",
                body["call_id"], body["code_sha256"][:16], body["status"],
                body["exit_reason"], req["network"], ",".join(req["allowed_hosts"]),
                len(egress),
                ",".join(f"{e['host']}:{e['port']}" for e in blocked) or "-",
                body["duration_ms"],
            )  # fmt: skip
            self._send(HTTPStatus.OK, body)

    return Handler


def warm_pool_from_env(cfg: SandboxConfig, env: dict[str, str] | None = None) -> WarmPool:
    """TOOL_SANDBOX_WARM_POOL ready containers without network, and
    TOOL_SANDBOX_WARM_POOL_NETWORK (default: the same) for tools with network
    access. 0 turns the pool off."""
    env = os.environ if env is None else env
    size = int(env.get("TOOL_SANDBOX_WARM_POOL", "0") or 0)
    network_size = int(env.get("TOOL_SANDBOX_WARM_POOL_NETWORK", str(size)) or 0)
    max_age = float(env.get("TOOL_SANDBOX_WARM_MAX_AGE", "600") or 600)
    if not (0 <= size <= 32 and 0 <= network_size <= 32 and max_age >= 10):
        raise ValueError(
            "TOOL_SANDBOX_WARM_POOL(_NETWORK) must be 0-32 and "
            "TOOL_SANDBOX_WARM_MAX_AGE at least 10"
        )
    return WarmPool(cfg, size, network_size, max_age=max_age)


def _kill_leftover_warm_containers(cfg: SandboxConfig) -> None:
    """Warm containers a previous runner started (normally they exit when
    their stdin closes)."""
    found = subprocess.run(
        [cfg.docker_bin, "ps", "-q", "--filter", "label=tool-runner-pool=warm"],
        capture_output=True, text=True, timeout=30, check=False,
    )  # fmt: skip
    ids = found.stdout.split()
    if ids:
        subprocess.run([cfg.docker_bin, "kill", *ids], capture_output=True,
                       timeout=30, check=False)  # fmt: skip


def main() -> None:
    logging.basicConfig(
        level=os.getenv("LOG_LEVEL", "INFO"),
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )
    token: str | None = os.getenv("TOOL_RUNNER_TOKEN", "")
    if len(token) < MIN_TOKEN_LENGTH:
        # Stay up (so Compose does not restart-loop) but refuse every call.
        logger.error(
            "TOOL_RUNNER_TOKEN is missing or shorter than %d characters; refusing all tool calls",
            MIN_TOKEN_LENGTH,
        )
        token = None
    cfg = SandboxConfig.from_env()
    # Event files a previous runner left behind (it stopped mid-call).
    egress_events.sweep(cfg.events_dir, max_age=0)
    pool = warm_pool_from_env(cfg)
    runner = run_tool
    if pool.enabled:
        _kill_leftover_warm_containers(cfg)
        pool.start()
        runner = functools.partial(run_tool, pool=pool)
    slots = threading.Semaphore(int(os.getenv("TOOL_RUNNER_MAX_CONCURRENCY", "4")))
    port = int(os.getenv("TOOL_RUNNER_PORT", "8080"))
    server = ThreadingHTTPServer(
        ("0.0.0.0", port), make_handler(token, cfg, slots, runner)
    )
    logger.info(
        "tool-runner listening on :%d image=%s runtime=%s warm_pool=%s",
        port, cfg.image, cfg.runtime or "default",
        f"{pool.sizes[False]}+{pool.sizes[True]}" if pool.enabled else "off",
    )  # fmt: skip
    server.serve_forever()


if __name__ == "__main__":
    main()
