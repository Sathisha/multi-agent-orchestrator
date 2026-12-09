"""Egress policy shared by the tool runner and the egress proxy.

A tool call with network access gets proxy credentials that carry its
allow-list, signed by the runner:

    username = "v1." + base64url(json({"h": [patterns], "exp": unix_time, "c": call_id}))
    password = hex(HMAC-SHA256(key, username))

The proxy checks the signature and expiry, so it needs no state and no channel
back to the runner. A tool can read its own credentials but cannot widen them
without the key. Standard library only.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import ipaddress
import json
import re
import time
from dataclasses import dataclass

TOKEN_PREFIX = "v1."
# A tool call id: 32 lowercase hex characters (uuid4().hex).
CALL_ID_RE = re.compile(r"[0-9a-f]{32}")
MAX_HOSTS = 50
ANY_PUBLIC_HOST = "*"
DEFAULT_PORTS = frozenset({80, 443})

_LABEL = r"(?!-)[a-z0-9-]{1,63}(?<!-)"
_HOST_RE = re.compile(rf"^(\*\.)?{_LABEL}(\.{_LABEL})*$")

# Ranges that is_global does not already exclude but that must never be
# reachable from a tool: cloud metadata services and NAT64 prefixes, which can
# wrap a private IPv4 address.
_ALWAYS_BLOCKED = tuple(
    ipaddress.ip_network(n)
    for n in (
        "169.254.0.0/16",
        "100.64.0.0/10",
        "64:ff9b::/96",
        "64:ff9b:1::/48",
        "fd00:ec2::/32",
    )
)


class EgressDenied(Exception):
    """The destination is not allowed for this call."""


@dataclass(frozen=True)
class HostRule:
    pattern: str  # "*", "example.com", "*.example.com" or an IP literal
    port: int | None  # None means 80 and 443

    def matches(self, host: str, port: int) -> bool:
        if self.port is None:
            if port not in DEFAULT_PORTS:
                return False
        elif port != self.port:
            return False
        if self.pattern == ANY_PUBLIC_HOST:
            return True
        if self.pattern.startswith("*."):
            return host.endswith(self.pattern[1:])
        return host == self.pattern


def normalize_host_pattern(value: str) -> str:
    """Validate one allow-list entry and return it in canonical form.

    Accepts ``*`` (any public host), ``example.com``, ``*.example.com`` (any
    subdomain, not the bare domain), a public IP literal, each optionally with
    ``:port``. Without a port, 80 and 443 are allowed.
    """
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
        if not is_public_address(addr):
            raise ValueError(f"{value!r} is not a public address")
        host = f"[{addr}]" if addr.version == 6 else str(addr)
    elif not _HOST_RE.match(host) or "." not in host.lstrip("*."):
        raise ValueError(f"{value!r} is not a host name such as api.example.com")
    return host if port is None else f"{host}:{port}"


def _split_port(raw: str) -> tuple[str, int | None]:
    if raw.startswith("["):  # [v6]:port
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
    return raw, None  # a name, or a bare IPv6 literal


def _port(text: str, raw: str) -> int:
    if not text.isdigit() or not 0 < int(text) < 65536:
        raise ValueError(f"{raw!r} has an invalid port")
    return int(text)


def normalize_allowed_hosts(values) -> list[str]:
    if not isinstance(values, list):
        raise ValueError("allowed_hosts must be a list of host names")
    if len(values) > MAX_HOSTS:
        raise ValueError(f"At most {MAX_HOSTS} allowed hosts")
    out: list[str] = []
    for v in values:
        n = normalize_host_pattern(v)
        if n not in out:
            out.append(n)
    return out


def parse_rules(patterns: list[str]) -> list[HostRule]:
    rules = []
    for p in patterns:
        if p == ANY_PUBLIC_HOST:
            rules.append(HostRule(p, None))
            continue
        host, port = _split_port(p)
        rules.append(HostRule(host.strip("[]"), port))
    return rules


def host_allowed(rules: list[HostRule], host: str, port: int) -> bool:
    host = host.lower().rstrip(".").strip("[]")
    return any(r.matches(host, port) for r in rules)


def is_public_address(addr: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    if isinstance(addr, ipaddress.IPv6Address):
        mapped = addr.ipv4_mapped or addr.sixtofour
        if mapped is not None:
            return is_public_address(mapped)
        if addr.teredo is not None:
            return False
    if not addr.is_global or addr.is_multicast:
        return False
    return not any(addr in net for net in _ALWAYS_BLOCKED)


# --- signed credentials -----------------------------------------------------


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def _unb64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def _sign(key: bytes, username: str) -> str:
    return hmac.new(key, username.encode(), hashlib.sha256).hexdigest()


def mint_credentials(
    key: bytes,
    patterns: list[str],
    ttl_seconds: int,
    now: float | None = None,
    call_id: str | None = None,
) -> tuple[str, str]:
    """Proxy username and password that allow `patterns` for `ttl_seconds`.

    ``call_id`` ties the proxy's egress events to one tool call (audit log).
    """
    now = time.time() if now is None else now
    claims: dict = {"h": patterns, "exp": int(now + ttl_seconds)}
    if call_id is not None:
        claims["c"] = call_id
    body = json.dumps(claims, separators=(",", ":"))
    username = TOKEN_PREFIX + _b64(body.encode())
    return username, _sign(key, username)


def verify_credentials(
    key: bytes, username: str, password: str, now: float | None = None
) -> list[HostRule]:
    """The allow-list carried by valid credentials; raises EgressDenied."""
    return verify_grant(key, username, password, now).rules


@dataclass(frozen=True)
class Grant:
    """What valid proxy credentials allow, and for which tool call."""

    rules: list[HostRule]
    call_id: str | None


def verify_grant(
    key: bytes, username: str, password: str, now: float | None = None
) -> Grant:
    """The allow-list and call id carried by valid credentials; raises EgressDenied."""
    if not username.startswith(TOKEN_PREFIX):
        raise EgressDenied("bad credentials")
    if not hmac.compare_digest(_sign(key, username), password):
        raise EgressDenied("bad credentials")
    try:
        body = json.loads(_unb64(username[len(TOKEN_PREFIX) :]))
        patterns = body["h"]
        exp = int(body["exp"])
        call_id = body.get("c")
    except (ValueError, KeyError, TypeError, AttributeError):
        raise EgressDenied("bad credentials")
    if (time.time() if now is None else now) > exp:
        raise EgressDenied("credentials expired")
    if call_id is not None and not (isinstance(call_id, str) and CALL_ID_RE.fullmatch(call_id)):
        raise EgressDenied("bad credentials")
    return Grant(parse_rules(patterns), call_id)
