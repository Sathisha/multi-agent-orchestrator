"""Unit tests for the egress allow-list and proxy. No Docker or internet needed."""

import base64
import ipaddress
import socket
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from runner import egress
from runner.egress import (
    EgressDenied,
    host_allowed,
    is_public_address,
    mint_credentials,
    normalize_allowed_hosts,
    normalize_host_pattern,
    parse_rules,
    verify_credentials,
)
from runner.egress_proxy import EgressProxyServer, ProxyError, resolve_public
from runner.sandbox import SandboxConfig, SandboxError, build_run_command, run_tool

KEY = b"k" * 40


class TestPatterns:
    @pytest.mark.parametrize(
        "raw,expected",
        [
            ("API.Example.com.", "api.example.com"),
            ("*.example.com", "*.example.com"),
            ("example.com:8443", "example.com:8443"),
            ("*", "*"),
            ("8.8.8.8", "8.8.8.8"),
            ("[2606:4700::1111]:443", "[2606:4700::1111]:443"),
            ("2606:4700::1111", "[2606:4700::1111]"),
        ],
    )
    def test_valid(self, raw, expected):
        assert normalize_host_pattern(raw) == expected

    @pytest.mark.parametrize(
        "raw",
        [
            "localhost",
            "postgres",
            "127.0.0.1",
            "10.0.0.5",
            "169.254.169.254",
            "[::1]",
            "*.com:99999",
            "http://example.com",
            "exa mple.com",
            "*example.com",
            "",
            "example.com/path",
        ],
    )
    def test_invalid(self, raw):
        with pytest.raises(ValueError):
            normalize_host_pattern(raw)

    def test_list_limits_and_dedupes(self):
        assert normalize_allowed_hosts(["a.com", "A.com"]) == ["a.com"]
        with pytest.raises(ValueError):
            normalize_allowed_hosts("a.com")
        with pytest.raises(ValueError):
            normalize_allowed_hosts([f"h{i}.com" for i in range(51)])

    def test_matching(self):
        rules = parse_rules(
            ["api.example.com", "*.wiki.org", "x.io:8443", "[2606:4700::1111]"]
        )
        assert host_allowed(rules, "api.example.com", 443)
        assert host_allowed(rules, "API.example.com.", 80)
        assert not host_allowed(rules, "api.example.com", 22)
        assert not host_allowed(rules, "example.com", 443)
        assert not host_allowed(rules, "evilapi.example.com", 443)
        assert host_allowed(rules, "en.wiki.org", 443)
        assert not host_allowed(rules, "wiki.org", 443)
        assert not host_allowed(rules, "en.wiki.org.evil.com", 443)
        assert host_allowed(rules, "x.io", 8443)
        assert not host_allowed(rules, "x.io", 443)
        assert host_allowed(rules, "2606:4700::1111", 443)
        assert host_allowed(parse_rules(["*"]), "anything.net", 443)
        assert not host_allowed(parse_rules(["*"]), "anything.net", 25)


class TestAddresses:
    @pytest.mark.parametrize(
        "ip",
        [
            "127.0.0.1", "10.1.2.3", "172.17.0.1", "192.168.1.1", "169.254.169.254",
            "100.100.100.200", "0.0.0.0", "224.0.0.1", "::1", "fe80::1", "fc00::1",
            "::ffff:10.0.0.1", "64:ff9b::a00:1", "2002:a00:1::", "fd00:ec2::254",
        ],
    )  # fmt: skip
    def test_blocked(self, ip):
        assert not is_public_address(ipaddress.ip_address(ip))

    @pytest.mark.parametrize("ip", ["1.1.1.1", "93.184.216.34", "2606:4700::1111"])
    def test_public(self, ip):
        assert is_public_address(ipaddress.ip_address(ip))

    def _resolver(self, *ips):
        def resolve(host, port, type=None):
            return [
                (
                    socket.AF_INET6 if ":" in ip else socket.AF_INET,
                    type,
                    6,
                    "",
                    (ip, port),
                )
                for ip in ips
            ]

        return resolve

    def test_resolve_refuses_any_private_answer(self):
        with pytest.raises(ProxyError) as e:
            resolve_public("x.com", 443, [], self._resolver("1.1.1.1", "10.0.0.1"))
        assert e.value.status == 403

    def test_resolve_honours_deny_list(self):
        deny = [ipaddress.ip_network("1.1.1.0/24")]
        with pytest.raises(ProxyError):
            resolve_public("x.com", 443, deny, self._resolver("1.1.1.1"))
        assert resolve_public("x.com", 443, [], self._resolver("1.1.1.1"))


