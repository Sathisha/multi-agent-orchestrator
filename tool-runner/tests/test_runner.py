"""Unit tests for the tool runner. Standard library + pytest; no Docker needed."""

import json
import threading
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer

import pytest

from runner.sandbox import SandboxConfig, SandboxError, build_run_command
from runner.server import RequestError, make_handler, parse_run_request

TOKEN = "x" * 40


class TestRunCommand:
    def _flags(self, **kw):
        cfg = SandboxConfig(**kw)
        return cfg, build_run_command(cfg, "tool-abc", network=False)

    def test_hardening_flags(self):
        _, cmd = self._flags()
        joined = " ".join(cmd)
        for flag in (
            "--rm",
            "--read-only",
            "--cap-drop ALL",
            "--security-opt no-new-privileges",
            "--pids-limit 64",
            "--memory 256m",
            "--memory-swap 256m",
            "--user 65534:65534",
            "--network none",
            "--log-driver none",
        ):
            assert flag in joined
        assert "--privileged" not in cmd
        assert "-v" not in cmd and "--volume" not in cmd and "--mount" not in cmd
        assert cmd[-3:] == ["python", "-I", "/opt/tool-harness/harness.py"]

    def test_network_uses_egress_network_only_when_asked(self):
        cfg = SandboxConfig(egress_network="tool-egress")
        cmd = build_run_command(cfg, "tool-abc", network=True)
        assert cmd[cmd.index("--network") + 1] == "tool-egress"

    def test_gvisor_runtime(self):
        _, cmd = self._flags(runtime="runsc")
        assert cmd[cmd.index("--runtime") + 1] == "runsc"
        _, cmd = self._flags()
        assert "--runtime" not in cmd

    def test_no_secrets_passed(self):
        _, cmd = self._flags()
        envs = [cmd[i + 1] for i, v in enumerate(cmd) if v == "--env"]
        assert sorted(e.split("=")[0] for e in envs) == [
            "HOME",
            "PYTHONDONTWRITEBYTECODE",
        ]

    @pytest.mark.parametrize(
        "env",
        [
            {"TOOL_SANDBOX_MEMORY": "lots"},
            {"TOOL_SANDBOX_RUNTIME": "runsc --privileged"},
            {"TOOL_SANDBOX_EGRESS_NETWORK": "host;rm"},
            {"TOOL_SANDBOX_PIDS_LIMIT": "1"},
        ],
    )
    def test_bad_config_is_rejected(self, env):
        with pytest.raises(ValueError):
            SandboxConfig.from_env(env)

    def test_config_from_env(self):
        cfg = SandboxConfig.from_env(
            {"TOOL_SANDBOX_RUNTIME": "runsc", "TOOL_SANDBOX_MEMORY": "128m"}
        )
        assert cfg.runtime == "runsc" and cfg.memory == "128m"


class TestParseRequest:
    def test_valid(self):
        req = parse_run_request(
            json.dumps({"code": "x=1", "inputs": {"a": 1}}).encode()
        )
        assert req == {
            "code": "x=1",
            "inputs": {"a": 1},
            "context": {},
            "entry_point": "execute",
            "timeout": 30,
            "network": False,
            "allowed_hosts": [],
        }

    @pytest.mark.parametrize(
        "body",
        [
            b"not json",
            b"[]",
            b'{"code": ""}',
            b'{"code": "x", "inputs": []}',
            b'{"code": "x", "entry_point": "os.system"}',
            b'{"code": "x", "timeout": "10"}',
            b'{"code": "x", "timeout": true}',
            b'{"code": "x", "network": "yes"}',
            b'{"code": "x", "network": true}',
            b'{"code": "x", "network": true, "allowed_hosts": []}',
            b'{"code": "x", "network": true, "allowed_hosts": ["localhost"]}',
            b'{"code": "x", "network": true, "allowed_hosts": "a.com"}',
        ],
    )
    def test_invalid(self, body):
        with pytest.raises(RequestError):
            parse_run_request(body)


@pytest.fixture
def server():
    calls = []

    def fake_runner(cfg, **req):
        calls.append(req)
        if req["code"] == "fail":
            raise SandboxError("ValueError: boom")
        if req["code"] == "crash":
            raise RuntimeError("secret internals")
        return {"ok": True}

    handler = make_handler(TOKEN, SandboxConfig(), threading.Semaphore(2), fake_runner)
    srv = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    thread = threading.Thread(target=srv.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{srv.server_address[1]}", calls
    srv.shutdown()


def _post(url, body, token=TOKEN):
    req = urllib.request.Request(
        url + "/run",
        data=json.dumps(body).encode(),
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {token}",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=5) as resp:
            return resp.status, json.loads(resp.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


class TestServer:
    def test_health_needs_no_token(self, server):
        url, _ = server
        with urllib.request.urlopen(url + "/health", timeout=5) as resp:
            assert json.loads(resp.read()) == {"status": "ok"}

    def test_wrong_token_is_rejected(self, server):
        url, calls = server
        assert _post(url, {"code": "x"}, token="nope")[0] == 401
        assert calls == []

    def test_success(self, server):
        url, calls = server
        body = {"code": "x", "network": True, "allowed_hosts": ["API.example.com"]}
        assert _post(url, body) == (
            200,
            {"status": "success", "result": {"ok": True}},
        )
        assert calls[0]["network"] is True
        assert calls[0]["allowed_hosts"] == ["api.example.com"]

    def test_tool_error(self, server):
        url, _ = server
        assert _post(url, {"code": "fail"}) == (
            200,
            {"status": "error", "error": "ValueError: boom"},
        )

    def test_internal_error_is_not_leaked(self, server):
        url, _ = server
        status, body = _post(url, {"code": "crash"})
        assert status == 200 and body == {
            "status": "error",
            "error": "Internal runner error",
        }

    def test_bad_request(self, server):
        url, _ = server
        assert _post(url, {"code": ""})[0] == 400
