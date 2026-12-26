"""Email and webhook alerts when a run waits for approval or input.

Off unless configured (NotificationSettings). ``enqueue`` adds an ApprovalAlert
per channel in the transaction that records the approval; ``run_alerts`` (a
background task of the lifecycle manager) sends them within seconds and retries
failures. An alert can arrive twice if the backend stops between sending and
noting it; both carry the same id.

Alerts leave the platform, so they never contain the call's arguments or the
data that reached a step: only what waits, for which agent or workflow, and a
link to the Approvals page, where permissions apply.
"""

import asyncio
import base64
import hashlib
import hmac
import json
import logging
import smtplib
import ssl
import time
import uuid
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from email.utils import format_datetime, parseaddr
from typing import Any, Dict, List, Optional

import aiohttp
from sqlalchemy import exists, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from ..config.settings import NotificationSettings, get_settings
from ..core.outbound import OutboundURLRejected, safe_client_session, validate_outbound_url
from ..models.agent import Agent
from ..models.approval_alert import AlertChannel, AlertStatus, ApprovalAlert
from ..models.chain import Chain, ChainExecution
from ..models.rbac import Permission, Role, UserRole, role_permissions
from ..models.tool_approval import ApprovalKind, ToolApproval, ToolApprovalStatus
from ..models.user import User

logger = logging.getLogger(__name__)

POLL_SECONDS = 10
BATCH = 20
# Waits after the first, second, ... failed attempt. After the last one it is given up.
RETRY_SECONDS = (30, 120, 600, 1800, 3600)
MAX_ATTEMPTS = len(RETRY_SECONDS) + 1
# How long one attempt may take before another process may try again.
CLAIM_SECONDS = 300
WEBHOOK_TIMEOUT_SECONDS = 10
SMTP_TIMEOUT_SECONDS = 20


