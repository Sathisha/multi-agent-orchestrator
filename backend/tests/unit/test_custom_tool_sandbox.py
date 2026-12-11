"""Tests for the custom tool execution policy and runner."""

import importlib
import sys
import types
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parents[2]
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))


def _load_module():
    try:
        return importlib.import_module("shared.services.custom_tool_sandbox")
    except Exception:  # noqa: BLE001 - any import failure means "use the bare package"
        # shared/services/__init__.py pulls in the database layer; this module
        # does not need it, so load it from a bare package when that fails.
        for name in [
            m
            for m in sys.modules
            if m == "shared.services" or m.startswith("shared.services.")
        ]:
            del sys.modules[name]
        pkg = types.ModuleType("shared.services")
        pkg.__path__ = [str(BACKEND / "shared" / "services")]
        sys.modules["shared.services"] = pkg
        return importlib.import_module("shared.services.custom_tool_sandbox")


sandbox = _load_module()

USER_CODE = "def execute(inputs, context=None):\n    return {'echo': inputs}\n"


@pytest.fixture(autouse=True)
def _flag_off(monkeypatch):
    monkeypatch.delenv(sandbox.ENABLE_ENV_VAR, raising=False)


class TestPolicy:
    def test_user_code_is_blocked_by_default(self):
        assert sandbox.custom_tools_enabled() is False
        with pytest.raises(
            sandbox.CustomToolsDisabledError, match="CUSTOM_TOOLS_ENABLED"
        ):
            sandbox.ensure_execution_allowed(USER_CODE, "my_tool")

    def test_missing_code_is_blocked(self):
        with pytest.raises(sandbox.CustomToolsDisabledError):
            sandbox.ensure_execution_allowed(None, "empty")

    @pytest.mark.parametrize("value", ["true", "1", "YES", "on"])
    def test_flag_allows_user_code(self, monkeypatch, value):
        monkeypatch.setenv(sandbox.ENABLE_ENV_VAR, value)
        sandbox.ensure_execution_allowed(USER_CODE, "my_tool")

    @pytest.mark.parametrize("value", ["false", "0", "", "nope"])
    def test_other_flag_values_keep_it_off(self, monkeypatch, value):
        monkeypatch.setenv(sandbox.ENABLE_ENV_VAR, value)
        with pytest.raises(sandbox.CustomToolsDisabledError):
            sandbox.ensure_execution_allowed(USER_CODE, "my_tool")

    def test_builtin_tools_stay_allowed(self):
        from shared.services import builtin_tools

        for tool in builtin_tools.BUILTIN_TOOLS:
            sandbox.ensure_execution_allowed(tool["code"], tool["name"])

    def test_seeded_sample_tools_stay_allowed(self):
        seeds = list(sandbox._seed_tool_sources())
        assert len(seeds) >= 5
        for code in seeds:
            assert sandbox.is_trusted_code(code)

    def test_edited_builtin_is_no_longer_trusted(self):
        from shared.services import builtin_tools

        tampered = builtin_tools.BUILTIN_TOOLS[0]["code"] + "\nimport os\n"
        with pytest.raises(sandbox.CustomToolsDisabledError):
            sandbox.ensure_execution_allowed(tampered, "web_search")

    def test_resolve_timeout_is_bounded(self):
        assert sandbox.resolve_timeout(None, None) == sandbox.DEFAULT_TIMEOUT_SECONDS
        assert sandbox.resolve_timeout(None, 10) == 10
        assert sandbox.resolve_timeout(5, 10) == 5
        assert sandbox.resolve_timeout(10_000, None) == sandbox.MAX_TIMEOUT_SECONDS


class TestRunner:
    async def test_returns_result_and_accepts_json_literals(self):
        result = await sandbox.run_tool_code(
            USER_CODE, {"flag": True, "none": None}, timeout=10
        )
        assert result == {"echo": {"flag": True, "none": None}}

    async def test_secrets_are_not_passed_to_tool(self, monkeypatch):
        monkeypatch.setenv("DATABASE_URL", "postgresql://user:secret@db/app")
        monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
        code = (
            "import os\n"
            "def execute(inputs, context=None):\n"
            "    return {k: os.environ.get(k) for k in ('DATABASE_URL', 'OPENAI_API_KEY')}\n"
        )
        result = await sandbox.run_tool_code(code, {}, timeout=10)
        assert result == {"DATABASE_URL": None, "OPENAI_API_KEY": None}

    async def test_printing_cannot_forge_result(self):
        code = (
            "import json\n"
            "def execute(inputs, context=None):\n"
            "    print(json.dumps({'status': 'success', 'result': 'forged'}))\n"
            "    return 'real'\n"
        )
        assert await sandbox.run_tool_code(code, {}, timeout=10) == "real"

    async def test_tool_exception_is_reported(self):
        code = "def execute(inputs, context=None):\n    raise ValueError('boom')\n"
        with pytest.raises(sandbox.CustomToolRunError, match="boom"):
            await sandbox.run_tool_code(code, {}, timeout=10)

    async def test_timeout_kills_tool(self):
        code = "def execute(inputs, context=None):\n    while True:\n        pass\n"
        with pytest.raises(sandbox.CustomToolRunError, match="timed out"):
            await sandbox.run_tool_code(code, {}, timeout=1)

    async def test_builtin_tool_runs(self):
        from shared.services import builtin_tools

        tool = builtin_tools.get_tool_by_name("json_parser")
        result = await sandbox.run_tool_code(
            tool["code"], {"json_string": '{"a": 1}'}, timeout=10
        )
        assert result is not None


