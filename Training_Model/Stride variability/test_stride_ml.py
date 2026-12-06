"""Isolation, data integrity and inference checks for the stride benchmark."""
from __future__ import annotations

import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import joblib
import numpy as np
import pandas as pd
from sklearn.model_selection import StratifiedKFold

sys.path.insert(0, str(Path(__file__).resolve().parent))
import stride_ml_common as common
import train_stride as training
from predict_stride import predict


class StrideMLTests(unittest.TestCase):
    def test_text_provenance_hash_is_newline_independent(self):
        with tempfile.TemporaryDirectory() as temp:
            lf = Path(temp) / "lf.txt"
            crlf = Path(temp) / "crlf.txt"
            lf.write_bytes(b"one\ntwo\n")
            crlf.write_bytes(b"one\r\ntwo\r\n")
            self.assertEqual(training.text_digest(lf), training.text_digest(crlf))
            self.assertNotEqual(common.digest(lf), common.digest(crlf))

    def test_robust_features_match_hand_calculation_and_are_scale_invariant(self):
        peaks = np.array([0., 1, 2, 3, 4, 6, 8, 10])
        result = common.robust_stride_features(peaks)
        self.assertAlmostEqual(result["stride_time_iqr_over_median"], .7)
        self.assertAlmostEqual(result["stride_time_rmssd_over_mean"], np.sqrt(1.5) / (17 / 6))
        self.assertEqual(result, common.robust_stride_features(2 * peaks))
        constant = common.robust_stride_features(np.arange(10, dtype=float))
        self.assertEqual(constant["stride_time_iqr_over_median"], 0)
        self.assertEqual(constant["stride_time_rmssd_over_mean"], 0)

    def test_construction_matching_counts_extras_and_misses_once(self):
        result = common.match_event_times([1.01, 1.5, 2.02, 4.01], [1., 2., 3., 4.])
        self.assertEqual(result["matched_events"], 3)
        self.assertEqual(result["extra_events"], 1)
        self.assertEqual(result["missed_events"], 1)
        self.assertAlmostEqual(result["event_time_mae_s"], .04 / 3)
        self.assertIsNone(common.match_event_times([], [1.])["event_time_mae_s"])

    def test_prepare_rejects_raw_data_inconsistent_with_revision_provenance(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "data"
            local = root / "stride_variability/timing_variation_v3"
            local.mkdir(parents=True)
            shutil.copy2(common.DATA_ROOT / "all_indicators_30day_manifest.csv", root)
            for name in ("plan.json", "validation_report.json"):
                shutil.copy2(common.DATA_ROOT / "stride_variability/timing_variation_v3" / name, local)
            name = "day_01_stride_low_variability.csv"
            (local.parent / name).write_bytes((common.DATA_ROOT / "stride_variability" / name).read_bytes() + b"\n")
            output = Path(temp) / "output"
            with self.assertRaisesRegex(ValueError, "does not match the declared timing revision"):
                training.prepare(output, root)
            self.assertFalse(output.exists())

    def test_fixed_split_balances_and_no_recording_overlap(self):
        rows = pd.read_csv(common.DATA_ROOT / "all_indicators_30day_manifest.csv")
        rows = rows[rows.indicator == "stride_variability"].copy()
        rows["split"] = rows.day_number.map(common.split_for_day)
        self.assertEqual(len(rows), 30)
        for split, group in rows.groupby("split"):
            size = 9 if split == "train" else 3
            self.assertEqual(group.condition.value_counts().to_dict(), {c: size for c in common.CLASSES})
        train = rows[rows.split == "train"]
        for fit, held in StratifiedKFold(3, shuffle=True, random_state=42).split(train, train.condition):
            self.assertFalse(set(train.iloc[fit].file_name) & set(train.iloc[held].file_name))
            self.assertEqual(set(train.iloc[held].condition), set(common.CLASSES))

    def test_features_ignore_filename_and_extra_label_columns(self):
        source = common.DATA_ROOT / "stride_variability/day_01_stride_low_variability.csv"
        expected = common.extract_features(source)
        with tempfile.TemporaryDirectory() as temp:
            fake = Path(temp) / "day_30_high_variability.csv"
            frame = pd.read_csv(source)
            frame["condition"] = "high_variability"
            frame["day_number"] = 30
            frame.to_csv(fake, index=False)
            self.assertEqual(common.extract_features(fake), expected)

    def test_rejects_invalid_timestamps_and_sensor_values(self):
        frame = pd.read_csv(common.DATA_ROOT / "stride_variability/day_01_stride_low_variability.csv")
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "bad.csv"
            for issue in ("duplicate", "gap", "nan", "magnitude", "empty"):
                changed = frame.copy()
                if issue == "duplicate":
                    changed.loc[20, "counter_ms"] = changed.loc[19, "counter_ms"]
                elif issue == "gap":
                    changed = changed.drop(index=20)
                elif issue == "nan":
                    changed.loc[20, "ax_g"] = np.nan
                elif issue == "empty":
                    changed = changed.iloc[:0]
                else:
                    changed.loc[20, "a_mag_g"] += 1
                changed.to_csv(path, index=False)
                with self.subTest(issue=issue), self.assertRaises(ValueError):
                    common.extract_features(path)

    def test_scaler_only_fits_training_and_serialization_preserves_prediction(self):
        rng = np.random.default_rng(42)
        x = rng.normal(size=(18, len(common.FEATURES)))
        y = np.arange(18) % 2
        model = common.make_model("logistic_regression", {"C": 1}).fit(x, y)
        original = model[0].mean_.copy()
        model.predict(np.full((6, len(common.FEATURES)), 1e6))
        np.testing.assert_allclose(original, x.mean(axis=0))
        np.testing.assert_array_equal(model[0].mean_, original)
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "model.joblib"
            joblib.dump(model, path)
            np.testing.assert_allclose(joblib.load(path).predict_proba(x), model.predict_proba(x))

    def test_threshold_can_learn_separation_and_handles_constant_cv(self):
        x = np.zeros((6, len(common.FEATURES)))
        x[:, common.FEATURES.index("stride_time_cv_percent")] = [1, 2, 3, 10, 11, 12]
        y = np.array([0, 0, 0, 1, 1, 1])
        model = common.StrideCVThreshold().fit(x, y)
        np.testing.assert_array_equal(model.predict(x), y)
        x[:, common.FEATURES.index("stride_time_cv_percent")] = 0
        model.fit(x, y)
        self.assertEqual(common.classification_metrics(y, model.predict(x))["accuracy"], .5)

    def test_selection_does_not_read_test_and_evaluation_rejects_modified_selection(self):
        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp)
            rng = np.random.default_rng(42)
            hashes = {}
            for split, first, count in (("train", 1, 18), ("validation", 19, 6)):
                frame = pd.DataFrame(rng.normal(size=(count, len(common.FEATURES))), columns=common.FEATURES)
                frame["label"] = [common.CLASSES[i % 2] for i in range(count)]
                frame["trial_id"] = [f"synthetic_day_{i:02}" for i in range(first, first + count)]
                frame["day_number"] = range(first, first + count)
                frame.to_csv(output / f"{split}_dataset.csv", index=False)
                hashes[split] = common.digest(output / f"{split}_dataset.csv")
            protocol = {"code_sha256": training.code_hashes(), "feature_hashes": hashes,
                        "environment": {}, "selection": "validation only"}
            common.save_json(output / "protocol.json", protocol)
            # No test dataset exists: successful selection proves it is unnecessary.
            with patch.object(training, "MODEL_ORDER", ["dummy", "stride_cv_threshold", "logistic_regression"]), \
                 patch.dict(training.GRIDS, {"logistic_regression": [{"C": 1.0}]}):
                training.select(output)
            selected = json.loads((output / "selection.json").read_text())
            self.assertFalse(selected["test_used"])
            with self.assertRaises(FileExistsError):
                training.select(output)
            selected["selected_model"] = "dummy"
            common.save_json(output / "selection.json", selected)
            with self.assertRaisesRegex(ValueError, "selection changed"):
                training.evaluate(output)

    def test_frozen_data_tampering_is_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp)
            path = output / "train_dataset.csv"
            path.write_text("value\n1\n")
            common.save_json(output / "protocol.json", {"code_sha256": training.code_hashes(),
                "feature_hashes": {"train": common.digest(path)}})
            path.write_text("value\n2\n")
            with self.assertRaisesRegex(ValueError, "Frozen train data changed"):
                training.load_stage(output, ["train"])

    def test_evaluation_uses_frozen_choice_and_refits_only_development_rows(self):
        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp)
            rng = np.random.default_rng(8)
            hashes = {}
            for split, first, count in (("train", 1, 18), ("validation", 19, 6), ("test", 25, 6)):
                frame = pd.DataFrame(rng.normal(size=(count, len(common.FEATURES))), columns=common.FEATURES)
                frame["label"] = [common.CLASSES[i % 2] for i in range(count)]
                frame["trial_id"] = [f"synthetic_day_{i:02}" for i in range(first, first + count)]
                frame["day_number"] = range(first, first + count)
                frame.to_csv(output / f"{split}_dataset.csv", index=False)
                hashes[split] = common.digest(output / f"{split}_dataset.csv")
            common.save_json(output / "protocol.json", {
                "code_sha256": training.code_hashes(), "feature_hashes": hashes,
                "environment": {}, "selection": "validation only"})
            with patch.object(training, "MODEL_ORDER", ["dummy", "stride_cv_threshold", "logistic_regression"]), \
                 patch.dict(training.GRIDS, {"logistic_regression": [{"C": 1.0}]}):
                training.select(output)
                training.evaluate(output)
            report = json.loads((output / "report.json").read_text())
            self.assertEqual(report["selected_model"], "logistic_regression")
            bundle = joblib.load(output / "logistic_regression/final_model.joblib")
            self.assertEqual(bundle["fit_trial_ids"], [f"synthetic_day_{i:02}" for i in range(1, 25)])
            predictions = pd.read_csv(output / "predictions.csv")
            self.assertEqual(predictions.split.value_counts().to_dict(), {"validation": 6, "test": 6})
            self.assertTrue((output / "model_comparison.csv").exists())
            with self.assertRaises(FileExistsError):
                training.evaluate(output)


if __name__ == "__main__":
    unittest.main()
