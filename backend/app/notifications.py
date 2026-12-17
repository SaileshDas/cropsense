"""Best-effort WhatsApp alert delivery via Twilio's REST API."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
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
    """Return True when credentials, a content template, and a status callback are configured."""
    return (
        _twilio_config() is not None
        and bool(os.environ.get("TWILIO_CONTENT_SID", "").strip())
        and bool(os.environ.get("TWILIO_STATUS_CALLBACK_URL", "").strip())
    )


def format_whatsapp_recipient(phone: str) -> str:
    """Strip spaces from a phone number and prefix with 'whatsapp:'."""
    cleaned = phone.replace(" ", "").strip()
    if not cleaned:
        return ""
    if cleaned.startswith("whatsapp:"):
        return cleaned
    return f"whatsapp:{cleaned}"


def send_whatsapp(
    to_number: str,
    message: str,
    *,
    content_variables: dict[str, str] | None = None,
    session_permitted: bool = False,
) -> str | None:
    """Send a WhatsApp message via Twilio's REST API using urllib.

    Returns the Twilio message SID when accepted, or None if unconfigured or on error.
    """
    config = _twilio_config()
    if config is None:
        return None
    recipient = format_whatsapp_recipient(to_number)
    if not recipient or not message.strip():
        return None

    sid, token, from_number = config
    content_sid = os.environ.get("TWILIO_CONTENT_SID", "").strip()
    status_callback_url = os.environ.get("TWILIO_STATUS_CALLBACK_URL", "").strip()
    if not status_callback_url or (not content_sid and not session_permitted):
        return None

    url = f"https://api.twilio.com/2010-04-01/Accounts/{sid}/Messages.json"
    form_data = {
        "From": from_number,
        "To": recipient,
        "StatusCallback": status_callback_url,
    }
    if content_sid:
        form_data["ContentSid"] = content_sid
        if content_variables:
            form_data["ContentVariables"] = json.dumps(content_variables)
    elif session_permitted:
        form_data["Body"] = message
    body = urllib.parse.urlencode(form_data).encode("utf-8")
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
            if not 200 <= status < 300:
                return None
            payload = json.loads(response.read().decode("utf-8"))
            message_sid = payload.get("sid")
            return message_sid if isinstance(message_sid, str) and message_sid else None
    except Exception as exc:
        logger.warning("Failed to send WhatsApp alert: %s", exc)
        return None


def verify_twilio_signature(
    url: str,
    parameters: dict[str, str],
    signature: str,
    auth_token: str,
) -> bool:
    """Validate a Twilio form callback using its request signature."""
    signed_data = url + "".join(key + parameters[key] for key in sorted(parameters))
    digest = hmac.new(auth_token.encode("utf-8"), signed_data.encode("utf-8"), hashlib.sha1)
    expected = base64.b64encode(digest.digest()).decode("ascii")
    return hmac.compare_digest(expected, signature)
