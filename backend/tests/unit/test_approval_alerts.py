"""Email and webhook alerts when something waits for approval or input."""

import asyncio
import base64
import hashlib
import hmac
import json
import uuid
from datetime import datetime, timedelta, timezone
from email import message_from_string, policy

import pytest
from aiohttp import web
from pydantic import ValidationError
from sqlalchemy import select, text, update
from sqlalchemy.ext.asyncio import async_sessionmaker

from shared.cli.send_test_alert import send_test_alert
from shared.config.settings import NotificationSettings, get_settings
from shared.models.approval_alert import ApprovalAlert
from shared.models.chain import Chain, ChainExecution
from shared.models.rbac import Permission, Role, UserRole
from shared.models.tool_approval import ToolApproval
from shared.models.user import User
from shared.schemas.step_input import StepInputField
from shared.services import approval_alerts
from shared.services.agent_executor import AgentLifecycleManager
from shared.services.tool_approval import ToolApprovalService

KEY = b"0123456789abcdef0123456789abcdef"
SECRET = "whsec_" + base64.b64encode(KEY).decode()


@pytest.fixture
def configure(monkeypatch):
    def _configure(**values):
        config = NotificationSettings(app_url="https://orc.example.com/", **values)
        monkeypatch.setattr(get_settings(), "notifications", config)
        return config
    return _configure


@pytest.fixture
def sessions(async_engine):
    return async_sessionmaker(async_engine, expire_on_commit=False)


@pytest.fixture
async def receiver(monkeypatch):
    """A webhook receiver on localhost, listed as a trusted private host."""
    received = []
    app = web.Application()
    app["status"] = [200]

    async def hook(request):
        received.append((dict(request.headers), await request.read()))
        status = app["status"].pop(0) if len(app["status"]) > 1 else app["status"][0]
        return web.Response(status=status, headers={"Location": "/elsewhere"} if status == 302 else None)

    app.router.add_post("/hook/token123", hook)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", 0)
    await site.start()
    app["received"] = received
    app["url"] = f"http://127.0.0.1:{site._server.sockets[0].getsockname()[1]}/hook/token123"
    monkeypatch.setenv("OUTBOUND_ALLOWED_PRIVATE_HOSTS", "127.0.0.1/32")
    yield app
    await runner.cleanup()


@pytest.fixture
async def mail_server():
    """Just enough SMTP to take a message. Yields the port and the messages (recipients, text)."""
    messages = []

    async def serve(reader, writer):
        def say(line):
            writer.write(line.encode() + b"\r\n")
        say("220 test")
        recipients = []
        while line := (await reader.readline()).decode().strip():
            command = line.upper()
            if command.startswith("RCPT"):
                recipients.append(line.split("<")[1].split(">")[0])
                say("250 ok")
            elif command == "DATA":
                say("354 go")
                body = (await reader.readuntil(b"\r\n.\r\n")).decode()
                messages.append((recipients, message_from_string(body[:-3], policy=policy.default)))
                say("250 ok")
            elif command == "QUIT":
                say("221 bye")
                break
            else:
                say("250 ok")
        writer.close()

    server = await asyncio.start_server(serve, "127.0.0.1", 0)
    yield server.sockets[0].getsockname()[1], messages
    server.close()


async def _request(sessions, **kw):
    async with sessions() as session:
        approval = await ToolApprovalService(session).create_step_request(**{
            "label": "Check\nrefund", "data": {"card": "4111-secret"}, "instructions": "Is the amount right?",
            "chain_execution_id": None, "chain_node_id": "n1", "user_id": None, **kw,
        })
        await session.commit()
        return approval


async def _alerts(sessions):
    async with sessions() as session:
        return (await session.execute(select(ApprovalAlert).order_by(ApprovalAlert.channel))).scalars().all()


async def _make_due(sessions):
    async with sessions() as session:
        await session.execute(update(ApprovalAlert).values(next_attempt_at=datetime.now(timezone.utc) - timedelta(seconds=1)))
        await session.commit()


# ------------------------------------------------------------------ settings


def test_off_by_default():
    config = NotificationSettings()
    assert approval_alerts.enabled_channels(config) == []


@pytest.mark.parametrize("values", [
    {"smtp_host": "mail"},  # no sender
    {"smtp_host": "mail", "email_from": "a@b.c", "email_to": "nobody"},
    {"webhook_url": "ftp://example.com"},
    {"webhook_url": "https://example.com", "webhook_secret": "not base64!"},
])
def test_unusable_settings_are_refused_without_showing_secrets(values):
    with pytest.raises(ValidationError) as e:
        NotificationSettings(**{"smtp_password": "hunter2", **values})
    assert "hunter2" not in str(e.value) and "not base64!" not in str(e.value)


