"""SSRF guard for user-supplied URLs (knowledge-base websites, MCP servers)."""

import ipaddress
import socket

import pytest
from aiohttp import web

from shared.core.outbound import (
    OutboundURLRejected,
    check_addresses,
    is_public_address,
    safe_client_session,
    validate_outbound_url,
)
from shared.services.rag_service import RAGService


def _fake_resolver(*addresses):
    async def resolve(host, port, type=0):
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (a, port)) for a in addresses]
    return resolve


@pytest.mark.parametrize("ip", [
    "127.0.0.1", "10.1.2.3", "172.16.0.1", "192.168.1.1", "169.254.169.254",
    "100.64.0.1", "0.0.0.0", "::1", "fd00::1", "fe80::1", "::ffff:127.0.0.1",
    "2002:7f00:1::", "224.0.0.1",
])
def test_non_public_addresses(ip):
    assert not is_public_address(ipaddress.ip_address(ip))


def test_public_address():
    assert is_public_address(ipaddress.ip_address("93.184.216.34"))


@pytest.mark.asyncio
@pytest.mark.parametrize("url", [
    "http://127.0.0.1/", "http://169.254.169.254/latest/meta-data/",
    "http://[::1]:8000/", "http://10.0.0.5/", "file:///etc/passwd",
    "gopher://example.com/", "http://user:pw@example.com/", "",
])
async def test_rejected_urls(url):
    with pytest.raises(OutboundURLRejected):
        await validate_outbound_url(url, resolver=_fake_resolver("93.184.216.34"))


@pytest.mark.asyncio
async def test_hostname_resolving_to_private_address_rejected():
    with pytest.raises(OutboundURLRejected):
        await validate_outbound_url("https://internal.example.com/", resolver=_fake_resolver("93.184.216.34", "10.0.0.1"))


@pytest.mark.asyncio
async def test_public_hostname_accepted():
    url = "https://example.com/page"
    assert await validate_outbound_url(url, resolver=_fake_resolver("93.184.216.34")) == url


@pytest.mark.asyncio
async def test_bundled_mcp_bridge_allowed_by_default(monkeypatch):
    monkeypatch.delenv("OUTBOUND_ALLOWED_PRIVATE_HOSTS", raising=False)
    await validate_outbound_url("ws://ai-agent-framework-mcp-bridge:8000/mcp/x", resolver=_fake_resolver("172.18.0.5"))


@pytest.mark.asyncio
async def test_operator_allow_list(monkeypatch):
    monkeypatch.setenv("OUTBOUND_ALLOWED_PRIVATE_HOSTS", "intranet.local,10.20.0.0/16")
    await validate_outbound_url("http://intranet.local/", resolver=_fake_resolver("192.168.0.9"))
    await validate_outbound_url("http://10.20.3.4/")
    with pytest.raises(OutboundURLRejected):
        await validate_outbound_url("http://10.21.0.1/")


def test_check_addresses_strips_scope():
    with pytest.raises(OutboundURLRejected):
        check_addresses("h", ["fe80::1%eth0"])


@pytest.fixture
async def local_site():
    async def page(request):
        return web.Response(text="<html><body>hello <script>x</script></body></html>", content_type="text/html")

    async def redirect(request):
        raise web.HTTPFound(f"http://127.0.0.1:{request.url.port}/page")

    app = web.Application()
    app.router.add_get("/page", page)
    app.router.add_get("/redirect", redirect)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", 0)
    await site.start()
    port = site._server.sockets[0].getsockname()[1]
    yield port
    await runner.cleanup()


@pytest.mark.asyncio
async def test_safe_session_refuses_private_address_at_connect(local_site, monkeypatch):
    monkeypatch.setenv("OUTBOUND_ALLOWED_PRIVATE_HOSTS", "")
    async with safe_client_session() as session:
        with pytest.raises(OutboundURLRejected):
            await session.get(f"http://localhost:{local_site}/page")


@pytest.mark.asyncio
async def test_rag_scrape_follows_trusted_host_but_not_redirect_to_private(local_site, monkeypatch):
    monkeypatch.setenv("OUTBOUND_ALLOWED_PRIVATE_HOSTS", "localhost")
    rag = RAGService.__new__(RAGService)
    assert await rag._scrape_website(f"http://localhost:{local_site}/page") == "hello"
    with pytest.raises(OutboundURLRejected):
        await rag._scrape_website(f"http://localhost:{local_site}/redirect")


@pytest.mark.asyncio
async def test_rag_scrape_refuses_metadata_address():
    rag = RAGService.__new__(RAGService)
    with pytest.raises(OutboundURLRejected):
        await rag._scrape_website("http://169.254.169.254/latest/meta-data/")