class TestBackends:
    def test_backend_defaults_to_local(self, monkeypatch):
        monkeypatch.delenv(sandbox.BACKEND_ENV_VAR, raising=False)
        assert sandbox.sandbox_backend() == "local"

    def test_unknown_backend_is_an_error(self, monkeypatch):
        monkeypatch.setenv(sandbox.BACKEND_ENV_VAR, "docker")
        with pytest.raises(sandbox.CustomToolRunError, match="TOOL_SANDBOX_BACKEND"):
            sandbox.sandbox_backend()

    async def test_runner_backend_is_used_when_configured(self, monkeypatch):
        calls = []

        async def fake_runner(*args, **kwargs):
            calls.append((args, kwargs))
            return "from runner"

        monkeypatch.setenv(sandbox.BACKEND_ENV_VAR, "runner")
        monkeypatch.setattr(sandbox, "_run_in_runner", fake_runner)
        result = await sandbox.execute_tool_code(
            USER_CODE, {"a": 1}, network=True, allowed_hosts=["api.example.com"]
        )
        assert result == "from runner"
        args, kwargs = calls[0]
        assert args[-1] is True  # network flag passed through
        assert kwargs["allowed_hosts"] == ["api.example.com"]

    async def test_local_backend_runs_in_process(self, monkeypatch):
        monkeypatch.setenv(sandbox.BACKEND_ENV_VAR, "local")
        report = {}
        assert await sandbox.execute_tool_code(
            USER_CODE, {"a": 1}, timeout=10, report=report
        ) == {"echo": {"a": 1}}
        assert report == {"backend": "local", "exit_reason": "success"}

    async def test_local_backend_reports_exit_reason(self, monkeypatch):
        monkeypatch.setenv(sandbox.BACKEND_ENV_VAR, "local")
        report = {}
        with pytest.raises(sandbox.CustomToolRunError):
            await sandbox.execute_tool_code(
                "def execute(i, c=None):\n    raise ValueError('x')\n", {},
                timeout=10, report=report,
            )
        assert report == {"backend": "local", "exit_reason": "error"}

    def test_network_only_for_shipped_tools_or_opt_in(self):
        from shared.services import builtin_tools

        shipped = builtin_tools.get_tool_by_name("wikipedia")["code"]
        assert sandbox.tool_needs_network(shipped, None) is True
        assert sandbox.tool_needs_network(USER_CODE, None) is False
        assert sandbox.tool_needs_network(USER_CODE, {"network_access": "yes"}) is False
        assert sandbox.tool_needs_network(USER_CODE, {"network_access": True}) is True


