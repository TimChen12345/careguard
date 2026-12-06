"""Structural and construction-marker checks; no classifier evaluation."""
import io
import json
import sys
import unittest
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import revise_timing as revision


class TimingRevisionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan = json.loads((revision.HERE / "plan.json").read_text())
        cls.report = json.loads((revision.HERE / "validation_report.json").read_text())

    def test_every_file_reproduces_exactly_and_keeps_time_axes(self):
        with zipfile.ZipFile(revision.HERE / "original_csvs.zip") as archive:
            for record in self.plan["recordings"]:
                with self.subTest(file=record["file"]):
                    source = archive.read(record["file"])
                    self.assertEqual(revision.sha(source), record["original_sha256"])
                    original = pd.read_csv(io.BytesIO(source))
                    transformed = revision.transform(original, record)
                    self.assertEqual(revision.csv_bytes(transformed), (revision.DATA / record["file"]).read_bytes())
                    np.testing.assert_array_equal(original[["elapsed_s", "counter_ms"]], transformed[["elapsed_s", "counter_ms"]])
                    self.assertEqual(original.columns.tolist(), transformed.columns.tolist())
                    self.assertEqual(len(transformed), 1001)
                    self.assertTrue(np.isfinite(transformed.to_numpy()).all())
                    np.testing.assert_allclose(transformed.a_mag_g, np.linalg.norm(transformed[revision.AXES[:3]], axis=1), atol=2e-8, rtol=0)

    def test_reference_events_are_ordered_and_outside_refractory_ambiguity(self):
        for record in self.plan["recordings"]:
            reference = np.asarray(record["reference_waveform_markers_s"])
            self.assertEqual(len(reference), 28)
            self.assertTrue(np.all(np.diff(reference) > .52))
            self.assertAlmostEqual(np.diff(reference).mean(), .7)
            self.assertGreater(reference[0], 0)
            self.assertLess(reference[-1], 20)

    def test_existing_detector_recovers_constructed_events_in_fixed_analysis_interval(self):
        for record in self.plan["recordings"]:
            metrics, detected = revision.measurement(pd.read_csv(revision.DATA / record["file"]), record["file"])
            reference = np.asarray(record["reference_waveform_markers_s"])
            # Use the unchanged detector's pre-existing 3 s / 1 s trim.
            # Day 24 and 30 contain an extra endpoint peak at 19.76 s;
            # preserve/report it rather than retuning the signals to remove it.
            detected = detected[(detected >= 3) & (detected <= 19)]
            reference = reference[(reference >= 3) & (reference <= 19)]
            self.assertEqual(len(detected), len(reference), record["file"])
            # 50 Hz quantization plus moving-average peak displacement tolerance.
            np.testing.assert_allclose(detected, reference, atol=.04, rtol=0)
            self.assertEqual(metrics.quality, "OK")
            self.assertGreater(metrics.stride_time_cv_percent, .1)

    def test_same_seed_reproduces_frozen_timing_draw_without_signal_feedback(self):
        for record in self.plan["recordings"]:
            replay = revision.timing_plan(record["day"], record["condition"])
            self.assertEqual(replay["target_knots_s"], record["target_knots_s"])


if __name__ == "__main__":
    unittest.main()