async def test_nothing_is_queued_when_off(sessions, configure):
    configure()
    await _request(sessions)
    assert await _alerts(sessions) == []


async def test_request_is_saved_before_its_alerts(sessions, configure):
    configure(webhook_url="https://example.com")
    async with sessions() as session:  # all sessions share one connection
        await session.execute(text("PRAGMA foreign_keys=ON"))
    await _request(sessions)
    assert len(await _alerts(sessions)) == 1


async def test_background_task_runs_only_when_configured(configure, monkeypatch):
    async def idle(*_):
        await asyncio.Event().wait()
    monkeypatch.setattr(AgentLifecycleManager, "_monitoring_loop", idle)
    monkeypatch.setattr(AgentLifecycleManager, "_recovery_loop", idle)
    monkeypatch.setattr(approval_alerts, "run_alerts", idle)
    # conftest replaces the methods on the shared instance only
    for values, runs in (({}, False), ({"webhook_url": "https://example.com"}, True)):
        configure(**values)
        manager = AgentLifecycleManager()
        await manager.start_monitoring()
        assert (manager.alerts_task is not None) is runs
        await manager.stop_monitoring()
        assert manager.alerts_task is None


# ------------------------------------------------------------------ webhook


async def test_webhook_is_signed_and_leaves_out_the_data(sessions, configure, receiver):
    configure(webhook_url=receiver["url"], webhook_secret=SECRET)
    async with sessions() as session:
        chain = Chain(id=uuid.uuid4(), name="Refunds")
        run = ChainExecution(id=uuid.uuid4(), chain_id=chain.id, status="running", execution_name="r", input_data={})
        session.add_all([chain, run])
        await session.commit()
    approval = await _request(sessions, chain_execution_id=run.id, fields=[StepInputField(name="amount")])

    assert await approval_alerts.deliver_due(sessions) == 1
    assert await approval_alerts.deliver_due(sessions) == 0  # once only

    [(headers, body)] = receiver["received"]
    payload = json.loads(body)
    assert payload["type"] == "approval.requested"
    assert payload["text"] == (
        "Input needed at the step Check refund in the workflow Refunds: https://orc.example.com/approvals"
    )
    assert payload["data"]["approval_id"] == str(approval.id)
    assert payload["data"]["kind"] == "workflow_input"
    assert b"4111-secret" not in body

    signed = f"{headers['webhook-id']}.{headers['webhook-timestamp']}.".encode() + body
    expected = base64.b64encode(hmac.new(KEY, signed, hashlib.sha256).digest()).decode()
    assert headers["webhook-signature"] == f"v1,{expected}"
    [alert] = await _alerts(sessions)
    assert (alert.status, alert.attempts, str(alert.id)) == ("sent", 1, headers["webhook-id"])


async def test_failed_webhook_is_retried_then_sent(sessions, configure, receiver):
    configure(webhook_url=receiver["url"])
    receiver["status"] = [500, 302, 200]
    await _request(sessions)

    assert await approval_alerts.deliver_due(sessions) == 0
    [alert] = await _alerts(sessions)
    assert (alert.status, alert.last_error) == ("pending", "The webhook answered HTTP 500")
    assert await approval_alerts.deliver_due(sessions) == 0
    assert len(receiver["received"]) == 1  # not due yet

    await _make_due(sessions)
    assert await approval_alerts.deliver_due(sessions) == 0  # a redirect isn't followed
    await _make_due(sessions)
    assert await approval_alerts.deliver_due(sessions) == 1
    assert len({h["webhook-id"] for h, _ in receiver["received"]}) == 1


async def test_gives_up_after_the_last_attempt(sessions, configure, receiver):
    configure(webhook_url=receiver["url"])
    receiver["status"] = [500]
    await _request(sessions)
    for _ in range(approval_alerts.MAX_ATTEMPTS + 2):
        await approval_alerts.deliver_due(sessions)
        await _make_due(sessions)
    assert len(receiver["received"]) == approval_alerts.MAX_ATTEMPTS
    assert (await _alerts(sessions))[0].status == "failed"


async def test_private_address_is_refused_and_url_is_not_stored(sessions, configure, receiver, monkeypatch):
    monkeypatch.setenv("OUTBOUND_ALLOWED_PRIVATE_HOSTS", "")
    configure(webhook_url=receiver["url"])
    await _request(sessions)
    assert await approval_alerts.deliver_due(sessions) == 0
    assert receiver["received"] == []
    [alert] = await _alerts(sessions)
    assert "private or reserved" in alert.last_error and "token123" not in alert.last_error


