"""Unit and contract tests for previous-month stride baselines."""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from stride_baseline import (  # noqa: E402
    ALGORITHM_ID,
    add_event_baseline_deltas,
    analyze_recording,
    build_step_events,
    compare_months,
    previous_month,
    summarize_day,
)
from generate_stride_baseline_demo import generate_recording  # noqa: E402


METADATA = {
    "subject_id": "SYN-STRIDE-DEMO-001",
    "source_type": "simulation",
    "protocol_id": "chest_walk_50hz_v1",
    "algorithm_id": ALGORITHM_ID,
    "sensor_position": "chest",
    "sample_rate_hz": 50.0,
}


def events(step_times, step_lengths=None):
    rows = []
    elapsed = 3.0
    for index, step_time in enumerate(step_times, start=1):
        start = elapsed
        elapsed += step_time
        length = step_lengths[index - 1] if step_lengths is not None else None
        rows.append({
            "step_index": index,
            "start_time_s": start,
            "end_time_s": elapsed,
            "event_time_s": elapsed,
            "step_time_s": step_time,
            "step_length_m": length,
            "length_method": "provided_step_length" if length is not None else None,
            "quality": "valid",
        })
    return rows


def daily(day, step_time, step_length=0.6, count=10):
    lengths = [step_length] * count if step_length is not None else None
    return summarize_day(day, events([step_time] * count, lengths), METADATA)