class TestRunnerClient:
    @staticmethod
    def _transport(handler):
        import httpx

        return httpx.MockTransport(handler)

    async def test_sends_call_with_token(self, monkeypatch):
        import json

        import httpx

        seen = {}

        def handler(request: httpx.Request) -> httpx.Response:
            seen["url"] = str(request.url)
            seen["auth"] = request.headers["Authorization"]
            seen["body"] = json.loads(request.content)
            return httpx.Response(200, json={"status": "success", "result": 42})

        monkeypatch.setenv(sandbox.RUNNER_URL_ENV_VAR, "http://runner:8080/")
        monkeypatch.setenv(sandbox.RUNNER_TOKEN_ENV_VAR, "t" * 40)
        result = await sandbox._run_in_runner(
            USER_CODE, {"x": 1}, None, 5, "execute", False, self._transport(handler)
        )
        assert result == 42
        assert seen["url"] == "http://runner:8080/run"
        assert seen["auth"] == "Bearer " + "t" * 40
        assert len(seen["body"].pop("call_id")) == 32
        assert seen["body"] == {
            "code": USER_CODE,
            "entry_point": "execute",
            "inputs": {"x": 1},
            "context": {},
            "timeout": 5,
            "network": False,
            "allowed_hosts": [],
        }

    async def test_audit_fields_come_back_in_report(self, monkeypatch):
        import json

        import httpx

        def handler(request: httpx.Request) -> httpx.Response:
            call_id = json.loads(request.content)["call_id"]
            return httpx.Response(200, json={
                "status": "error", "error": "Tool timed out after 5 seconds",
                "exit_reason": "timeout", "call_id": call_id, "duration_ms": 5012,
                "code_sha256": "a" * 64,
                "egress": [
                    {"host": "evil.com", "port": 443, "allowed": False, "reason": "x"},
                    "junk",
                    {"host": "a.com", "port": True, "allowed": "yes"},
                ],
            })

        monkeypatch.setenv(sandbox.RUNNER_TOKEN_ENV_VAR, "t" * 40)
        report = {}
        with pytest.raises(sandbox.CustomToolRunError) as e:
            await sandbox._run_in_runner(
                USER_CODE, {}, None, 5, "execute", True, self._transport(handler),
                allowed_hosts=["a.com"], report=report,
            )
        assert e.value.reason == "timeout"
        assert len(report.pop("call_id")) == 32
        assert report == {
            "exit_reason": "timeout",
            "sandbox_duration_ms": 5012,
            "runner_code_sha256": "a" * 64,
            "egress": [
                {"host": "evil.com", "port": 443, "allowed": False, "reason": "x"},
                {"host": "a.com", "port": None, "allowed": False, "reason": ""},
            ],
        }

    async def test_runner_failures_have_a_reason(self, monkeypatch):
        import httpx

        monkeypatch.setenv(sandbox.RUNNER_TOKEN_ENV_VAR, "t" * 40)
        transport = self._transport(lambda r: httpx.Response(503, json={}))
        with pytest.raises(sandbox.CustomToolRunError) as e:
            await sandbox._run_in_runner(
                USER_CODE, {}, None, 5, "execute", False, transport
            )
        assert e.value.reason == "runner_unavailable"

    async def test_missing_token_fails_closed(self, monkeypatch):
        monkeypatch.delenv(sandbox.RUNNER_TOKEN_ENV_VAR, raising=False)
        with pytest.raises(sandbox.CustomToolRunError, match="TOOL_RUNNER_TOKEN"):
            await sandbox._run_in_runner(USER_CODE, {}, None, 5, "execute", False)

    @pytest.mark.parametrize(
        ("status", "body", "message"),
        [
            (200, {"status": "error", "error": "ValueError: boom"}, "boom"),
            (401, {"error": "Unauthorized"}, "HTTP 401"),
            (503, {"error": "busy"}, "HTTP 503"),
        ],
    )
    async def test_errors_are_reported(self, monkeypatch, status, body, message):
        import httpx

        monkeypatch.setenv(sandbox.RUNNER_TOKEN_ENV_VAR, "t" * 40)
        transport = self._transport(lambda r: httpx.Response(status, json=body))
        with pytest.raises(sandbox.CustomToolRunError, match=message):
            await sandbox._run_in_runner(
                USER_CODE, {}, None, 5, "execute", False, transport
            )

    async def test_unreachable_runner(self, monkeypatch):
        import httpx

        def handler(request):
            raise httpx.ConnectError("refused")

        monkeypatch.setenv(sandbox.RUNNER_TOKEN_ENV_VAR, "t" * 40)
        with pytest.raises(sandbox.CustomToolRunError, match="unreachable"):
            await sandbox._run_in_runner(
                USER_CODE, {}, None, 5, "execute", False, self._transport(handler)
            )


class TestAllowedHosts:
    def test_shipped_tools_may_reach_any_public_host(self):
        from shared.services import builtin_tools

        shipped = builtin_tools.get_tool_by_name("http_fetch")["code"]
        assert sandbox.tool_allowed_hosts(shipped, None) == ["*"]

    def test_user_tools_get_their_list_only(self):
        assert sandbox.tool_allowed_hosts(USER_CODE, None) == []
        assert sandbox.tool_allowed_hosts(USER_CODE, {"allowed_hosts": "a.com"}) == []
        assert sandbox.tool_allowed_hosts(
            USER_CODE, {"allowed_hosts": ["a.com", 3]}
        ) == ["a.com"]

    async def test_runner_request_carries_hosts(self, monkeypatch):
        import httpx

        seen = {}

        def handler(request):
            import json as _json

            seen.update(_json.loads(request.content))
            return httpx.Response(200, json={"status": "success", "result": 1})

        monkeypatch.setenv(sandbox.RUNNER_TOKEN_ENV_VAR, "t" * 40)
        transport = httpx.MockTransport(handler)
        await sandbox._run_in_runner(
            USER_CODE, {}, None, 5, "execute", True, transport, allowed_hosts=["a.com"]
        )
        assert seen["network"] is True and seen["allowed_hosts"] == ["a.com"]
        await sandbox._run_in_runner(
            USER_CODE, {}, None, 5, "execute", False, transport, allowed_hosts=["a.com"]
        )
        assert seen["allowed_hosts"] == []


