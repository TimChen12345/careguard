import csv
import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

import numpy as np

from export_sway_report import main as export_main
from sway_intensity import calculate_window


def make_standing_data(rms_g=0.01, seconds=10, sample_hz=50):
    """Mathematical fixture with a known centred acceleration RMS."""
    count = int(seconds * sample_hz)
    time = np.arange(count, dtype=float) / sample_hz

    acc = np.zeros((count, 3))
    acc[:, 0] = np.where(np.arange(count) % 2 == 0, rms_g, -rms_g)
    acc[:, 2] = 1.0

    return time, acc


class SwayWindowTests(unittest.TestCase):
    def setUp(self):
        self.time, self.acc = make_standing_data()

    def assess(self, time=None, acc=None, **overrides):
        options = {
            "start_s": 0.0,
            "known_standing": True,
            "low_threshold_g": 0.03,
            "high_threshold_g": 0.06,
        }
        options.update(overrides)

        return calculate_window(self.time if time is None else time, self.acc if acc is None else acc, **options)

    def assert_unavailable(self, result, reason):
        self.assertEqual(result["status"], "unavailable")
        self.assertEqual(result["reason"], reason)
        self.assertIsNone(result["rms_g"])
        self.assertIsNone(result["level"])

    def test_low_medium_high(self):
        cases = [
            (0.01, "LOW"),
            (0.045, "MEDIUM"),
            (0.08, "HIGH"),
        ]

        for expected_rms, expected_level in cases:
            with self.subTest(level=expected_level):
                time, acc = make_standing_data(expected_rms)
                result = self.assess(time, acc)

                self.assertEqual(result["status"], "valid")
                self.assertEqual(result["level"], expected_level)
                self.assertAlmostEqual(result["rms_g"], expected_rms, places=12)
                self.assertEqual(result["samples"], 500)

    def test_exact_threshold_boundaries(self):
        # Binary fractions avoid decimal floating-point boundary ambiguity.
        low, high = 0.03125, 0.0625

        for rms, expected in [(low, "MEDIUM"), (high, "HIGH")]:
            with self.subTest(rms=rms):
                time, acc = make_standing_data(rms)
                result = self.assess(time, acc, low_threshold_g=low, high_threshold_g=high)
                self.assertEqual(result["rms_g"], rms)
                self.assertEqual(result["level"], expected)

    def test_constant_signal_has_zero_rms(self):
        acc = np.tile([0.0, 0.0, 1.0], (500, 1))
        result = self.assess(acc=acc)

        self.assertEqual(result["status"], "valid")
        self.assertEqual(result["rms_g"], 0.0)
        self.assertEqual(result["level"], "LOW")

    def test_constant_bias_does_not_change_rms(self):
        first = self.assess()
        second = self.assess(acc=self.acc + [0.1, -0.2, 0.3])

        self.assertAlmostEqual(first["rms_g"], second["rms_g"], places=12)
        self.assertEqual(first["level"], second["level"])

    def test_fixed_axis_rotation_preserves_total_rms(self):
        rotation = np.array([
            [0.0, -1.0, 0.0],
            [1.0, 0.0, 0.0],
            [0.0, 0.0, 1.0],
        ])
        first = self.assess()
        second = self.assess(acc=self.acc @ rotation.T)

        self.assertAlmostEqual(first["rms_g"], second["rms_g"], places=12)

    def test_standing_must_be_confirmed(self):
        for standing in [False, None]:
            with self.subTest(standing=standing):
                result = self.assess(known_standing=standing)

                self.assertEqual(result["status"], "not_assessed")
                self.assertEqual(result["reason"], "standing_not_confirmed")

                self.assertIsNone(result["rms_g"])
                self.assertIsNone(result["level"])

    def test_incomplete_window_is_unavailable(self):
        result = self.assess(self.time[:400], self.acc[:400])
        self.assert_unavailable(result, "incomplete_window")

    def test_empty_window_is_unavailable(self):
        result = self.assess(np.array([]), np.empty((0, 3)))
        self.assert_unavailable(result, "insufficient_samples")

    def test_insufficient_sample_coverage_is_unavailable(self):
        keep = np.ones(500, dtype=bool)
        keep[5::10] = False

        result = self.assess(self.time[keep], self.acc[keep])
        self.assert_unavailable(result, "insufficient_samples")

    def test_small_isolated_missing_sample_is_allowed(self):
        keep = np.ones(500, dtype=bool)
        keep[250] = False

        result = self.assess(self.time[keep], self.acc[keep])

        self.assertEqual(result["status"], "valid")
        self.assertEqual(result["samples"], 499)

    def test_large_timestamp_gap_is_unavailable(self):
        keep = np.ones(500, dtype=bool)
        keep[250:254] = False

        result = self.assess(self.time[keep], self.acc[keep])
        self.assert_unavailable(result, "timestamp_gap")

    def test_duplicate_or_backwards_timestamps_are_unavailable(self):
        for bad_timestamp in [self.time[199], self.time[199] - 0.01,]:
            with self.subTest(timestamp=bad_timestamp):
                time = self.time.copy()
                time[200] = bad_timestamp

                result = self.assess(time=time)
                self.assert_unavailable(result, "invalid_timestamp_order")

    def test_non_finite_acceleration_is_unavailable(self):
        for value in [np.nan, np.inf]:
            with self.subTest(value=value):
                acc = self.acc.copy()
                acc[100, 0] = value

                result = self.assess(acc=acc)
                self.assert_unavailable(result, "non_finite_data")

    def test_non_finite_timestamp_is_unavailable(self):
        time = self.time.copy()
        time[100] = np.nan

        result = self.assess(time=time)
        self.assert_unavailable(result, "non_finite_data")

    def test_unexpected_sampling_rate_is_unavailable(self):
        time, acc = make_standing_data(sample_hz=55)
        result = self.assess(time, acc)

        self.assert_unavailable(result, "unexpected_sampling_rate")

    def test_invalid_acceleration_shape_is_rejected(self):
        with self.assertRaises(ValueError):
            self.assess(acc=np.zeros((500, 2)))

    def test_invalid_thresholds_are_rejected(self):
        cases = [
            (0.0, 0.06),
            (-0.01, 0.06),
            (0.06, 0.03),
            (0.03, 0.03),
            (np.nan, 0.06),
            (0.03, np.inf),
        ]

        for low, high in cases:
            with self.subTest(low=low, high=high):
                with self.assertRaises(ValueError):
                    self.assess(low_threshold_g=low, high_threshold_g=high)

    def test_invalid_timing_parameters_are_rejected(self):
        for options in [
            {"sample_hz": 0},
            {"window_s": 0},
            {"start_s": np.nan},
        ]:
            with self.subTest(options=options):
                with self.assertRaises(ValueError):
                    self.assess(**options)

    def test_only_requested_window_is_used(self):
        time, acc = make_standing_data(seconds=20)
        _, high_acc = make_standing_data(rms_g=0.08)
        acc[500:] = high_acc

        first = self.assess(time, acc, start_s=0.0)
        second = self.assess(time, acc, start_s=10.0)

        self.assertEqual(first["level"], "LOW")
        self.assertEqual(second["level"], "HIGH")
        self.assertEqual(first["samples"], 500)
        self.assertEqual(second["samples"], 500)

    def test_result_is_json_serializable(self):
        result = self.assess()
        encoded = json.dumps(result, allow_nan=False)
        decoded = json.loads(encoded)

        self.assertEqual(decoded["status"], "valid")
        self.assertEqual(decoded["level"], "LOW")


class SwayExportTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)

        self.root = Path(directory.name)
        self.recording = self.root / "standing.csv"
        self.output = self.root / "report.json"

    def write_recording(self, count=1000, duplicate=False):
        with self.recording.open("w", encoding="utf-8", newline="") as handle:

            writer = csv.writer(handle)
            writer.writerow([
                "counter_ms",
                "ax_g", "ay_g", "az_g",
                "gx_lsb", "gy_lsb", "gz_lsb",
            ])

            for index in range(count):
                counter = index * 20
                if duplicate and index == 250:
                    counter = 249 * 20

                acceleration = 0.01 if index % 2 == 0 else -0.01

                writer.writerow([counter, acceleration, 0, 1, 0, 0, 0])

    def run_export(self, low="0.03", high="0.06", standing=True):
        argv = [
            "export_sway_report.py",
            "--recording", str(self.recording),
            "--date", "2026-10-01",
            "--subject-id", "TEST-SUBJECT",
            "--source-type", "simulation",
            "--low-threshold-g", low,
            "--high-threshold-g", high,
            "--output", str(self.output),
        ]
        if standing:
            argv.append("--standing")

        with (patch.object(sys, "argv", argv), redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO())):

            export_main()

    def test_twenty_seconds_exports_three_windows(self):
        self.write_recording()
        self.run_export()

        report = json.loads(self.output.read_text(encoding="utf-8"))

        self.assertEqual(report["subject_id"], "TEST-SUBJECT")
        self.assertEqual(report["source_type"], "simulation")
        self.assertEqual(len(report["windows"]), 3)
        self.assertEqual([row["window_start_s"] for row in report["windows"]], [0.0, 5.0, 10.0])

        for row in report["windows"]:
            self.assertEqual(row["status"], "valid")
            self.assertEqual(row["level"], "LOW")
            self.assertAlmostEqual(row["rms_g"], 0.01, places=12)

    def test_short_recording_exports_no_complete_windows(self):
        self.write_recording(count=100)
        self.run_export()

        report = json.loads(self.output.read_text(encoding="utf-8"))
        self.assertEqual(report["windows"], [])

    def test_short_recording_still_rejects_invalid_thresholds(self):
        self.write_recording(count=100)

        for low, high in [
            ("-1", "0.06"),
            ("0.07", "0.06"),
            ("nan", "0.06"),
            ("0.03", "inf"),
        ]:
            with self.subTest(low=low, high=high):
                with self.assertRaises(SystemExit) as error:
                    self.run_export(low=low, high=high)

                self.assertEqual(error.exception.code, 2)
                self.assertFalse(self.output.exists())

    def test_standing_confirmation_is_required(self):
        self.write_recording()

        with self.assertRaises(SystemExit) as error:
            self.run_export(standing=False)

        self.assertEqual(error.exception.code, 2)
        self.assertFalse(self.output.exists())

    def test_existing_output_is_not_overwritten(self):
        self.write_recording()
        self.output.write_text("keep this file", encoding="utf-8")

        with self.assertRaises(SystemExit):
            self.run_export()

        self.assertEqual(self.output.read_text(encoding="utf-8"), "keep this file")

    def test_duplicate_recording_timestamps_are_rejected(self):
        self.write_recording(duplicate=True)

        with self.assertRaises(SystemExit):
            self.run_export()

        self.assertFalse(self.output.exists())


if __name__ == "__main__":
    unittest.main()