class AlertError(Exception):
    """Sending failed. The message is stored and logged, so it names no address or URL."""


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _aware(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def enabled_channels(config: Optional[NotificationSettings] = None) -> List[AlertChannel]:
    config = config or get_settings().notifications
    channels = []
    if config.email_enabled:
        channels.append(AlertChannel.EMAIL)
    if config.webhook_enabled:
        channels.append(AlertChannel.WEBHOOK)
    return channels


def enqueue(session: AsyncSession, approval: ToolApproval) -> None:
    """Note the alerts for a new approval. Commits with the caller's next commit."""
    for channel in enabled_channels():
        session.add(ApprovalAlert(
            id=uuid.uuid4(), approval_id=approval.id, channel=channel.value,
            status=AlertStatus.PENDING.value, next_attempt_at=_now(),
        ))


# ------------------------------------------------------------------ content


def _one_line(value: Any, limit: int = 200) -> str:
    text = " ".join(str(value).split())
    return text if len(text) <= limit else text[: limit - 1] + "…"


async def describe(session: AsyncSession, approval: ToolApproval) -> Dict[str, Any]:
    """What an alert says about an approval. Leaves out its arguments on purpose."""
    agent_name = workflow_name = None
    if approval.agent_id:
        agent_name = (await session.execute(
            select(Agent.name).where(Agent.id == approval.agent_id)
        )).scalar_one_or_none()
    if approval.chain_execution_id:
        workflow_name = (await session.execute(
            select(Chain.name).join(ChainExecution, ChainExecution.chain_id == Chain.id)
            .where(ChainExecution.id == approval.chain_execution_id)
        )).scalar_one_or_none()
    return {
        "approval_id": str(approval.id),
        "kind": approval.kind,
        "name": approval.tool_name,
        "agent_name": agent_name,
        "workflow_name": workflow_name,
        "instructions": approval.instructions,
        "agent_execution_id": approval.agent_execution_id,
        "chain_execution_id": str(approval.chain_execution_id) if approval.chain_execution_id else None,
        "requested_by": str(approval.requested_by) if approval.requested_by else None,
        "created_at": _aware(approval.created_at).isoformat(),
        "expires_at": _aware(approval.expires_at).isoformat() if approval.expires_at else None,
        "url": get_settings().notifications.app_url.rstrip("/") + "/approvals",
    }


def headline(info: Dict[str, Any]) -> str:
    """One line on what waits, used as the subject and the webhook's text."""
    name = _one_line(info["name"])
    if info["kind"] == ApprovalKind.WORKFLOW_INPUT.value:
        text = f"Input needed at the step {name}"
    elif info["kind"] == ApprovalKind.WORKFLOW_STEP.value:
        text = f"Approval needed at the step {name}"
    else:
        text = f"Approval needed to run {name}"
    if info["workflow_name"]:
        text += f" in the workflow {_one_line(info['workflow_name'])}"
    elif info["agent_name"]:
        text += f" for the agent {_one_line(info['agent_name'])}"
    return text


def build_email(alert_id: str, info: Dict[str, Any], config: NotificationSettings) -> EmailMessage:
    lines = [headline(info) + ".", ""]
    if info["agent_name"] and info["workflow_name"]:
        lines.append(f"Agent: {_one_line(info['agent_name'])}")
    if info["instructions"]:
        lines.append(f"Instructions: {info['instructions']}")
    if info["expires_at"]:
        until = datetime.fromisoformat(info["expires_at"]).astimezone(timezone.utc)
        lines.append(f"Waits until: {until:%Y-%m-%d %H:%M} UTC")
    if lines[-1]:
        lines.append("")
    asks_input = info["kind"] == ApprovalKind.WORKFLOW_INPUT.value
    lines.append(f"{'Answer or decline' if asks_input else 'Approve or reject'} it here: {info['url']}")
    message = EmailMessage()
    message["Subject"] = headline(info)
    message["From"] = config.email_from
    # Recipients go in the envelope only, so they don't see each other.
    message["To"] = "undisclosed-recipients:;"
    message["Date"] = format_datetime(_now())
    message["Message-ID"] = f"<{alert_id}@{parseaddr(config.email_from)[1].rpartition('@')[2]}>"
    message["Auto-Submitted"] = "auto-generated"
    message.set_content("\n".join(lines) + "\n")
    return message


async def reviewers(session: AsyncSession, approval: ToolApproval) -> List[str]:
    """Addresses of the active users who may decide this approval, by the same
    rules as the API: administrators and holders of tool.approve."""
    holds_permission = (
        select(role_permissions.c.role_id)
        .join(Permission, Permission.id == role_permissions.c.permission_id)
        .where(role_permissions.c.role_id == Role.id, Permission.name == "tool.approve",
               Permission.is_deleted.is_(False))
    )
    has_role = (
        select(UserRole.user_id)
        .join(Role, Role.id == UserRole.role_id)
        .where(
            UserRole.user_id == User.id, Role.is_deleted.is_(False),
            or_(UserRole.expires_at.is_(None), UserRole.expires_at > func.now()),
            or_(Role.name.in_(("super_admin", "admin")), exists(holds_permission)),
        )
    )
    query = select(User.email).where(
        User.is_active.is_(True), User.is_deleted.is_(False), or_(User.is_superuser.is_(True), exists(has_role)),
    )
    if not get_settings().tool_approval.allow_self_approval and approval.requested_by:
        query = query.where(User.id != approval.requested_by)
    return list((await session.execute(query.order_by(User.email))).scalars().all())


# ------------------------------------------------------------------ sending


def _smtp_send(message: EmailMessage, recipients: List[str], config: NotificationSettings) -> None:
    context = ssl.create_default_context()
    if config.smtp_security == "tls":
        client = smtplib.SMTP_SSL(config.smtp_host.strip(), config.smtp_port, timeout=SMTP_TIMEOUT_SECONDS, context=context)
    else:
        client = smtplib.SMTP(config.smtp_host.strip(), config.smtp_port, timeout=SMTP_TIMEOUT_SECONDS)
    with client:
        if config.smtp_security == "starttls":
            client.starttls(context=context)
        if config.smtp_username:
            client.login(config.smtp_username, config.smtp_password.get_secret_value())
        refused = client.send_message(message, from_addr=parseaddr(config.email_from)[1], to_addrs=recipients)
    if refused:
        logger.warning(f"The mail server refused {len(refused)} of {len(recipients)} recipients of an approval alert")


async def send_email(message: EmailMessage, recipients: List[str], config: NotificationSettings) -> None:
    try:
        await asyncio.to_thread(_smtp_send, message, recipients, config)
    except (smtplib.SMTPException, OSError, ValueError) as e:
        # The server's own text can quote addresses.
        code = getattr(e, "smtp_code", None)
        raise AlertError(f"{type(e).__name__}{f' (SMTP {code})' if code else ''}") from e


def webhook_headers(alert_id: str, body: bytes, key: bytes, timestamp: Optional[int] = None) -> Dict[str, str]:
    """Headers of the Standard Webhooks spec (standardwebhooks.com)."""
    timestamp = int(time.time()) if timestamp is None else timestamp
    headers = {
        "Content-Type": "application/json",
        "webhook-id": alert_id,
        "webhook-timestamp": str(timestamp),
    }
    if key:
        signature = hmac.new(key, f"{alert_id}.{timestamp}.".encode() + body, hashlib.sha256).digest()
        headers["webhook-signature"] = "v1," + base64.b64encode(signature).decode()
    return headers


async def send_webhook(alert_id: str, payload: Dict[str, Any], config: NotificationSettings) -> None:
    url = config.webhook_url.get_secret_value().strip()
    body = json.dumps(payload).encode()
    try:
        # Both checks: the resolver of the session doesn't see literal IP addresses.
        await validate_outbound_url(url)
        async with safe_client_session(timeout=aiohttp.ClientTimeout(total=WEBHOOK_TIMEOUT_SECONDS)) as session:
            async with session.post(
                url, data=body, headers=webhook_headers(alert_id, body, config.webhook_key), allow_redirects=False,
            ) as response:
                if not 200 <= response.status < 300:
                    raise AlertError(f"The webhook answered HTTP {response.status}")
    except OutboundURLRejected as e:
        raise AlertError(str(e)) from e
    except (aiohttp.ClientError, asyncio.TimeoutError, OSError, ValueError) as e:
        # Its text can hold the URL, and with it a chat service's token.
        raise AlertError(type(e).__name__) from e


async def _send(session: AsyncSession, alert: ApprovalAlert, approval: ToolApproval) -> None:
    config = get_settings().notifications
    info = await describe(session, approval)
    if alert.channel == AlertChannel.EMAIL.value:
        recipients = config.email_recipients or await reviewers(session, approval)
        await session.commit()  # don't hold a connection's transaction while sending
        if not recipients:
            raise AlertError("Nobody to email: no active user may decide this request")
        await send_email(build_email(str(alert.id), info, config), recipients, config)
    else:
        await session.commit()
        await send_webhook(str(alert.id), {
            "type": "approval.requested",
            "timestamp": info["created_at"],
            "text": f"{headline(info)}: {info['url']}",
            "data": info,
        }, config)


# ------------------------------------------------------------------ queue


async def _deliver(session: AsyncSession, alert_id: uuid.UUID) -> bool:
    """Send one due alert. True if it went out."""
    alert = await session.get(ApprovalAlert, alert_id)
    if alert is None:
        return False
    # Claim it: with several backend processes only one update matches, and one that
    # another process is sending right now isn't due.
    attempt = alert.attempts + 1
    claimed = await session.execute(
        update(ApprovalAlert)
        .where(ApprovalAlert.id == alert_id, ApprovalAlert.status == AlertStatus.PENDING.value,
               ApprovalAlert.attempts == alert.attempts, ApprovalAlert.next_attempt_at <= _now())
        .values(attempts=attempt, next_attempt_at=_now() + timedelta(seconds=CLAIM_SECONDS))
        .execution_options(synchronize_session=False)
    )
    await session.commit()
    if claimed.rowcount != 1:
        return False

    outcome: Dict[str, Any]
    approval = await session.get(ToolApproval, alert.approval_id)
    waiting = (
        approval is not None
        and approval.status == ToolApprovalStatus.PENDING.value
        and (approval.expires_at is None or _aware(approval.expires_at) > _now())
    )
    if not waiting or alert.channel not in {c.value for c in enabled_channels()}:
        outcome = {"status": AlertStatus.SKIPPED.value}
    elif attempt > MAX_ATTEMPTS:
        # Its last attempt was cut off by a restart.
        outcome = {"status": AlertStatus.FAILED.value}
    else:
        try:
            await _send(session, alert, approval)
            outcome = {"status": AlertStatus.SENT.value, "sent_at": _now(), "last_error": None}
        except Exception as e:
            reason = str(e) if isinstance(e, AlertError) else type(e).__name__
            await session.rollback()
            outcome = {"last_error": reason}
            if attempt >= MAX_ATTEMPTS:
                outcome["status"] = AlertStatus.FAILED.value
                logger.error(f"Gave up on the {alert.channel} alert for approval {alert.approval_id}: {reason}")
            else:
                outcome["next_attempt_at"] = _now() + timedelta(seconds=RETRY_SECONDS[attempt - 1])
                logger.warning(f"The {alert.channel} alert for approval {alert.approval_id} failed, will retry: {reason}")
    await session.execute(
        update(ApprovalAlert)
        .where(ApprovalAlert.id == alert_id, ApprovalAlert.attempts == attempt)
        .values(**outcome).execution_options(synchronize_session=False)
    )
    await session.commit()
    return outcome.get("status") == AlertStatus.SENT.value


async def _deliver_channel(session_factory, channel: AlertChannel) -> int:
    async with session_factory() as session:
        ids = (await session.execute(
            select(ApprovalAlert.id)
            .where(ApprovalAlert.channel == channel.value, ApprovalAlert.status == AlertStatus.PENDING.value,
                   ApprovalAlert.next_attempt_at <= _now())
            .order_by(ApprovalAlert.next_attempt_at).limit(BATCH)
        )).scalars().all()
    sent = 0
    for alert_id in ids:
        async with session_factory() as session:
            sent += await _deliver(session, alert_id)
    return sent


async def deliver_due(session_factory=None) -> int:
    """Send the alerts that are due. Returns how many went out."""
    if session_factory is None:
        from ..database.connection import AsyncSessionLocal as session_factory
    # Side by side, so a mail server that hangs doesn't hold up the webhook.
    return sum(await asyncio.gather(*(_deliver_channel(session_factory, c) for c in enabled_channels())))


async def run_alerts() -> None:
    """Send alerts until cancelled."""
    while True:
        try:
            await deliver_due()
        except Exception as e:
            logger.error(f"Error sending approval alerts: {type(e).__name__}: {e}")
        await asyncio.sleep(POLL_SECONDS)
