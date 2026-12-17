import asyncio
import os
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock, patch
from urllib.error import URLError

from fastapi import HTTPException

from backend.app import main
from backend.app.database import get_last_sent_alert_at, record_sent_alert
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
        }
        response = MagicMock()
        response.status = 201
        response.__enter__.return_value = response

        with patch.dict(os.environ, twilio_env):
            with patch("backend.app.notifications.urllib.request.urlopen", return_value=response) as mock_open:
                self.assertTrue(send_whatsapp("+91 77328 72941", "Water crop today"))
                req = mock_open.call_args.args[0]
                self.assertEqual(req.full_url, "https://api.twilio.com/2010-04-01/Accounts/AC123/Messages.json")
                self.assertIn(b"To=whatsapp%3A%2B917732872941", req.data)

            with patch("backend.app.notifications.urllib.request.urlopen", side_effect=URLError("network down")):
                self.assertFalse(send_whatsapp("+91 77328 72941", "Water crop today"))

    def test_critical_alert_debounced_within_6_hours(self):
        main.update_profile(main.ProfileInput(**PROFILE))
        twilio_env = {
            "TWILIO_ACCOUNT_SID": "AC123",
            "TWILIO_AUTH_TOKEN": "secret",
            "TWILIO_FROM_NUMBER": "whatsapp:+17372508034",
        }
        response = MagicMock()
        response.status = 201
        response.__enter__.return_value = response

        with (
            patch.dict(os.environ, twilio_env),
            patch("backend.app.main.get_weather", return_value=fallback_weather()),
            patch("backend.app.main.build_alerts", side_effect=lambda _w, _p, lang="en": _critical_alert(lang)),
            patch("backend.app.notifications.urllib.request.urlopen", return_value=response) as mock_open,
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
            "CROPSENSE_SENSOR_API_KEY": "secret-key",
        }
        response = MagicMock()
        response.status = 201
        response.__enter__.return_value = response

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