class StepEventTests(unittest.TestCase):
    def test_builds_step_intervals_and_preserves_missing_length(self):
        times = np.arange(0, 10.02, 0.02)
        peaks = [150, 185, 220, 255, 290, 325, 360, 395, 430]
        rows = build_step_events(times, peaks, recovered_peak_indices=[255])
        self.assertEqual(len(rows), 8)
        self.assertAlmostEqual(rows[0]["step_time_s"], 0.7)
        self.assertIsNone(rows[0]["step_length_m"])
        self.assertTrue(rows[2]["end_peak_recovered"])
        self.assertTrue(rows[3]["start_peak_recovered"])

    def test_integrates_trusted_forward_speed_for_length(self):
        times = np.arange(0, 10.02, 0.02)
        speed = np.full_like(times, 1.0)
        peaks = [150, 185, 220, 255, 290, 325, 360, 395, 430]
        rows = build_step_events(times, peaks, forward_speed_mps=speed)
        self.assertAlmostEqual(rows[0]["step_length_m"], 0.7)
        self.assertEqual(rows[0]["length_method"], "integrated_forward_speed")

    def test_rejects_unaligned_or_non_positive_lengths(self):
        times = np.arange(0, 10.02, 0.02)
        peaks = [150, 185, 220, 255, 290, 325, 360, 395, 430]
        with self.assertRaisesRegex(ValueError, "one positive finite"):
            build_step_events(times, peaks, step_lengths_m=[0.6])

    def test_recording_rejects_large_timestamp_gap(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "gap.csv"
            path.write_text(
                "counter_ms,a_mag_g\n0,1.0\n20,1.1\n100,1.0\n",
                encoding="utf-8",
            )
            with self.assertRaisesRegex(ValueError, "sample rate|timestamp gap"):
                analyze_recording(path, "2026-09-01", METADATA)

    def test_demo_recording_supplies_reproducible_length_truth(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "baseline.csv"
            generate_recording(path, "baseline_normal", seed=1234)
            report = analyze_recording(path, "2026-09-01", METADATA)
            self.assertEqual(report["status"], "ready")
            self.assertEqual(report["length_status"], "ready")
            self.assertEqual(report["length_method"], "integrated_forward_speed")
            self.assertGreater(report["valid_step_count"], 70)
            self.assertAlmostEqual(report["mean_step_length_m"], 0.65, delta=0.03)


class DailySummaryTests(unittest.TestCase):
    def test_summarizes_time_and_length_without_confusing_missing_with_zero(self):
        report = daily("2026-09-01", 0.7, 0.61)
        self.assertEqual(report["status"], "ready")
        self.assertEqual(report["length_status"], "ready")
        self.assertAlmostEqual(report["mean_step_time_s"], 0.7)
        self.assertAlmostEqual(report["mean_step_length_m"], 0.61)
        self.assertAlmostEqual(report["mean_stride_time_s"], 1.4)
        self.assertAlmostEqual(report["stride_time_cv_percent"], 0.0)
        self.assertEqual(report["valid_stride_count"], 9)

        no_length = daily("2026-09-02", 0.7, None)
        self.assertEqual(no_length["length_status"], "unavailable")
        self.assertIsNone(no_length["mean_step_length_m"])

    def test_insufficient_steps_do_not_create_daily_metrics(self):
        report = summarize_day(
            "2026-09-01", events([0.7] * 4, [0.6] * 4), METADATA,
        )
        self.assertEqual(report["status"], "insufficient_steps")
        self.assertIsNone(report["mean_step_time_s"])


class MonthlyComparisonTests(unittest.TestCase):
    def test_stride_cv_uses_previous_month_and_returns_signed_difference(self):
        reports = []
        for day in range(1, 8):
            report = daily(f"2026-09-{day:02d}", 0.7, count=10)
            report["stride_time_cv_percent"] = 3.0
            reports.append(report)

        older = daily("2026-08-31", 0.7, count=10)
        older["stride_time_cv_percent"] = 99.0
        reports.append(older)

        current = daily("2026-10-01", 0.75, count=10)
        current["stride_time_cv_percent"] = 2.4
        reports.append(current)

        result = compare_months(reports, "2026-10")
        stride_cv = result["metrics"]["stride_time_cv_percent"]

        self.assertEqual(result["baseline_month"], "2026-09")
        self.assertNotIn("2026-08-31", result["baseline_dates"])
        self.assertEqual(stride_cv["status"], "ready")
        self.assertAlmostEqual(stride_cv["baseline_mean"], 3.0)
        self.assertAlmostEqual(stride_cv["current_mean"], 2.4)
        self.assertAlmostEqual(stride_cv["difference"], -0.6)
        self.assertAlmostEqual(stride_cv["relative_change_percent"], -20.0)

    def test_baseline_reports_supporting_day_and_stride_counts(self):
        reports = [
            daily(f"2026-09-{day:02d}", 0.68 + day * 0.005, count=10)
            for day in range(1, 8)
        ]
        reports.append(daily("2026-10-01", 0.75, count=10))

        result = compare_months(reports, "2026-10")
        stride_cv = result["metrics"]["stride_time_cv_percent"]

        self.assertEqual(stride_cv["baseline_valid_days"], 7)
        self.assertEqual(stride_cv["baseline_valid_steps"], 63)
        self.assertEqual(result["baseline_dates"], [
            f"2026-09-{day:02d}" for day in range(1, 8)
        ])
        self.assertEqual(result["current_dates"], ["2026-10-01"])

    def test_missing_or_non_finite_current_stride_cv_is_unavailable(self):
        for invalid_current_cv in (None, float("nan")):
            with self.subTest(current_stride_cv=invalid_current_cv):
                reports = [
                    daily(f"2026-09-{day:02d}", 0.7, count=10)
                    for day in range(1, 8)
                ]
                current = daily("2026-10-01", 0.75, count=10)
                current["stride_time_cv_percent"] = invalid_current_cv
                reports.append(current)

                result = compare_months(reports, "2026-10")
                stride_cv = result["metrics"]["stride_time_cv_percent"]

                self.assertEqual(result["status"], "partial")
                self.assertEqual(stride_cv["status"], "current_data_unavailable")
                self.assertIsNone(stride_cv["current_mean"])
                self.assertIsNone(stride_cv["difference"])
                self.assertIsNone(stride_cv["relative_change_percent"])

    def test_exact_default_baseline_boundary_is_ready(self):
        reports = [
            daily(
                f"2026-09-{day:02d}",
                0.68 + day * 0.005,
                count=9 if day == 7 else 8,
            )
            for day in range(1, 8)
        ]
        reports.append(daily("2026-10-01", 0.75, count=10))

        result = compare_months(reports, "2026-10")
        stride_cv = result["metrics"]["stride_time_cv_percent"]

        self.assertEqual(result["baseline_month"], "2026-09")
        self.assertEqual(stride_cv["baseline_valid_days"], 7)
        self.assertEqual(stride_cv["baseline_valid_steps"], 50)
        self.assertEqual(stride_cv["status"], "ready")
        self.assertIsNotNone(stride_cv["difference"])

    def test_one_stride_below_default_baseline_is_insufficient(self):
        reports = [
            daily(f"2026-09-{day:02d}", 0.68 + day * 0.005, count=8)
            for day in range(1, 8)
        ]
        reports.append(daily("2026-10-01", 0.75, count=10))

        result = compare_months(reports, "2026-10")
        stride_cv = result["metrics"]["stride_time_cv_percent"]

        self.assertEqual(stride_cv["baseline_valid_days"], 7)
        self.assertEqual(stride_cv["baseline_valid_steps"], 49)
        self.assertEqual(stride_cv["status"], "insufficient_baseline")
        self.assertIsNone(stride_cv["difference"])

    def test_uses_previous_calendar_month_and_equal_day_weighting(self):
        reports = [
            daily("2026-09-01", 0.60, 0.70, count=10),
            daily("2026-09-02", 0.80, 0.50, count=30),
            daily("2026-10-01", 0.77, 0.57, count=10),
            daily("2026-08-31", 5.00, 5.00, count=10),
        ]
        result = compare_months(
            reports, "2026-10", minimum_baseline_days=2,
            minimum_baseline_steps=20,
        )
        self.assertEqual(result["baseline_month"], "2026-09")
        self.assertEqual(result["status"], "ready")
        timing = result["metrics"]["mean_step_time_s"]
        length = result["metrics"]["mean_step_length_m"]
        stride_cv = result["metrics"]["stride_time_cv_percent"]
        self.assertAlmostEqual(timing["baseline_mean"], 0.7)
        self.assertAlmostEqual(timing["difference"], 0.07)
        self.assertAlmostEqual(timing["relative_change_percent"], 10.0)
        self.assertAlmostEqual(length["baseline_mean"], 0.6)
        self.assertAlmostEqual(length["difference"], -0.03)
        self.assertEqual(stride_cv["status"], "ready")
        self.assertAlmostEqual(stride_cv["baseline_mean"], 0.0)

    def test_length_unavailable_produces_partial_timing_comparison(self):
        reports = [daily(f"2026-09-{day:02d}", 0.7, None) for day in range(1, 8)]
        reports.append(daily("2026-10-01", 0.75, None))
        result = compare_months(reports, "2026-10")
        self.assertEqual(result["status"], "partial")
        self.assertEqual(result["metrics"]["mean_step_time_s"]["status"], "ready")
        self.assertEqual(
            result["metrics"]["mean_step_length_m"]["status"],
            "current_data_unavailable",
        )

    def test_insufficient_baseline_is_explicit(self):
        reports = [daily("2026-09-01", 0.7), daily("2026-10-01", 0.8)]
        result = compare_months(reports, "2026-10")
        self.assertEqual(result["status"], "insufficient_baseline")
        self.assertEqual(
            result["metrics"]["mean_step_time_s"]["baseline_valid_days"], 1,
        )

    def test_rejects_mixed_subject_or_processing_metadata(self):
        reports = [daily("2026-09-01", 0.7), daily("2026-10-01", 0.8)]
        reports[1] = reports[1] | {"subject_id": "OTHER"}
        with self.assertRaisesRegex(ValueError, "share complete"):
            compare_months(reports, "2026-10")

    def test_event_deltas_are_descriptive(self):
        reports = [
            daily("2026-09-01", 0.7, 0.6),
            daily("2026-10-01", 0.8, 0.55),
        ]
        comparison = compare_months(
            reports, "2026-10", minimum_baseline_days=1,
            minimum_baseline_steps=5,
        )
        rows = add_event_baseline_deltas(events([0.75], [0.58]), comparison)
        self.assertAlmostEqual(rows[0]["step_time_difference_from_baseline_s"], 0.05)
        self.assertAlmostEqual(rows[0]["step_length_difference_from_baseline_m"], -0.02)
        self.assertNotIn("risk", rows[0])

    def test_january_uses_previous_december(self):
        self.assertEqual(previous_month("2027-01"), "2026-12")


if __name__ == "__main__":
    unittest.main()
