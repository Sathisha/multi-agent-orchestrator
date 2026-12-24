"""Every tool run leaves one audit_logs row (event tool_executed)."""

import asyncio
import uuid
from contextlib import asynccontextmanager

import pytest

from shared.models.audit import AuditLog
from shared.models.tool import Tool, ToolType
from shared.services import custom_tool_sandbox as sandbox
from shared.services import tool_registry
from shared.services.tool_registry import ToolRegistryService, tool_audit_record

ECHO = "def execute(inputs, context=None):\n    return {'n': inputs.get('n')}\n"
BOOM = "def execute(inputs, context=None):\n    raise ValueError(context['secrets']['K'])\n"


class FakeSession:
    def __init__(self, tool, fail_commit=False):
        self.tool = tool
        self.added = []
        self.commits = 0
        self.rollbacks = 0
        self.fail_commit = fail_commit

    async def execute(self, _stmt):
        tool = self.tool

        class Result:
            def scalar_one_or_none(self):
                return tool

        return Result()

    def add(self, obj):
        self.added.append(obj)

    async def commit(self):
        if self.fail_commit:
            raise RuntimeError("db down")
        self.commits += 1

    async def rollback(self):
        self.rollbacks += 1


def _tool(code):
    return Tool(
        id=uuid.uuid4(), name="t", code=code, tool_type=ToolType.CUSTOM,
        usage_count=0, tool_config_metadata={},
    )


@pytest.fixture
def run(monkeypatch):
    monkeypatch.setenv(sandbox.ENABLE_ENV_VAR, "true")
    monkeypatch.setenv(sandbox.BACKEND_ENV_VAR, "local")

    async def _run(tool, context=None, fail_commit=False, inputs=None):
        session = FakeSession(tool, fail_commit)

        @asynccontextmanager
        async def fake_db():
            yield session

        monkeypatch.setattr(tool_registry, "get_database_session", fake_db)
        service = ToolRegistryService.__new__(ToolRegistryService)

        class NoValidation:
            @staticmethod
            def validate_json_schema(*_):
                return True

        service.validation_service = NoValidation()
        result = await service.execute_tool(
            user_id=str(uuid.uuid4()), tool_id=tool.id, inputs=inputs or {"n": 1},
            context=context,
        )
        records = [a for a in session.added if isinstance(a, AuditLog)]
        return result, records, session

    return _run


async def test_success_is_recorded(run):
    tool = _tool(ECHO)
    result, records, session = await run(
        tool, {"source": "agent_execution", "agent_id": "a1", "other": "dropped"}
    )
    assert result["status"] == "success"
    assert len(records) == 1 and session.commits == 1
    rec = records[0]
    assert rec.event_type == "tool_executed"
    assert rec.event_id == result["execution_id"]
    assert rec.resource_type == "tool" and rec.resource_id == str(tool.id)
    assert rec.outcome == "success" and rec.severity == "low"
    d = rec.details
    assert d["code_sha256"] == sandbox.code_hash(ECHO)
    assert d["trusted_code"] is False
    assert d["exit_reason"] == "success"
    assert d["backend"] == "local"
    assert d["caller"]["source"] == "agent_execution"
    assert d["caller"]["agent_id"] == "a1"
    assert "other" not in d["caller"]
    assert d["blocked_egress"] == []
    assert isinstance(d["duration_ms"], int)


async def test_inputs_outputs_and_secrets_are_never_recorded(run, monkeypatch):
    from cryptography.fernet import Fernet

    from shared.config.settings import get_settings
    from shared.core import encryption

    monkeypatch.setattr(
        get_settings().security, "encryption_key", Fernet.generate_key().decode()
    )
    encryption._fernet.cache_clear()
    tool = _tool(BOOM)
    tool.apply_secret_changes({"K": "sk-very-secret"})
    result, records, _ = await run(tool, inputs={"n": "input-value-xyz"})
    encryption._fernet.cache_clear()
    assert result["status"] == "error"
    rec = records[0]
    dumped = repr(rec.details) + repr(rec.error_message) + repr(rec.message)
    assert "sk-very-secret" not in dumped
    assert "input-value-xyz" not in dumped
    assert rec.outcome == "failure" and rec.severity == "medium"
    assert rec.error_code == "error"


async def test_refused_user_code_is_high_severity(run, monkeypatch):
    tool = _tool(ECHO)
    monkeypatch.setenv(sandbox.ENABLE_ENV_VAR, "false")
    result, records, _ = await run(tool)
    assert result["status"] == "error"
    assert records[0].details["exit_reason"] == "refused"
    assert records[0].severity == "high"


async def test_blocked_egress_is_recorded(run, monkeypatch):
    async def fake_runner(*args, report=None, **kwargs):
        report.update(
            call_id="d" * 32, exit_reason="success", sandbox_duration_ms=300,
            egress=[
                {"host": "api.example.com", "port": 443, "allowed": True, "reason": ""},
                {"host": "evil.com", "port": 443, "allowed": False, "reason": "x"},
            ],
        )
        return {"ok": True}

    monkeypatch.setenv(sandbox.BACKEND_ENV_VAR, "runner")
    monkeypatch.setenv(sandbox.RUNNER_TOKEN_ENV_VAR, "t" * 40)
    monkeypatch.setattr(sandbox, "_run_in_runner", fake_runner)
    tool = _tool(ECHO)
    tool.tool_config_metadata = {"network_access": True, "allowed_hosts": ["api.example.com"]}
    result, records, _ = await run(tool)
    assert result["status"] == "success"
    rec = records[0]
    assert rec.correlation_id == "d" * 32
    assert rec.severity == "high"
    assert rec.details["blocked_egress"] == ["evil.com:443"]
    assert rec.details["network"] is True
    assert rec.details["allowed_hosts"] == ["api.example.com"]
    assert rec.details["backend"] == "runner"
    assert "evil.com:443" in rec.message


async def test_audit_write_failure_does_not_hide_the_result(run):
    result, records, session = await run(_tool(ECHO), fail_commit=True)
    assert result["status"] == "success"
    assert len(records) == 1 and session.rollbacks == 1


def test_record_without_code_or_user():
    tool = Tool(id=uuid.uuid4(), name="m", code=None, tool_type=ToolType.MCP_SERVER)
    rec = tool_audit_record(tool, None, None, "e1", 5, {}, None)
    assert rec.user_id is None
    assert rec.details["code_sha256"] is None
    assert rec.details["exit_reason"] == "success"


async def _cut_off(tool_run):
    """Stop a tool call while it runs, as a stopped run or a step's timeout does."""
    with pytest.raises(TimeoutError):
        async with asyncio.timeout(0.1):
            await tool_run


@pytest.mark.parametrize("fail_commit", [False, True])
async def test_a_call_that_was_cut_off_is_recorded(run, monkeypatch, fail_commit):
    sessions = []

    async def hang(self, tool, inputs, context, timeout_override, run_report):
        await asyncio.sleep(20)

    monkeypatch.setattr(ToolRegistryService, "_execute_custom_tool", hang)
    original = FakeSession.__init__

    def remember(self, *args, **kwargs):
        original(self, *args, **kwargs)
        sessions.append(self)

    monkeypatch.setattr(FakeSession, "__init__", remember)

    # Failing to write the record doesn't keep the call from being cut off.
    await _cut_off(run(_tool(ECHO), {"execution_id": "e1"}, fail_commit=fail_commit))

    [record] = sessions[0].added
    assert record.details["exit_reason"] == "interrupted"
    assert record.details["caller"]["execution_id"] == "e1"
    assert record.outcome == "failure" and "may or may not have taken effect" in record.error_message