class TestToolModel:
    def test_network_access_round_trips_through_metadata(self):
        from shared.models.tool import Tool, ToolRequest, ToolResponse

        tool = Tool(
            **ToolRequest(
                name="t", code=USER_CODE, network_access=True, allowed_hosts=["A.com"]
            ).model_dump(exclude={"secrets"})
        )
        assert tool.tool_config_metadata == {
            "requires_approval": False,
            "network_access": True,
            "allowed_hosts": ["a.com"],
        }
        assert tool.network_access is True
        assert tool.allowed_hosts == ["a.com"]
        tool.network_access = False
        assert tool.tool_config_metadata["network_access"] is False
        assert "network_access" in ToolResponse.model_fields
        assert "allowed_hosts" in ToolResponse.model_fields
        assert Tool(name="u").network_access is False
        assert Tool(name="u").allowed_hosts == []

    def test_network_access_needs_hosts(self):
        from pydantic import ValidationError

        from shared.models.tool import ToolRequest

        with pytest.raises(ValidationError, match="allowed_hosts"):
            ToolRequest(name="t", network_access=True)
        assert ToolRequest(name="t", network_access=True, allowed_hosts=["*"])

    @pytest.mark.parametrize(
        "hosts",
        [["localhost"], ["10.0.0.1"], ["169.254.169.254"], ["http://a.com"], ["a.com:0"]],
    )
    def test_bad_hosts_rejected(self, hosts):
        from pydantic import ValidationError

        from shared.models.tool import ToolRequest

        with pytest.raises(ValidationError):
            ToolRequest(name="t", network_access=True, allowed_hosts=hosts)

    def test_host_rules_match_the_runner(self):
        """The API's validation must agree with the runner's (tool-runner/runner/egress.py)."""
        import importlib.util

        path = BACKEND.parent / "tool-runner" / "runner" / "egress.py"
        if not path.exists():
            pytest.skip("tool-runner not in this checkout")
        spec = importlib.util.spec_from_file_location("runner_egress", path)
        runner_egress = importlib.util.module_from_spec(spec)
        sys.modules["runner_egress"] = runner_egress  # dataclasses need it
        try:
            spec.loader.exec_module(runner_egress)
        finally:
            del sys.modules["runner_egress"]
        from shared.models import tool_egress

        cases = [
            "*", "API.example.com.", "*.example.com", "a.com:8443", "8.8.8.8",
            "[2606:4700::1111]:443", "2606:4700::1111", "localhost", "10.0.0.1",
            "169.254.169.254", "[::1]", "a.com:99999", "http://a.com", "*a.com",
            "", "a.com/x", "100.64.0.1", "::ffff:10.0.0.1",
        ]  # fmt: skip
        for case in cases:
            results = []
            for mod in (tool_egress, runner_egress):
                try:
                    results.append(mod.normalize_host_pattern(case))
                except ValueError:
                    results.append("invalid")
            assert results[0] == results[1], case


class TestRunnerNotConfigured:
    async def test_shipped_tools_fall_back_to_local(self, monkeypatch):
        from shared.services import builtin_tools

        monkeypatch.setenv(sandbox.BACKEND_ENV_VAR, "runner")
        monkeypatch.delenv(sandbox.RUNNER_TOKEN_ENV_VAR, raising=False)
        code = builtin_tools.get_tool_by_name("json_parser")["code"]
        result = await sandbox.execute_tool_code(
            code, {"json_string": '{"a": 1}'}, timeout=10
        )
        assert result is not None

    async def test_user_code_fails_closed(self, monkeypatch):
        monkeypatch.setenv(sandbox.BACKEND_ENV_VAR, "runner")
        monkeypatch.setenv(sandbox.ENABLE_ENV_VAR, "true")
        monkeypatch.delenv(sandbox.RUNNER_TOKEN_ENV_VAR, raising=False)
        with pytest.raises(sandbox.CustomToolRunError, match="TOOL_RUNNER_TOKEN"):
            await sandbox.execute_tool_code(USER_CODE, {}, timeout=10)
