"""Filtering forward proxy for sandboxed tool calls. Standard library only.

Sandbox containers with network access sit on an internal Docker network whose
only way out is this proxy. Each call carries signed credentials (see
``egress.py``) listing the hosts it may reach. The proxy:

* checks the credentials and their expiry;
* checks the requested host and port against the call's allow-list;
* resolves the name itself and refuses if any address is private, loopback,
  link-local (including cloud metadata), CGNAT, multicast or listed in
  ``TOOL_EGRESS_DENY_CIDRS``, then connects to the vetted address, so DNS
  rebinding cannot swap in another one;
* tunnels HTTPS (``CONNECT``) and forwards plain HTTP.

Every refusal is logged with the host and the reason.
"""

from __future__ import annotations

import base64
import ipaddress
import logging
import os
import select
import socket
import socketserver
import threading
from urllib.parse import urlsplit

from . import egress_events
from .egress import (
    EgressDenied,
    host_allowed,
    is_public_address,
    verify_grant,
)

logger = logging.getLogger("tool_runner.egress_proxy")

MIN_KEY_LENGTH = 32
MAX_HEAD_BYTES = 32_768
HEAD_TIMEOUT = 10
CONNECT_TIMEOUT = 10
IDLE_TIMEOUT = 120
_HOP_HEADERS = {
    "proxy-authorization",
    "proxy-connection",
    "connection",
    "keep-alive",
}


class ProxyError(Exception):
    def __init__(self, status: int, reason: str, log_reason: str | None = None):
        super().__init__(reason)
        self.status = status
        self.reason = reason
        self.log_reason = log_reason or reason


def parse_deny_cidrs(text: str) -> list:
    return [ipaddress.ip_network(c.strip()) for c in text.split(",") if c.strip()]


def resolve_public(host: str, port: int, deny: list, resolver=socket.getaddrinfo):
    """Addresses for host, or ProxyError if any of them must not be reached."""
    try:
        infos = resolver(host, port, type=socket.SOCK_STREAM)
    except (socket.gaierror, UnicodeError):
        raise ProxyError(502, "Host not found", "dns failure")
    addrs = []
    for family, _, _, _, sockaddr in infos:
        ip = ipaddress.ip_address(sockaddr[0].split("%")[0])
        if not is_public_address(ip) or any(ip in n for n in deny):
            raise ProxyError(403, "Destination not allowed", f"non-public address {ip}")
        if (family, sockaddr) not in addrs:
            addrs.append((family, sockaddr))
    if not addrs:
        raise ProxyError(502, "Host not found", "no addresses")
    return addrs


def _split_host_port(authority: str, default_port: int) -> tuple[str, int]:
    parsed = urlsplit(f"//{authority}")
    try:
        port = parsed.port or default_port
    except ValueError:
        raise ProxyError(400, "Bad port")
    if not parsed.hostname:
        raise ProxyError(400, "Bad host")
    return parsed.hostname, port


def _credentials(headers: dict[str, str]) -> tuple[str, str]:
    value = headers.get("proxy-authorization", "")
    scheme, _, b64 = value.partition(" ")
    if scheme.lower() != "basic" or not b64:
        raise ProxyError(407, "Proxy authentication required", "no credentials")
    try:
        user, _, password = base64.b64decode(b64.strip()).decode().partition(":")
    except (ValueError, UnicodeDecodeError):
        raise ProxyError(407, "Proxy authentication required", "bad credentials")
    return user, password


