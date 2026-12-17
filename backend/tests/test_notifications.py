import base64
import asyncio
import hashlib
import hmac
import json
import os
import tempfile
import threading
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock, patch
from urllib.error import URLError
from urllib.parse import parse_qs, urlencode

from fastapi import HTTPException
from starlette.requests import Request

from backend.app import main
from backend.app.database import get_last_sent_alert_at, record_sent_alert, resolve_notification_status
from backend.app.notifications import format_whatsapp_recipient, send_whatsapp
from backend.app.weather import fallback_weather


PROFILE = {
    "farmer": {
        "name": "Asha Rao",
        "phone": "+91 77328 72941",
        "village": "Keregodu",
        "district": "Mandya",
        "state": "Karnataka",
        "preferredLanguage": "en",
    },
    "farm": {
        "name": "North Field",
        "location": {
            "lat": 12.3,
            "lng": 76.6,
            "elevationM": 650,
            "village": "Keregodu",
            "district": "Mandya",
            "state": "Karnataka",
        },
        "area": 2.5,
        "areaUnit": "acres",
        "crop": "Ragi",
        "cropStage": "Vegetative",
        "soilType": "Sandy loam",
        "irrigationType": "Drip",
    },
}


def _critical_alert(language: str = "en") -> list[dict]:
    return [
        {
            "id": "extreme-heat",
            "type": "extreme_heat",
            "severity": "critical",
            "title": "अधिक तापमान का जोखिम" if language == "hi" else "High temperature risk",
            "message": "41.0°C",
            "actionRequired": "तेज़ गर्मी में खेत का काम न करें।" if language == "hi" else "Avoid field work during peak heat.",
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
    ]


def _twilio_response(message_sid: str) -> MagicMock:
    response = MagicMock()
    response.status = 201
    response.__enter__.return_value = response
    response.read.return_value = json.dumps({"sid": message_sid}).encode("utf-8")
    return response


class NotificationsTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        env = patch.dict(
            os.environ,
            {
                "CROPSENSE_DB_PATH": os.path.join(self.temp_dir.name, "notifications.sqlite3"),
                "TWILIO_ACCOUNT_SID": "",
                "TWILIO_AUTH_TOKEN": "",
                "TWILIO_FROM_NUMBER": "",
                "TWILIO_CONTENT_SID": "",
                "TWILIO_STATUS_CALLBACK_URL": "",
                "CROPSENSE_SENSOR_API_KEY": "",
            },
        )
        env.start()
        self.addCleanup(env.stop)
        main._weather_cache = None
        main._weather_cache_until = None
        main._weather_cache_key = None

    def test_missing_config_does_nothing_silently(self):
        with patch("backend.app.notifications.urllib.request.urlopen") as mock_open:
            sent = send_whatsapp("+91 77328 72941", "Test alert")
        self.assertFalse(sent)
        mock_open.assert_not_called()

    def test_format_recipient_strips_spaces_and_prefixes(self):
        self.assertEqual(format_whatsapp_recipient("+91 77328 72941"), "whatsapp:+917732872941")
        self.assertEqual(format_whatsapp_recipient("whatsapp:+917732872941"), "whatsapp:+917732872941")

    def test_send_whatsapp_success_and_failure_handling(self):
        twilio_env = {
            "TWILIO_ACCOUNT_SID": "AC123",
            "TWILIO_AUTH_TOKEN": "secret",
            "TWILIO_FROM_NUMBER": "whatsapp:+17372508034",
            "TWILIO_CONTENT_SID": "HX123",
            "TWILIO_STATUS_CALLBACK_URL": "https://example.test/api/notifications/status",
        }
        response = _twilio_response("SM123")

        with patch.dict(os.environ, twilio_env):
            with patch("backend.app.notifications.urllib.request.urlopen", return_value=response) as mock_open:
                self.assertEqual(
                    send_whatsapp("+91 77328 72941", "Water crop today", session_permitted=True),
                    "SM123",
                )
                req = mock_open.call_args.args[0]
                self.assertEqual(req.full_url, "https://api.twilio.com/2010-04-01/Accounts/AC123/Messages.json")
                self.assertIn(b"To=whatsapp%3A%2B917732872941", req.data)

            with patch("backend.app.notifications.urllib.request.urlopen", side_effect=URLError("network down")):
                self.assertIsNone(send_whatsapp("+91 77328 72941", "Water crop today", session_permitted=True))

    def test_send_whatsapp_uses_template_variables_without_free_form_body(self):
        twilio_env = {
            "TWILIO_ACCOUNT_SID": "AC123",
            "TWILIO_AUTH_TOKEN": "secret",
            "TWILIO_FROM_NUMBER": "whatsapp:+17372508034",
            "TWILIO_CONTENT_SID": "HX123",
            "TWILIO_STATUS_CALLBACK_URL": "https://example.test/api/notifications/status",
        }
        response = _twilio_response("SM456")

        with patch.dict(os.environ, twilio_env):
            with patch("backend.app.notifications.urllib.request.urlopen", return_value=response) as mock_open:
                message_sid = send_whatsapp(
                    "+91 77328 72941",
                    "High temperature risk: avoid field work.",
                    content_variables={"1": "High temperature risk: avoid field work."},
                )

        self.assertEqual(message_sid, "SM456")
        payload = parse_qs(mock_open.call_args.args[0].data.decode("utf-8"))
        self.assertEqual(payload["ContentSid"], ["HX123"])
        self.assertEqual(
            json.loads(payload["ContentVariables"][0]),
            {"1": "High temperature risk: avoid field work."},
        )
        self.assertEqual(
            payload["StatusCallback"],
            ["https://example.test/api/notifications/status"],
        )
        self.assertNotIn("Body", payload)

    def test_send_whatsapp_requires_session_permission_for_free_form_message(self):
        twilio_env = {
            "TWILIO_ACCOUNT_SID": "AC123",
            "TWILIO_AUTH_TOKEN": "secret",
            "TWILIO_FROM_NUMBER": "whatsapp:+17372508034",
            "TWILIO_CONTENT_SID": "",
            "TWILIO_STATUS_CALLBACK_URL": "https://example.test/api/notifications/status",
        }
        with patch.dict(os.environ, twilio_env):
            with patch("backend.app.notifications.urllib.request.urlopen") as mock_open:
                self.assertIsNone(send_whatsapp("+91 77328 72941", "Outside session"))
                mock_open.assert_not_called()

            response = _twilio_response("SM789")
            with patch("backend.app.notifications.urllib.request.urlopen", return_value=response) as mock_open:
                self.assertEqual(
                    send_whatsapp("+91 77328 72941", "Inside session", session_permitted=True),
                    "SM789",
                )
                payload = parse_qs(mock_open.call_args.args[0].data.decode("utf-8"))
                self.assertEqual(payload["Body"], ["Inside session"])
                self.assertNotIn("ContentSid", payload)

    def test_current_report_offloads_notification_from_event_loop(self):
        main.update_profile(main.ProfileInput(**PROFILE))
        main_thread = threading.current_thread()
        notification_thread = []

        with (
            patch("backend.app.main.get_weather", return_value=fallback_weather()),
            patch("backend.app.main.build_alerts", side_effect=lambda _w, _p, lang="en": _critical_alert(lang)),
            patch("backend.app.main.is_whatsapp_configured", return_value=True),
            patch("backend.app.main._notify_critical_alerts", side_effect=lambda *_args: notification_thread.append(threading.current_thread())),
        ):
            asyncio.run(main.current_report("en"))

        self.assertEqual(len(notification_thread), 1)
        self.assertIsNot(notification_thread[0], main_thread)

    def test_critical_alert_debounced_within_6_hours(self):
        main.update_profile(main.ProfileInput(**PROFILE))
        twilio_env = {
            "TWILIO_ACCOUNT_SID": "AC123",
            "TWILIO_AUTH_TOKEN": "secret",
            "TWILIO_FROM_NUMBER": "whatsapp:+17372508034",
            "TWILIO_CONTENT_SID": "HX123",
            "TWILIO_STATUS_CALLBACK_URL": "https://example.test/api/notifications/status",
        }
        with (
            patch.dict(os.environ, twilio_env),
            patch("backend.app.main.get_weather", return_value=fallback_weather()),
            patch("backend.app.main.build_alerts", side_effect=lambda _w, _p, lang="en": _critical_alert(lang)),
            patch(
                "backend.app.notifications.urllib.request.urlopen",
                side_effect=[_twilio_response("SM-alert-1"), _twilio_response("SM-alert-2")],
            ) as mock_open,
        ):
            first = asyncio.run(main.current_report("en"))
            self.assertTrue(any(a["severity"] == "critical" for a in first["alerts"]))
            self.assertEqual(mock_open.call_count, 1)

            # Second call within 6 hours should not resend
            asyncio.run(main.current_report("en"))
            self.assertEqual(mock_open.call_count, 1)

            # Simulate an alert sent 7 hours ago -> should resend
            old_ts = (datetime.now(timezone.utc) - timedelta(hours=7)).isoformat()
            record_sent_alert("extreme_heat", "farm_01", old_ts)
            asyncio.run(main.current_report("en"))
            self.assertEqual(mock_open.call_count, 2)
            self.assertIsNotNone(get_last_sent_alert_at("extreme_heat", "farm_01"))

    def test_notification_failure_does_not_break_current_report(self):
        main.update_profile(main.ProfileInput(**PROFILE))
        twilio_env = {
            "TWILIO_ACCOUNT_SID": "AC123",
            "TWILIO_AUTH_TOKEN": "secret",
            "TWILIO_FROM_NUMBER": "whatsapp:+17372508034",
            "TWILIO_CONTENT_SID": "HX123",
            "TWILIO_STATUS_CALLBACK_URL": "https://example.test/api/notifications/status",
        }
        with (
            patch.dict(os.environ, twilio_env),
            patch("backend.app.main.get_weather", return_value=fallback_weather()),
            patch("backend.app.main.build_alerts", side_effect=lambda _w, _p, lang="en": _critical_alert(lang)),
            patch("backend.app.notifications.urllib.request.urlopen", side_effect=RuntimeError("boom")),
        ):
            report = asyncio.run(main.current_report("en"))
        self.assertIn("alerts", report)
        self.assertTrue(any(a["severity"] == "critical" for a in report["alerts"]))

    def test_notification_status_and_test_endpoint_auth(self):
        main.update_profile(main.ProfileInput(**PROFILE))
        status_unconfigured = main.notification_status()
        self.assertFalse(status_unconfigured["configured"])

        twilio_env = {
            "TWILIO_ACCOUNT_SID": "AC123",
            "TWILIO_AUTH_TOKEN": "secret",
            "TWILIO_FROM_NUMBER": "whatsapp:+17372508034",
            "TWILIO_CONTENT_SID": "HX123",
            "TWILIO_STATUS_CALLBACK_URL": "https://example.test/api/notifications/status",
            "CROPSENSE_SENSOR_API_KEY": "secret-key",
        }
        response = _twilio_response("SM999")

        with patch.dict(os.environ, twilio_env):
            with self.assertRaises(HTTPException) as err:
                main.send_test_notification(x_sensor_key="wrong", authorization=None, api_key=None)
            self.assertEqual(err.exception.status_code, 401)

            with patch("backend.app.notifications.urllib.request.urlopen", return_value=response):
                result = main.send_test_notification(x_sensor_key="secret-key", authorization=None, api_key=None)
            self.assertTrue(result["sent"])
            self.assertEqual(result["to"], "whatsapp:+917732872941")
            status_after = main.notification_status()
            self.assertTrue(status_after["configured"])
            self.assertIsNotNone(status_after["lastSentAt"])

    def test_failed_delivery_status_restores_alert_eligibility(self):
        sent_at = datetime.now(timezone.utc).isoformat()
        record_sent_alert("extreme_heat", "farm_01", sent_at, message_sid="SM-failed")
        self.assertEqual(get_last_sent_alert_at("extreme_heat", "farm_01"), sent_at)

        self.assertTrue(resolve_notification_status("SM-failed", "failed"))

        self.assertIsNone(get_last_sent_alert_at("extreme_heat", "farm_01"))
        self.assertTrue(resolve_notification_status("SM-failed", "failed"))

    def test_signed_failed_status_callback_restores_alert_eligibility(self):
        callback_url = "https://example.test/api/notifications/status"
        parameters = {"MessageSid": "SM-callback", "MessageStatus": "undelivered"}
        body = urlencode(parameters).encode("utf-8")
        signed_data = callback_url + "".join(key + parameters[key] for key in sorted(parameters))
        digest = hmac.new(b"callback-secret", signed_data.encode("utf-8"), hashlib.sha1)
        signature = base64.b64encode(digest.digest()).decode("ascii")
        scope = {
            "type": "http",
            "method": "POST",
            "scheme": "https",
            "server": ("example.test", 443),
            "path": "/api/notifications/status",
            "raw_path": b"/api/notifications/status",
            "query_string": b"",
            "headers": [(b"x-twilio-signature", signature.encode("ascii"))],
        }

        async def receive():
            return {"type": "http.request", "body": body, "more_body": False}

        async def call_callback():
            return await main.notification_delivery_status(Request(scope, receive))

        sent_at = datetime.now(timezone.utc).isoformat()
        record_sent_alert("extreme_heat", "farm_01", sent_at, message_sid="SM-callback")
        with patch.dict(
            os.environ,
            {
                "TWILIO_AUTH_TOKEN": "callback-secret",
                "TWILIO_STATUS_CALLBACK_URL": callback_url,
            },
        ):
            result = asyncio.run(call_callback())

        self.assertEqual(result, {"received": True})
        self.assertIsNone(get_last_sent_alert_at("extreme_heat", "farm_01"))
