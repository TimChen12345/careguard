"""Regression checks for the packaged synthetic sway demonstration."""
import hashlib
import json
import unittest
from collections import Counter
from datetime import date, timedelta
from pathlib import Path

import numpy as np

from analyze_sway import read_data
from sway_baseline import analyze_reports
from sway_intensity import calculate_window


ROOT = Path(__file__).resolve().parent / "results/baseline"
CONDITIONS = ("low_sway", "medium_sway", "high_sway")


def load_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


class SwayResultsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.manifest = load_json(ROOT / "generation_manifest.json")
        cls.records = cls.manifest["records"]
        cls.summary = load_json(ROOT / "summary.json")

    def assert_json_close(self, actual, expected):
        if isinstance(expected, dict):
            self.assertEqual(set(actual), set(expected))
            for key in expected:
                self.assert_json_close(actual[key], expected[key])
        elif isinstance(expected, list):
            self.assertEqual(len(actual), len(expected))
            for left, right in zip(actual, expected):
                self.assert_json_close(left, right)
        elif isinstance(expected, float):
            self.assertAlmostEqual(actual, expected, places=9)
        else:
            self.assertEqual(actual, expected)

    def report_path(self, record):
        filename = f"{record['period']}_{record['date']}.json"

        if record["period"] == "baseline":
            return ROOT / "baseline_inputs" / filename

        return (
            ROOT / "scenarios" / record["condition"]
            / "inputs" / filename
        )

    def test_dataset_inventory_and_hashes(self):
        baseline = [
            row for row in self.records if row["period"] == "baseline"
        ]
        current = [
            row for row in self.records if row["period"] == "current"
        ]

        self.assertEqual(len(baseline), 30)
        self.assertEqual(len(current), 3)

        self.assertEqual(
            Counter(row["condition"] for row in baseline),
            Counter({condition: 10 for condition in CONDITIONS}),
        )
        self.assertEqual(
            Counter(row["condition"] for row in current),
            Counter({condition: 1 for condition in CONDITIONS}),
        )

        expected_dates = {
            (date(2026, 9, 1) + timedelta(days=index)).isoformat()
            for index in range(30)
        }
        self.assertEqual(
            {row["date"] for row in baseline}, expected_dates
        )
        self.assertEqual(
            {row["date"] for row in current}, {"2026-10-01"}
        )

        # No exact file or random-seed reuse across the 33 recordings.
        self.assertEqual(
            len({row["sha256"] for row in self.records}), 33
        )
        self.assertEqual(
            len({row["seed"] for row in self.records}), 33
        )

        for record in self.records:
            with self.subTest(file=record["file_name"]):
                path = ROOT / record["file_name"]
                actual_hash = hashlib.sha256(path.read_bytes()).hexdigest()
                self.assertEqual(actual_hash, record["sha256"])

    def test_saved_windows_match_raw_signals(self):
        for record in self.records:
            with self.subTest(file=record["file_name"]):
                time, acc, _, rate, invalid, duplicates, backwards = (
                    read_data(ROOT / record["file_name"])
                )
                self.assertEqual((invalid, duplicates, backwards), (0, 0, 0))
                self.assertEqual(len(time), 1001)
                self.assertAlmostEqual(rate, 50.0)
                np.testing.assert_allclose(
                    np.diff(time), 0.02, rtol=0, atol=1e-10
                )

                saved = load_json(self.report_path(record))
                self.assertEqual(len(saved["windows"]), 3)
                self.assertEqual(
                    saved["subject_id"], self.manifest["subject_id"]
                )
                self.assertEqual(saved["date"], record["date"])

                for window in saved["windows"]:
                    recalculated = calculate_window(
                        time,
                        acc,
                        start_s=window["window_start_s"],
                        known_standing=True,
                        low_threshold_g=saved["thresholds_g"]["low"],
                        high_threshold_g=saved["thresholds_g"]["high"],
                        sample_hz=saved["sample_rate_hz"],
                        window_s=saved["window_seconds"],
                    )
                    self.assert_json_close(recalculated, window)

    def test_each_scenario_uses_same_reference(self):
        reference_paths = sorted(
            (ROOT / "baseline_inputs").glob("*.json")
        )
        self.assertEqual(len(reference_paths), 30)

        for condition in CONDITIONS:
            inputs = ROOT / "scenarios" / condition / "inputs"
            self.assertEqual(len(list(inputs.glob("*.json"))), 31)

            for path in reference_paths:
                self.assertEqual(
                    load_json(inputs / path.name),
                    load_json(path),
                )

    def test_saved_comparisons_recompute(self):
        expected_dates = [
            (date(2026, 9, 1) + timedelta(days=index)).isoformat()
            for index in range(30)
        ]

        for condition in CONDITIONS:
            with self.subTest(condition=condition):
                scenario = ROOT / "scenarios" / condition
                reports = [
                    load_json(path)
                    for path in sorted((scenario / "inputs").glob("*.json"))
                ]
                recalculated = analyze_reports(
                    reports,
                    current_date="2026-10-01",
                    lookback_days=30,
                    minimum_days=30,
                )
                saved = load_json(
                    scenario / "comparison_20261001.json"
                )
                self.assert_json_close(recalculated, saved)

                comparison = recalculated["comparison"]
                self.assertEqual(comparison["status"], "ready")
                self.assertEqual(comparison["baseline_dates"], expected_dates)
                self.assertTrue(comparison["baseline_is_full_window"])
                self.assertNotIn(
                    "2026-10-01", comparison["baseline_dates"]
                )

    def test_constructed_scenario_bands(self):
        # Fixture consistency only, not independent classification accuracy.
        expected_levels = {
            "low_sway": "LOW",
            "medium_sway": "MEDIUM",
            "high_sway": "HIGH",
        }

        for condition, expected in expected_levels.items():
            report = load_json(
                ROOT / "scenarios" / condition
                / "inputs/current_2026-10-01.json"
            )
            self.assertEqual(
                [row["level"] for row in report["windows"]],
                [expected] * 3,
            )
            self.assertTrue(
                all(row["status"] == "valid" for row in report["windows"])
            )

    def test_summary_matches_scenario_results(self):
        self.assertEqual(len(self.summary["current_scenarios"]), 3)

        for entry in self.summary["current_scenarios"]:
            condition = entry["constructed_condition"]
            saved = load_json(
                ROOT / "scenarios" / condition
                / "comparison_20261001.json"
            )
            report = load_json(
                ROOT / "scenarios" / condition
                / "inputs/current_2026-10-01.json"
            )

            comparison_fields = {
                key: value for key, value in entry.items()
                if key not in ("constructed_condition", "window_levels")
            }
            self.assert_json_close(
                comparison_fields, saved["comparison"]
            )
            self.assertEqual(
                entry["window_levels"],
                dict(Counter(row["level"] for row in report["windows"])),
            )


if __name__ == "__main__":
    unittest.main()