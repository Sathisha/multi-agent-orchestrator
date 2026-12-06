"""Validation of a tool's ``allowed_hosts`` (its network allow-list).

Mirrors ``tool-runner/runner/egress.py``, which enforces the list; this copy
only gives API callers a clear error up front. Keep the two in step.

Entries: ``*`` (any public host), ``api.example.com``, ``*.example.com`` (any
subdomain, not the bare domain) or a public IP literal, each optionally with
``:port``. Without a port, 80 and 443 are allowed. Private, loopback,
link-local and metadata addresses are never reachable, whatever the list says.
"""

from __future__ import annotations

import ipaddress
import re

MAX_ALLOWED_HOSTS = 50
ANY_PUBLIC_HOST = "*"

_LABEL = r"(?!-)[a-z0-9-]{1,63}(?<!-)"
_HOST_RE = re.compile(rf"^(\*\.)?{_LABEL}(\.{_LABEL})*$")


def _port(text: str, raw: str) -> int:
    if not text.isdigit() or not 0 < int(text) < 65536:
        raise ValueError(f"{raw!r} has an invalid port")
    return int(text)


def _split_port(raw: str) -> tuple[str, int | None]:
    if raw.startswith("["):
        end = raw.find("]")
        if end == -1:
            raise ValueError(f"{raw!r} is not a valid host")
        host, rest = raw[: end + 1], raw[end + 1 :]
        if not rest:
            return host, None
        if not rest.startswith(":"):
            raise ValueError(f"{raw!r} is not a valid host")
        return host, _port(rest[1:], raw)
    if raw.count(":") == 1:
        host, port = raw.split(":")
        return host, _port(port, raw)
    return raw, None


def normalize_host_pattern(value: str) -> str:
    if not isinstance(value, str):
        raise ValueError("Allowed hosts must be strings")
    raw = value.strip().lower().rstrip(".")
    if raw == ANY_PUBLIC_HOST:
        return raw
    host, port = _split_port(raw)
    try:
        addr = ipaddress.ip_address(host.strip("[]"))
    except ValueError:
        addr = None
    if addr is not None:
        if not addr.is_global or addr.is_multicast:
            raise ValueError(f"{value!r} is not a public address")
        host = f"[{addr}]" if addr.version == 6 else str(addr)
    elif not _HOST_RE.match(host) or "." not in host.lstrip("*."):
        raise ValueError(f"{value!r} is not a host name such as api.example.com")
    return host if port is None else f"{host}:{port}"


def normalize_allowed_hosts(values: list[str] | None) -> list[str]:
    values = values or []
    if len(values) > MAX_ALLOWED_HOSTS:
        raise ValueError(f"At most {MAX_ALLOWED_HOSTS} allowed hosts")
    out: list[str] = []
    for v in values:
        n = normalize_host_pattern(v)
        if n not in out:
            out.append(n)
    return out