@pytest.mark.parametrize("change", [
    {"status": "approved"},
    {"expires_at": datetime.now(timezone.utc) - timedelta(hours=1)},
])
async def test_no_alert_once_decided_or_expired(sessions, configure, receiver, change):
    configure(webhook_url=receiver["url"])
    await _request(sessions)
    async with sessions() as session:
        await session.execute(update(ToolApproval).values(**change))
        await session.commit()
    assert await approval_alerts.deliver_due(sessions) == 0
    assert receiver["received"] == []
    assert (await _alerts(sessions))[0].status == "skipped"


async def test_two_processes_send_one_alert(isolated_engine, configure, receiver):
    sessions = async_sessionmaker(isolated_engine, expire_on_commit=False)
    configure(webhook_url=receiver["url"])
    await _request(sessions)
    sent = await asyncio.gather(*(approval_alerts.deliver_due(sessions) for _ in range(3)))
    assert sum(sent) == 1 and len(receiver["received"]) == 1


# ------------------------------------------------------------------ email


async def _users(sessions):
    """One user per way of (not) being allowed to decide. Returns their ids by name."""
    async with sessions() as session:
        permission = Permission(id=uuid.uuid4(), name="tool.approve", resource="tool", action="approve")
        reviewer = Role(id=uuid.uuid4(), name="service_user", permissions=[permission])
        admin = Role(id=uuid.uuid4(), name="super_admin")
        viewer = Role(id=uuid.uuid4(), name="view_user")
        ids = {}
        links = []
        for name, role, extra in (
            ("reviewer", reviewer, {}), ("admin", admin, {}), ("viewer", viewer, {}), ("root", None, {"is_superuser": True}),
            ("gone", reviewer, {"is_active": False}), ("lapsed", reviewer, {}),
        ):
            user = User(id=uuid.uuid4(), username=name, email=f"{name}@example.com", password_hash="x", **extra)
            ids[name] = user.id
            session.add(user)
            if role is not None:
                expires = datetime.now(timezone.utc) - timedelta(days=2) if name == "lapsed" else None
                links.append(UserRole(user_id=user.id, role_id=role.id, expires_at=expires))
        session.add_all([reviewer, admin, viewer])
        await session.flush()
        session.add_all(links)
        await session.commit()
        return ids


@pytest.mark.parametrize("self_approval", [True, False])
async def test_email_goes_to_everyone_who_may_decide(sessions, configure, mail_server, monkeypatch, self_approval):
    monkeypatch.setattr(get_settings().tool_approval, "allow_self_approval", self_approval)
    port, messages = mail_server
    configure(smtp_host="127.0.0.1", smtp_port=port, smtp_security="none", email_from="Orc <alerts@example.com>")
    ids = await _users(sessions)
    await _request(sessions, user_id=ids["reviewer"])

    assert await approval_alerts.deliver_due(sessions) == 1

    [(recipients, message)] = messages
    expected = ["admin@example.com", "root@example.com"] + (["reviewer@example.com"] if self_approval else [])
    assert sorted(recipients) == sorted(expected)
    assert message["Subject"] == "Approval needed at the step Check refund"
    assert not any(r in str(message) for r in recipients)
    content = message.get_content()
    assert "Is the amount right?" in content and "https://orc.example.com/approvals" in content
    assert "4111-secret" not in content


async def test_email_failure_does_not_hold_up_the_webhook(sessions, configure, receiver):
    configure(smtp_host="127.0.0.1", smtp_port=1, smtp_security="none", email_from="a@example.com",
              email_to="team@example.com, lead@example.com", webhook_url=receiver["url"])
    await _request(sessions)
    assert await approval_alerts.deliver_due(sessions) == 1
    email, webhook = await _alerts(sessions)
    assert (email.status, email.last_error) == ("pending", "ConnectionRefusedError")
    assert webhook.status == "sent"


async def test_test_command(configure, mail_server, receiver, capsys):
    configure()
    assert not await send_test_alert()
    port, messages = mail_server
    configure(smtp_host="127.0.0.1", smtp_port=port, smtp_security="none", email_from="a@example.com",
              webhook_url=receiver["url"])
    assert not await send_test_alert()  # no address to email
    assert await send_test_alert("me@example.com")
    assert messages[0][0] == ["me@example.com"] and messages[0][1]["Subject"] == "Test alert"
    assert json.loads(receiver["received"][-1][1])["type"] == "test"