class TestCredentials:
    def test_round_trip(self):
        user, pw = mint_credentials(KEY, ["a.com"], 60)
        rules = verify_credentials(KEY, user, pw)
        assert host_allowed(rules, "a.com", 443)

    def test_wrong_key_or_tampered(self):
        user, pw = mint_credentials(KEY, ["a.com"], 60)
        with pytest.raises(EgressDenied):
            verify_credentials(b"z" * 40, user, pw)
        body = (
            base64.urlsafe_b64encode(b'{"h":["*"],"exp":9999999999}')
            .decode()
            .rstrip("=")
        )
        with pytest.raises(EgressDenied):
            verify_credentials(KEY, egress.TOKEN_PREFIX + body, pw)

    def test_expired(self):
        user, pw = mint_credentials(KEY, ["a.com"], 10, now=1000)
        with pytest.raises(EgressDenied, match="expired"):
            verify_credentials(KEY, user, pw, now=1011)

    def test_credentials_are_url_safe(self):
        user, pw = mint_credentials(
            KEY, ["*.example.com:8443", "[2606:4700::1111]"], 60
        )
        assert ":" not in user and "@" not in user and "/" not in user


class TestRunnerSide:
    def test_proxy_env_only_with_network(self):
        cfg = SandboxConfig(egress_key=KEY)
        cmd = build_run_command(cfg, "t", network=False, env={"HTTPS_PROXY": "x"})
        assert "HTTPS_PROXY=x" not in cmd
        cmd = build_run_command(cfg, "t", network=True, env={"HTTPS_PROXY": "x"})
        assert "HTTPS_PROXY=x" in cmd

    def test_network_without_key_is_refused(self, monkeypatch):
        monkeypatch.setattr("subprocess.Popen", None)  # must not start a container
        with pytest.raises(SandboxError, match="TOOL_EGRESS_PROXY_KEY"):
            run_tool(
                SandboxConfig(), "x", {}, {}, network=True, allowed_hosts=["a.com"]
            )

    def test_network_without_hosts_is_refused(self, monkeypatch):
        monkeypatch.setattr("subprocess.Popen", None)
        with pytest.raises(SandboxError, match="no allowed hosts"):
            run_tool(SandboxConfig(egress_key=KEY), "x", {}, {}, network=True)

    def test_config_reads_key(self):
        cfg = SandboxConfig.from_env({"TOOL_EGRESS_PROXY_KEY": "s" * 32})
        assert cfg.egress_key == b"s" * 32
        assert (
            SandboxConfig.from_env({"TOOL_EGRESS_PROXY_KEY": "short"}).egress_key
            is None
        )
        assert "s" * 32 not in repr(cfg)


# --- the proxy, against a local upstream -------------------------------------


class _Upstream(BaseHTTPRequestHandler):
    def do_GET(self):
        body = f"{self.path}|{self.headers.get('Proxy-Authorization')}".encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a):
        pass


@pytest.fixture
def proxy():
    upstream = ThreadingHTTPServer(("127.0.0.1", 0), _Upstream)
    up_port = upstream.server_address[1]

    # Every name resolves to the local upstream; the real resolver's address
    # check is covered by TestAddresses.
    server = EgressProxyServer(("127.0.0.1", 0), KEY)
    server.resolve = lambda host, port: (
        [(socket.AF_INET, ("127.0.0.1", up_port))]
        if host != "private.test"
        else resolve_public(host, port, [], TestAddresses()._resolver("10.0.0.1"))
    )
    for s in (upstream, server):
        threading.Thread(target=s.serve_forever, daemon=True).start()
    yield server.server_address[1]
    for s in (upstream, server):
        s.shutdown()
        s.server_close()


