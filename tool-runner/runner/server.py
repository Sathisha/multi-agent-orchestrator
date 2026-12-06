"""HTTP API of the tool runner. Standard library only.

POST /run      {"code", "entry_point", "inputs", "context", "timeout", "network",
                "allowed_hosts"}
               -> 200 {"status": "success", "result": ...}
               -> 200 {"status": "error", "error": "..."}  (the tool failed)
GET  /health   -> 200 {"status": "ok"}

Every request except /health needs ``Authorization: Bearer <TOOL_RUNNER_TOKEN>``.
"""

from __future__ import annotations

import hmac
import json
import logging
import os
import threading
import time
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

from .egress import normalize_allowed_hosts
from .sandbox import SandboxConfig, SandboxError, run_tool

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
    return {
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
            try:
                result = runner(cfg, **req)
                body = {"status": "success", "result": result}
            except SandboxError as e:
                body = {"status": "error", "error": str(e)}
            except Exception:
                logger.exception("Tool run failed")
                body = {"status": "error", "error": "Internal runner error"}
            finally:
                slots.release()
            logger.info(
                "run status=%s network=%s allowed_hosts=%s duration_ms=%d",
                body["status"], req["network"], ",".join(req["allowed_hosts"]),
                (time.monotonic() - started) * 1000,
            )  # fmt: skip
            self._send(HTTPStatus.OK, body)

    return Handler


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
    slots = threading.Semaphore(int(os.getenv("TOOL_RUNNER_MAX_CONCURRENCY", "4")))
    port = int(os.getenv("TOOL_RUNNER_PORT", "8080"))
    server = ThreadingHTTPServer(("0.0.0.0", port), make_handler(token, cfg, slots))
    logger.info(
        "tool-runner listening on :%d image=%s runtime=%s",
        port, cfg.image, cfg.runtime or "default",
    )  # fmt: skip
    server.serve_forever()


if __name__ == "__main__":
    main()
