"""Best-effort WhatsApp alert delivery via Twilio's REST API."""

from __future__ import annotations

import base64
import logging
import os
import urllib.parse
import urllib.request

logger = logging.getLogger(__name__)


def _twilio_config() -> tuple[str, str, str] | None:
    sid = os.environ.get("TWILIO_ACCOUNT_SID", "").strip()
    token = os.environ.get("TWILIO_AUTH_TOKEN", "").strip()
    from_number = os.environ.get("TWILIO_FROM_NUMBER", "").strip()
    if not sid or not token or not from_number:
        return None
    return sid, token, from_number


def is_whatsapp_configured() -> bool:
    """Return True when all required Twilio WhatsApp env vars are present."""
    return _twilio_config() is not None


def format_whatsapp_recipient(phone: str) -> str:
    """Strip spaces from a phone number and prefix with 'whatsapp:'."""
    cleaned = phone.replace(" ", "").strip()
    if not cleaned:
        return ""
    if cleaned.startswith("whatsapp:"):
        return cleaned
    return f"whatsapp:{cleaned}"


def send_whatsapp(to_number: str, message: str) -> bool:
    """Send a WhatsApp message via Twilio's REST API using urllib.

    Returns True on 2xx delivery, False if unconfigured or on any error.
    """
    config = _twilio_config()
    if config is None:
        return False
    recipient = format_whatsapp_recipient(to_number)
    if not recipient or not message.strip():
        return False

    sid, token, from_number = config
    url = f"https://api.twilio.com/2010-04-01/Accounts/{sid}/Messages.json"
    body = urllib.parse.urlencode(
        {
            "From": from_number,
            "To": recipient,
            "Body": message,
        }
    ).encode("utf-8")
    credentials = base64.b64encode(f"{sid}:{token}".encode("utf-8")).decode("ascii")
    request = urllib.request.Request(
        url,
        data=body,
        method="POST",
        headers={
            "Authorization": f"Basic {credentials}",
            "Content-Type": "application/x-www-form-urlencoded",
        },
    )

    try:
        with urllib.request.urlopen(request, timeout=10) as response:
            status = getattr(response, "status", 200)
            return 200 <= status < 300
    except Exception as exc:
        logger.warning("Failed to send WhatsApp alert: %s", exc)
        return False
