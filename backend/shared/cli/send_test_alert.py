"""
CLI tool to check the approval alert settings (NOTIFICATIONS_*).

Sends a sample alert over each channel that is configured.

Usage:
    python -m shared.cli.send_test_alert
    python -m shared.cli.send_test_alert --to me@example.com   # needed if NOTIFICATIONS_EMAIL_TO is empty
"""

import argparse
import asyncio
import sys
import uuid
from datetime import datetime, timezone
from typing import Optional

from shared.config.settings import get_settings
from shared.models.approval_alert import AlertChannel
from shared.services.approval_alerts import AlertError, build_email, enabled_channels, send_email, send_webhook


async def send_test_alert(to: Optional[str] = None) -> bool:
    config = get_settings().notifications
    channels = enabled_channels(config)
    if not channels:
        print("[ERROR] No alerts configured. Set NOTIFICATIONS_SMTP_HOST or NOTIFICATIONS_WEBHOOK_URL.")
        return False
    alert_id = str(uuid.uuid4())
    ok = True
    for channel in channels:
        try:
            if channel == AlertChannel.EMAIL:
                recipients = [to] if to else config.email_recipients
                if not recipients:
                    raise AlertError("NOTIFICATIONS_EMAIL_TO is empty: give an address with --to")
                message = build_email(alert_id, {
                    "kind": "tool_call", "name": "test", "agent_name": None, "workflow_name": None,
                    "instructions": "This is a test. Nothing is waiting.", "expires_at": None,
                    "url": config.app_url.rstrip("/") + "/approvals",
                }, config)
                message.replace_header("Subject", "Test alert")
                await send_email(message, recipients, config)
            else:
                await send_webhook(alert_id, {
                    "type": "test",
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                    "text": "Test alert. Nothing is waiting.",
                    "data": {},
                }, config)
            print(f"[SUCCESS] {channel.value}: sent")
        except AlertError as e:
            ok = False
            cause = f" ({e.__cause__})" if e.__cause__ and channel == AlertChannel.EMAIL else ""
            print(f"[ERROR] {channel.value}: {e}{cause}")
    return ok


def main():
    parser = argparse.ArgumentParser(description="Send a test approval alert")
    parser.add_argument("--to", help="Send the email to this address instead of NOTIFICATIONS_EMAIL_TO")
    sys.exit(0 if asyncio.run(send_test_alert(parser.parse_args().to)) else 1)


if __name__ == "__main__":
    main()