def _request(port, raw: bytes) -> bytes:
    with socket.create_connection(("127.0.0.1", port), timeout=5) as s:
        s.sendall(raw)
        out = b""
        while chunk := s.recv(65536):
            out += chunk
        return out


def _auth(hosts):
    user, pw = mint_credentials(KEY, hosts, 60)
    return base64.b64encode(f"{user}:{pw}".encode()).decode()


class TestProxy:
    def test_plain_http_allowed_and_credentials_not_forwarded(self, proxy):
        out = _request(
            proxy,
            b"GET http://api.example.com/x?q=1 HTTP/1.1\r\nHost: api.example.com\r\n"
            + f"Proxy-Authorization: Basic {_auth(['api.example.com'])}\r\n\r\n".encode(),
        )
        assert out.startswith(b"HTTP/1.0 200") or out.startswith(b"HTTP/1.1 200")
        assert out.endswith(b"/x?q=1|None")

    def test_connect_tunnel(self, proxy):
        with socket.create_connection(("127.0.0.1", proxy), timeout=5) as s:
            s.sendall(
                b"CONNECT api.example.com:443 HTTP/1.1\r\n"
                + f"Proxy-Authorization: Basic {_auth(['api.example.com'])}\r\n\r\n".encode()
            )
            assert s.recv(1024).startswith(b"HTTP/1.1 200")
            s.sendall(b"GET /tunnel HTTP/1.0\r\n\r\n")
            out = b""
            while chunk := s.recv(65536):
                out += chunk
        assert b"/tunnel|None" in out

    def test_host_not_in_list(self, proxy):
        out = _request(
            proxy,
            b"CONNECT other.com:443 HTTP/1.1\r\n"
            + f"Proxy-Authorization: Basic {_auth(['api.example.com'])}\r\n\r\n".encode(),
        )
        assert out.startswith(b"HTTP/1.1 403")

    def test_port_not_allowed(self, proxy):
        out = _request(
            proxy,
            b"CONNECT api.example.com:22 HTTP/1.1\r\n"
            + f"Proxy-Authorization: Basic {_auth(['api.example.com'])}\r\n\r\n".encode(),
        )
        assert out.startswith(b"HTTP/1.1 403")

    def test_private_address_refused_even_for_star(self, proxy):
        out = _request(
            proxy,
            b"CONNECT private.test:443 HTTP/1.1\r\n"
            + f"Proxy-Authorization: Basic {_auth(['*'])}\r\n\r\n".encode(),
        )
        assert out.startswith(b"HTTP/1.1 403")

    def test_missing_or_forged_credentials(self, proxy):
        out = _request(proxy, b"CONNECT api.example.com:443 HTTP/1.1\r\n\r\n")
        assert out.startswith(b"HTTP/1.1 407")
        forged = base64.b64encode(b"v1.e30:deadbeef").decode()
        out = _request(
            proxy,
            b"CONNECT api.example.com:443 HTTP/1.1\r\n"
            + f"Proxy-Authorization: Basic {forged}\r\n\r\n".encode(),
        )
        assert out.startswith(b"HTTP/1.1 407")

    def test_https_url_without_connect_refused(self, proxy):
        out = _request(
            proxy,
            b"GET https://api.example.com/ HTTP/1.1\r\n"
            + f"Proxy-Authorization: Basic {_auth(['*'])}\r\n\r\n".encode(),
        )
        assert out.startswith(b"HTTP/1.1 400")

    def test_no_key_refuses_everything(self):
        server = EgressProxyServer(("127.0.0.1", 0), None)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            out = _request(
                server.server_address[1],
                b"CONNECT a.com:443 HTTP/1.1\r\n"
                + f"Proxy-Authorization: Basic {_auth(['*'])}\r\n\r\n".encode(),
            )
            assert out.startswith(b"HTTP/1.1 503")
        finally:
            server.shutdown()
            server.server_close()
