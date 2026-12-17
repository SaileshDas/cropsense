import asyncio
import os
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from backend.app import main
from backend.app.database import database_mode, get_irrigation_skip_summary, log_irrigation_decision
from backend.app.predictions import estimate_water_saved
from backend.app.weather import fallback_weather


PROFILE = {
    "farmer": {
        "name": "Asha Rao",
        "phone": "+91 90000 11111",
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
        "area": 2.0,
        "areaUnit": "acres",
        "crop": "Ragi",
        "cropStage": "Vegetative",
        "soilType": "Sandy loam",
        "irrigationType": "Drip",
    },
}


class WaterSavedTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        env = patch.dict(
            os.environ,
            {
                "CROPSENSE_DB_PATH": os.path.join(self.temp_dir.name, "water.sqlite3"),
                "DATABASE_URL": "",
                "POSTGRES_URL": "",
            },
        )
        env.start()
        self.addCleanup(env.stop)
        self.assertEqual(database_mode(), "sqlite")
        main._weather_cache = None
        main._weather_cache_until = None
        main._weather_cache_key = None

    def test_decision_log_throttles_to_one_row_per_hour_per_change(self):
        t0 = datetime(2026, 12, 17, 6, 0, tzinfo=timezone.utc)
        self.assertTrue(log_irrigation_decision("farm_01", "skip", t0.isoformat()))
        # Same decision -> not logged
        self.assertFalse(log_irrigation_decision("farm_01", "skip", (t0 + timedelta(hours=2)).isoformat()))
        # Decision change within 1 hour -> not logged
        self.assertFalse(log_irrigation_decision("farm_01", "irrigate", (t0 + timedelta(minutes=30)).isoformat()))
        # Decision change after 1 hour -> logged
        self.assertTrue(log_irrigation_decision("farm_01", "irrigate", (t0 + timedelta(minutes=65)).isoformat()))
        # Change back to skip after another hour -> logged
        self.assertTrue(log_irrigation_decision("farm_01", "skip", (t0 + timedelta(minutes=130)).isoformat()))

        skip_count, since_date = get_irrigation_skip_summary("farm_01")
        self.assertEqual(skip_count, 2)
        self.assertEqual(since_date, t0.isoformat())

    def test_estimate_water_saved_computation(self):
        estimate = estimate_water_saved(2, PROFILE["farm"], "2026-12-17T06:00:00+00:00", "en")
        # 2 skips * (2.0 acres * 4046.86 m2/acre) * 15 mm = 242811.6 -> 242812 litres
        self.assertEqual(estimate["liters"], 242812)
        self.assertTrue(estimate["isEstimate"])
        self.assertIn("Drip", estimate["basis"])
        self.assertEqual(estimate["sinceDate"], "2026-12-17T06:00:00+00:00")

    def test_current_report_includes_water_saved_estimate(self):
        main.update_profile(main.ProfileInput(**PROFILE))
        with patch("backend.app.main.get_weather", return_value=fallback_weather()):
            report = asyncio.run(main.current_report("en"))
        water_saved = report["irrigation"].get("waterSavedEstimate")
        self.assertIsNotNone(water_saved)
        self.assertTrue(water_saved["isEstimate"])
        self.assertGreater(water_saved["liters"], 0)
        self.assertIsNotNone(water_saved["sinceDate"])
