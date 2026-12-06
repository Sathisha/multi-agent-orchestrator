"""
Outbound request guard for URLs that users supply (SSRF protection).

Knowledge-base website sources and MCP server URLs are fetched by the backend
itself, which sits next to Postgres, Redis, Ollama, the tool runner and, in a
cloud VM, the metadata service. A URL such as ``http://169.254.169.254/`` or
``http://postgres:5432`` must not be reachable through them.

Rules (mirroring ``tool-runner/runner/egress.py``, keep the two in step):

* only http, https, ws and wss URLs;
* every address a host name resolves to must be public: private, loopback,
  link-local (cloud metadata), CGNAT, multicast, reserved and NAT64 ranges are
  refused, also when wrapped in IPv4-mapped, 6to4 or Teredo IPv6 addresses;
* ``OUTBOUND_ALLOWED_PRIVATE_HOSTS`` names hosts (or CIDRs) an operator trusts
  anyway, such as the bundled MCP bridge.

``SafeResolver`` applies the address check when aiohttp actually connects, so
redirects and DNS rebinding are covered too. ``validate_outbound_url`` is the
up-front check for clients we can't give a resolver (the MCP SDK and
websockets): it leaves a small DNS-rebinding window, which the resolver closes
where it is used.
"""

from __future__ import annotations

import asyncio
import ipaddress
import os
import socket
from typing import Iterable, List, Optional
from urllib.parse import urlsplit

ALLOWED_SCHEMES = frozenset({"http", "https", "ws", "wss"})

# Hosts that ship with the Compose setup and may be private.
DEFAULT_ALLOWED_PRIVATE_HOSTS = "mcp-bridge,ai-agent-framework-mcp-bridge"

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


class OutboundURLRejected(ValueError):
    """The URL points somewhere the backend must not fetch."""


def is_public_address(addr) -> bool:
    if isinstance(addr, ipaddress.IPv6Address):
        mapped = addr.ipv4_mapped or addr.sixtofour
        if mapped is not None:
            return is_public_address(mapped)
        if addr.teredo is not None:
            return False
    if not addr.is_global or addr.is_multicast:
        return False
    return not any(addr in net for net in _ALWAYS_BLOCKED)


def _allowed_private() -> tuple:
    raw = os.getenv("OUTBOUND_ALLOWED_PRIVATE_HOSTS", DEFAULT_ALLOWED_PRIVATE_HOSTS)
    hosts, nets = set(), []
    for item in (p.strip().lower() for p in raw.split(",")):
        if not item:
            continue
        try:
            nets.append(ipaddress.ip_network(item, strict=False))
        except ValueError:
            hosts.add(item.rstrip("."))
    return hosts, nets


def _host_is_trusted(host: str) -> bool:
    hosts, _ = _allowed_private()
    return host.lower().rstrip(".") in hosts


def _address_allowed(ip) -> bool:
    if is_public_address(ip):
        return True
    _, nets = _allowed_private()
    return any(ip in n for n in nets)


def check_addresses(host: str, addresses: Iterable[str]) -> None:
    """Raise OutboundURLRejected unless every resolved address may be reached."""
    if _host_is_trusted(host):
        return
    for raw in addresses:
        ip = ipaddress.ip_address(str(raw).split("%")[0])
        if not _address_allowed(ip):
            raise OutboundURLRejected(
                f"{host} resolves to {ip}, a private or reserved address. "
                "Add it to OUTBOUND_ALLOWED_PRIVATE_HOSTS if it is trusted."
            )


def parse_outbound_url(url: str):
    if not isinstance(url, str) or not url.strip():
        raise OutboundURLRejected("URL is empty")
    parts = urlsplit(url.strip())
    if parts.scheme.lower() not in ALLOWED_SCHEMES:
        raise OutboundURLRejected(f"URL scheme {parts.scheme or '(none)'!r} is not allowed")
    if not parts.hostname:
        raise OutboundURLRejected("URL has no host")
    if parts.username or parts.password:
        raise OutboundURLRejected("URLs with user:password@ are not allowed")
    return parts


async def validate_outbound_url(url: str, resolver=None) -> str:
    """Check scheme and resolve the host; raise OutboundURLRejected if unsafe."""
    parts = parse_outbound_url(url)
    host = parts.hostname
    if _host_is_trusted(host):
        return url
    try:
        ip = ipaddress.ip_address(host)
        check_addresses(host, [str(ip)])
        return url
    except ValueError as e:
        if isinstance(e, OutboundURLRejected):
            raise
    loop = asyncio.get_running_loop()
    try:
        infos = await (resolver or loop.getaddrinfo)(
            host, parts.port or 443, type=socket.SOCK_STREAM
        )
    except (socket.gaierror, UnicodeError):
        raise OutboundURLRejected(f"Host {host} not found")
    check_addresses(host, [info[4][0] for info in infos])
    return url


try:
    import aiohttp
    from aiohttp.abc import AbstractResolver
    from aiohttp.resolver import DefaultResolver

    class SafeResolver(AbstractResolver):
        """aiohttp resolver that refuses non-public addresses at connect time."""

        def __init__(self, inner: Optional[AbstractResolver] = None):
            self._inner = inner or DefaultResolver()

        async def resolve(self, host: str, port: int = 0, family: int = socket.AF_INET) -> List[dict]:
            results = await self._inner.resolve(host, port, family)
            check_addresses(host, [r["host"] for r in results])
            return results

        async def close(self) -> None:
            await self._inner.close()

    def safe_client_session(**kwargs) -> "aiohttp.ClientSession":
        """An aiohttp ClientSession whose connections only reach allowed addresses."""
        connector = aiohttp.TCPConnector(resolver=SafeResolver(), use_dns_cache=False)
        return aiohttp.ClientSession(connector=connector, **kwargs)

except ImportError:  # pragma: no cover - aiohttp is a backend dependency
    pass
