import unittest

from sway_baseline import analyze_reports


def report(day, rms, recording_id="trial"):
    return {
        "subject_id": "TEST-SUBJECT",
        "source_type": "simulation",
        "protocol_id": "test-standing-v1",
        "algorithm_id": "mean_centered_total_acc_rms_v1",
        "acceleration_unit": "g",
        "sample_rate_hz": 50.0,
        "window_seconds": 10,
        "step_seconds": 5,
        "date": f"2026-10-{day:02d}",
        "recording_id": recording_id,
        "windows": [{
            "status": "valid",
            "rms_g": rms,
            "window_start_s": 0.0,
            "window_end_s": 10.0,
        }],
    }


class SwayBaselineTests(unittest.TestCase):
    def test_hand_calculated_baseline(self):
        result = analyze_reports(
            [report(1, 0.01), report(2, 0.03), report(3, 0.04)],
            "2026-10-03",
            minimum_days=2,
        )
        comparison = result["comparison"]

        self.assertEqual(comparison["status"], "ready")
        self.assertAlmostEqual(
            comparison["baseline_median_rms_g"], 0.02
        )
        self.assertAlmostEqual(comparison["difference_g"], 0.02)
        self.assertAlmostEqual(
            comparison["relative_change_percent"], 100.0
        )

    def test_current_and_future_days_are_not_baseline(self):
        result = analyze_reports(
            [
                report(1, 0.01),
                report(2, 0.03),
                report(3, 0.08),
                report(4, 99.0),
            ],
            "2026-10-03",
            minimum_days=2,
        )

        self.assertEqual(
            result["comparison"]["baseline_dates"],
            ["2026-10-01", "2026-10-02"],
        )
        self.assertEqual(len(result["daily"]), 3)

    def test_insufficient_history_returns_no_comparison(self):
        result = analyze_reports(
            [report(1, 0.01), report(2, 0.04)],
            "2026-10-02",
            minimum_days=2,
        )

        self.assertEqual(
            result["comparison"]["status"], "insufficient_baseline"
        )
        self.assertIsNone(result["comparison"]["difference_g"])

    def test_zero_baseline_has_no_percentage_change(self):
        result = analyze_reports(
            [report(1, 0.0), report(2, 0.04)],
            "2026-10-02",
            minimum_days=1,
        )

        self.assertEqual(result["comparison"]["status"], "ready")
        self.assertIsNone(
            result["comparison"]["relative_change_percent"]
        )

    def test_overlapping_windows_are_not_added_twice(self):
        item = report(1, 0.01)
        item["windows"].append({
            "status": "valid",
            "rms_g": 0.02,
            "window_start_s": 5.0,
            "window_end_s": 15.0,
        })

        result = analyze_reports(
            [item], "2026-10-01", minimum_days=1
        )

        self.assertEqual(
            result["daily"][0]["valid_window_support_seconds"],
            15.0,
        )

    def test_duplicate_recordings_are_rejected(self):
        item = report(1, 0.01)

        with self.assertRaises(ValueError):
            analyze_reports([item, item], "2026-10-01")

    def test_different_protocols_are_rejected(self):
        first = report(1, 0.01)
        second = report(2, 0.02)
        second["protocol_id"] = "different-placement"

        with self.assertRaises(ValueError):
            analyze_reports([first, second], "2026-10-02")

    def test_invalid_windows_do_not_become_zero(self):
        item = report(1, 0.01)
        item["windows"][0].update(
            status="unavailable",
            rms_g=None,
        )

        result = analyze_reports(
            [item], "2026-10-01", minimum_days=1
        )

        self.assertIsNone(result["daily"][0]["median_rms_g"])
        self.assertEqual(
            result["comparison"]["status"],
            "current_data_unavailable",
        )


if __name__ == "__main__":
    unittest.main()