class ProxyHandler(socketserver.BaseRequestHandler):
    server: EgressProxyServer

    def handle(self) -> None:
        if not self.server.slots.acquire(blocking=False):
            self._reply(503, "Proxy busy")
            return
        try:
            self._handle()
        finally:
            self.server.slots.release()

    def _handle(self) -> None:
        client = self.request
        client.settimeout(HEAD_TIMEOUT)
        call_id = None
        # Only host and port are logged or recorded, never a URL path or query
        # (a tool's secrets can be in either).
        host, port = "?", None
        try:
            head, rest = self._read_head(client)
            method, target, version, headers, raw_headers = self._parse(head)
            grant = self._authorize(headers)
            rules, call_id = grant.rules, grant.call_id
            if method == "CONNECT":
                host, port = _split_host_port(target, 443)
            else:
                url = urlsplit(target)
                if url.scheme != "http" or not url.hostname:
                    raise ProxyError(400, "Only absolute http:// URLs or CONNECT")
                host, port = _split_host_port(url.netloc.rpartition("@")[2], 80)
            if not host_allowed(rules, host, port):
                raise ProxyError(
                    403, "Destination not allowed", "not in the tool's allowed hosts"
                )
            upstream = self._connect(host, port)
        except ProxyError as e:
            logger.warning(
                "egress denied call=%s host=%s port=%s status=%d reason=%s",
                call_id or "-", host[:255], port or "-", e.status, e.log_reason,
            )  # fmt: skip
            # Only calls with valid credentials have an id to file it under.
            egress_events.record(
                self.server.events_dir, call_id, host, port, False, e.log_reason
            )
            self._reply(e.status, e.reason)
            return
        except (OSError, ValueError) as e:
            logger.info("egress client error host=%s error=%s", host[:255], e)
            return

        logger.info(
            "egress allowed call=%s host=%s port=%d method=%s",
            call_id or "-", host, port, method,
        )  # fmt: skip
        egress_events.record(self.server.events_dir, call_id, host, port, True)
        with upstream:
            if method == "CONNECT":
                client.sendall(b"HTTP/1.1 200 Connection established\r\n\r\n")
            else:
                path = url.path or "/"
                if url.query:
                    path += "?" + url.query
                lines = [f"{method} {path} {version}"]
                lines += [
                    f"{k}: {v}" for k, v in raw_headers if k.lower() not in _HOP_HEADERS
                ]
                lines.append("Connection: close")
                upstream.sendall(("\r\n".join(lines) + "\r\n\r\n").encode("latin-1"))
            if rest:
                upstream.sendall(rest)
            self._splice(client, upstream)

    def _read_head(self, sock) -> tuple[bytes, bytes]:
        buf = b""
        while b"\r\n\r\n" not in buf:
            if len(buf) > MAX_HEAD_BYTES:
                raise ProxyError(431, "Request header too large")
            chunk = sock.recv(8192)
            if not chunk:
                raise OSError("client closed")
            buf += chunk
        head, _, rest = buf.partition(b"\r\n\r\n")
        return head, rest

    def _parse(self, head: bytes):
        try:
            lines = head.decode("latin-1").split("\r\n")
            method, target, version = lines[0].split(" ")
        except ValueError:
            raise ProxyError(400, "Bad request")
        if not version.startswith("HTTP/1."):
            raise ProxyError(400, "Bad request")
        headers: dict[str, str] = {}
        raw: list[tuple[str, str]] = []
        for line in lines[1:]:
            name, sep, value = line.partition(":")
            if not sep or not name or name != name.strip():
                raise ProxyError(400, "Bad header")
            raw.append((name, value.strip()))
            headers[name.lower()] = value.strip()
        return method.upper(), target, version, headers, raw

    def _authorize(self, headers: dict[str, str]):
        if self.server.key is None:
            raise ProxyError(503, "Egress proxy has no key", "proxy not configured")
        user, password = _credentials(headers)
        try:
            return verify_grant(self.server.key, user, password)
        except EgressDenied as e:
            raise ProxyError(407, "Proxy authentication required", str(e))

    def _connect(self, host: str, port: int) -> socket.socket:
        last: OSError | None = None
        for family, sockaddr in self.server.resolve(host, port):
            sock = socket.socket(family, socket.SOCK_STREAM)
            sock.settimeout(CONNECT_TIMEOUT)
            try:
                sock.connect(sockaddr)
                return sock
            except OSError as e:
                sock.close()
                last = e
        raise ProxyError(502, "Could not connect", f"connect failed: {last}")

    def _splice(self, a: socket.socket, b: socket.socket) -> None:
        a.settimeout(None)
        b.settimeout(None)
        peers = {a: b, b: a}
        open_ = [a, b]
        while open_:
            readable, _, _ = select.select(open_, [], [], IDLE_TIMEOUT)
            if not readable:
                return
            for s in readable:
                try:
                    data = s.recv(65536)
                except OSError:
                    data = b""
                if not data:
                    open_.remove(s)
                    try:
                        peers[s].shutdown(socket.SHUT_WR)
                    except OSError:
                        pass
                    continue
                try:
                    peers[s].sendall(data)
                except OSError:
                    return

    def _reply(self, status: int, reason: str) -> None:
        body = (reason + "\n").encode()
        extra = (
            'Proxy-Authenticate: Basic realm="tool-egress"\r\n' if status == 407 else ""
        )
        try:
            self.request.sendall(
                f"HTTP/1.1 {status} {reason}\r\n{extra}Content-Type: text/plain\r\n"
                f"Content-Length: {len(body)}\r\nConnection: close\r\n\r\n".encode()
                + body
            )
        except OSError:
            pass


class EgressProxyServer(socketserver.ThreadingTCPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(
        self,
        address,
        key: bytes | None,
        deny: list | None = None,
        max_connections: int = 256,
        resolver=socket.getaddrinfo,
        events_dir: str | None = None,
    ):
        super().__init__(address, ProxyHandler)
        self.events_dir = events_dir
        self.key = key
        self.deny = deny or []
        self.slots = threading.BoundedSemaphore(max_connections)
        self._resolver = resolver

    def resolve(self, host: str, port: int):
        return resolve_public(host, port, self.deny, self._resolver)


def main() -> None:
    logging.basicConfig(
        level=os.getenv("LOG_LEVEL", "INFO"),
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )
    key_text = os.getenv("TOOL_EGRESS_PROXY_KEY", "")
    key = key_text.encode() if len(key_text) >= MIN_KEY_LENGTH else None
    if key is None:
        logger.error(
            "TOOL_EGRESS_PROXY_KEY is missing or shorter than %d characters; "
            "refusing all traffic",
            MIN_KEY_LENGTH,
        )
    deny = parse_deny_cidrs(os.getenv("TOOL_EGRESS_DENY_CIDRS", ""))
    port = int(os.getenv("TOOL_EGRESS_PROXY_PORT", "3128"))
    server = EgressProxyServer(
        ("0.0.0.0", port),
        key,
        deny,
        int(os.getenv("TOOL_EGRESS_MAX_CONNECTIONS", "256")),
        events_dir=os.getenv("TOOL_EGRESS_EVENTS_DIR") or None,
    )
    logger.info("egress proxy listening on :%d", port)
    server.serve_forever()


if __name__ == "__main__":
    main()
