import unittest

import pandas as pd

from sleep_data import analytics


class SleepAnalyticsTests(unittest.TestCase):
    def test_build_sleep_session_calculates_documented_sleep_metrics(self):
        start = pd.Timestamp("2026-06-01 22:00:00")
        end = pd.Timestamp("2026-06-02 06:00:00")
        quality = [80, 0, 0, 0, 0, 0, 0, 2, 0, 0, 0, 4]
        events = pd.DataFrame([
            {"timestamp": start, "method": "sleepScore", "value": "0", "device_id": "1", "device_type": "JLSP01"},
            {"timestamp": start + pd.Timedelta(minutes=1), "method": "lightSleepDuration", "value": "300", "device_id": "1", "device_type": "JLSP01"},
            {"timestamp": start + pd.Timedelta(minutes=2), "method": "deepSleepDuration", "value": "120", "device_id": "1", "device_type": "JLSP01"},
            {"timestamp": start + pd.Timedelta(minutes=3), "method": "awakeDuration", "value": "60", "device_id": "1", "device_type": "JLSP01"},
            {"timestamp": start + pd.Timedelta(minutes=4), "method": "heartRateValue", "value": "60", "device_id": "1", "device_type": "JLSP01"},
            {"timestamp": start + pd.Timedelta(minutes=5), "method": "heartRateValue", "value": "64", "device_id": "1", "device_type": "JLSP01"},
            {"timestamp": start + pd.Timedelta(minutes=6), "method": "heartRateValue", "value": "68", "device_id": "1", "device_type": "JLSP01"},
            {"timestamp": start + pd.Timedelta(minutes=7), "method": "heartRateValue", "value": "0", "device_id": "1", "device_type": "JLSP01"},
            {"timestamp": start + pd.Timedelta(minutes=8), "method": "breathValue", "value": "12", "device_id": "1", "device_type": "JLSP01"},
            {"timestamp": start + pd.Timedelta(minutes=9), "method": "breathValue", "value": "14", "device_id": "1", "device_type": "JLSP01"},
            {"timestamp": start + pd.Timedelta(minutes=10), "method": "breathValue", "value": "16", "device_id": "1", "device_type": "JLSP01"},
            {"timestamp": end, "method": "sleepScore", "value": "80", "device_id": "1", "device_type": "JLSP01"},
            {"timestamp": end + pd.Timedelta(seconds=30), "method": "sleepQualityAnalysis", "value": str(quality), "device_id": "1", "device_type": "JLSP01"},
        ])

        sessions = analytics.build_sleep_sessions(events)

        self.assertEqual(len(sessions), 1)
        session = sessions[0]
        self.assertEqual(session["sleep_duration_min"], 420.0)
        self.assertEqual(session["sleep_efficiency"], 87.5)
        self.assertEqual(session["avg_heart_rate"], 64.0)
        self.assertEqual(session["avg_respiratory_rate"], 14.0)
        self.assertEqual(session["bed_exit_count"], 2)
        self.assertEqual(session["apnea_count"], 4)

    def test_bed_exit_fallback_counts_get_into_bed_zero_events(self):
        session = pd.DataFrame([
            {"method": "getIntoBed", "value": "1"},
            {"method": "getIntoBed", "value": "0"},
            {"method": "getIntoBed", "value": "0"},
        ])

        self.assertEqual(analytics.count_bed_exits(session), 2)

    def test_average_ignores_zero_and_missing_values(self):
        session = pd.DataFrame([
            {"method": "heartRateValue", "value": "60"},
            {"method": "heartRateValue", "value": "0"},
            {"method": "heartRateValue", "value": "invalid"},
            {"method": "heartRateValue", "value": "66"},
        ])

        self.assertEqual(analytics.get_average_value(session, "heartRateValue"), 63.0)

    def test_invalid_quality_payload_is_not_used(self):
        self.assertIsNone(analytics.parse_sleep_quality_analysis("[80, 1]"))
        self.assertIsNone(analytics.parse_sleep_quality_analysis("not a list"))


if __name__ == "__main__":
    unittest.main()
