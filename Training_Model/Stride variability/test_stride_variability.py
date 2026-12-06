from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np
import pandas as pd


SCRIPT_DIR = Path(__file__).resolve().parent

if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from stride_variability import (
    DetectionResult,
    analyse_file,
    calculate_stride_metrics,
    walking_files,
)


REPO_ROOT = SCRIPT_DIR.parent.parent

IMU_DIR = (
    REPO_ROOT
    / "Data"
    / "Real"
    / "IMU"
    / "imu_logs"
)


class StrideMetricAcceptanceTests(unittest.TestCase):

    def _calculate_from_peak_times(
        self,
        peak_times: list[float],
    ):
        times_s = np.arange(0.0, 12.02, 0.02)
        peak_indices = np.asarray(
            [int(round(value / 0.02)) for value in peak_times],
            dtype=int,
        )
        detection = DetectionResult(
            base_peaks=peak_indices,
            final_peaks=peak_indices,
            recovered_peaks=np.asarray([], dtype=int),
            smoothed_signal=np.zeros_like(times_s),
            base_threshold=0.0,
            recovery_threshold=0.0,
            median_step_interval_s=0.7,
        )
        return calculate_stride_metrics(
            "acceptance.csv",
            times_s,
            detection,
        )

    def test_calculates_cv_from_population_stride_statistics(self):
        peak_times = [3.0, 3.6, 4.3, 5.0, 5.8, 6.5, 7.3, 8.0]
        result = self._calculate_from_peak_times(peak_times)
        expected_strides = np.asarray(peak_times[2:]) - np.asarray(peak_times[:-2])
        expected_mean = float(np.mean(expected_strides))
        expected_std = float(np.std(expected_strides))

        self.assertEqual(result.valid_stride_count, 6)
        self.assertEqual(result.quality, "OK")
        self.assertAlmostEqual(result.mean_stride_time_s, expected_mean)
        self.assertAlmostEqual(result.stride_time_std_s, expected_std)
        self.assertAlmostEqual(
            result.stride_time_cv_percent,
            expected_std / expected_mean * 100.0,
        )

    def test_exactly_five_stride_intervals_are_accepted(self):
        result = self._calculate_from_peak_times(
            [3.0, 3.7, 4.4, 5.1, 5.8, 6.5, 7.2],
        )

        self.assertEqual(result.valid_stride_count, 5)
        self.assertEqual(result.quality, "OK")
        self.assertTrue(np.isfinite(result.stride_time_cv_percent))

    def test_four_stride_intervals_are_marked_insufficient(self):
        result = self._calculate_from_peak_times(
            [3.0, 3.7, 4.4, 5.1, 5.8, 6.5],
        )

        self.assertEqual(result.valid_stride_count, 4)
        self.assertEqual(result.quality, "INSUFFICIENT_STRIDES")

    def test_no_stride_intervals_do_not_create_numeric_metrics(self):
        result = self._calculate_from_peak_times([3.0, 3.7])

        self.assertEqual(result.valid_stride_count, 0)
        self.assertEqual(result.quality, "INSUFFICIENT_STRIDES")
        self.assertTrue(np.isnan(result.mean_stride_time_s))
        self.assertTrue(np.isnan(result.stride_time_std_s))
        self.assertTrue(np.isnan(result.stride_time_cv_percent))


class StrideVariabilityTests(unittest.TestCase):

    @classmethod
    def setUpClass(cls) -> None:
        cls.files = walking_files(IMU_DIR)

        cls.results = {
            path.name: analyse_file(path)
            for path in cls.files
        }

    def test_expected_walking_file_count(self) -> None:
        self.assertEqual(
            len(self.files),
            14,
        )

    def test_all_files_have_valid_results(self) -> None:
        for name, result in self.results.items():
            with self.subTest(file=name):
                self.assertEqual(
                    result.quality,
                    "OK",
                )

                self.assertGreaterEqual(
                    result.valid_stride_count,
                    5,
                )

                self.assertTrue(
                    np.isfinite(
                        result.mean_stride_time_s
                    )
                )

                self.assertTrue(
                    np.isfinite(
                        result.stride_time_std_s
                    )
                )

                self.assertTrue(
                    np.isfinite(
                        result.stride_time_cv_percent
                    )
                )

                self.assertGreater(
                    result.mean_stride_time_s,
                    0.0,
                )

                self.assertGreaterEqual(
                    result.stride_time_std_s,
                    0.0,
                )

                self.assertGreater(
                    result.stride_time_cv_percent,
                    0.0,
                )

    def test_recovery_is_selective(self) -> None:
        recovery_files = {
            name: result.recovered_peaks
            for name, result in self.results.items()
            if result.recovered_peaks > 0
        }

        self.assertEqual(
            recovery_files,
            {
                "walking_normal_4.csv": 1,
            },
        )

    def test_walking_normal_4_regression(self) -> None:
        result = self.results[
            "walking_normal_4.csv"
        ]

        self.assertEqual(
            result.recovered_peaks,
            1,
        )

        self.assertAlmostEqual(
            result.mean_stride_time_s,
            1.1836,
            places=3,
        )

        self.assertAlmostEqual(
            result.stride_time_cv_percent,
            3.3654,
            places=2,
        )

        self.assertLessEqual(
            result.max_stride_time_s,
            1.34 + 1e-9,
        )

    def test_straight_walk_60s_regression(self) -> None:
        result = self.results[
            "StraightWalk_60s.csv"
        ]

        self.assertEqual(
            result.recovered_peaks,
            0,
        )

        self.assertEqual(
            result.valid_stride_count,
            83,
        )

        self.assertAlmostEqual(
            result.mean_stride_time_s,
            1.3178,
            places=3,
        )

        self.assertAlmostEqual(
            result.stride_time_cv_percent,
            2.4933,
            places=2,
        )

    def test_stride_ranges_are_plausible_for_dataset(
        self,
    ) -> None:
        for name, result in self.results.items():
            with self.subTest(file=name):
                self.assertGreaterEqual(
                    result.min_stride_time_s,
                    1.0,
                )

                self.assertLessEqual(
                    result.max_stride_time_s,
                    1.5,
                )

    def _write_temp_csv(
        self,
        frame: pd.DataFrame,
    ) -> Path:
        temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(temp_dir.cleanup)

        path = Path(temp_dir.name) / "input.csv"

        frame.to_csv(
            path,
            index=False,
        )

        return path

    def test_missing_acceleration_column_is_rejected(
        self,
    ) -> None:
        frame = pd.DataFrame(
            {
                "counter_ms": [
                    0,
                    20,
                    40,
                ],
            }
        )

        path = self._write_temp_csv(frame)

        with self.assertRaisesRegex(
            ValueError,
            "missing required columns",
        ):
            analyse_file(path)

    def test_missing_counter_column_is_rejected(
        self,
    ) -> None:
        frame = pd.DataFrame(
            {
                "a_mag_g": [
                    1.0,
                    1.1,
                    1.0,
                ],
            }
        )

        path = self._write_temp_csv(frame)

        with self.assertRaisesRegex(
            ValueError,
            "missing required columns",
        ):
            analyse_file(path)

    def test_too_few_samples_are_rejected(
        self,
    ) -> None:
        frame = pd.DataFrame(
            {
                "a_mag_g": [
                    1.0,
                    1.1,
                ],
                "counter_ms": [
                    0,
                    20,
                ],
            }
        )

        path = self._write_temp_csv(frame)

        with self.assertRaisesRegex(
            ValueError,
            "insufficient samples",
        ):
            analyse_file(path)

    def test_non_increasing_counter_is_rejected(
        self,
    ) -> None:
        frame = pd.DataFrame(
            {
                "a_mag_g": [
                    1.0,
                    1.1,
                    1.0,
                    1.1,
                ],
                "counter_ms": [
                    0,
                    20,
                    20,
                    40,
                ],
            }
        )

        path = self._write_temp_csv(frame)

        with self.assertRaisesRegex(
            ValueError,
            "strictly increasing",
        ):
            analyse_file(path)

    def test_non_finite_sensor_data_is_rejected(
        self,
    ) -> None:
        frame = pd.DataFrame(
            {
                "a_mag_g": [
                    1.0,
                    np.nan,
                    1.0,
                    1.1,
                ],
                "counter_ms": [
                    0,
                    20,
                    40,
                    60,
                ],
            }
        )

        path = self._write_temp_csv(frame)

        with self.assertRaisesRegex(
            ValueError,
            "non-finite sensor data",
        ):
            analyse_file(path)




class StrideRobustnessTests(unittest.TestCase):

    @classmethod
    def setUpClass(cls) -> None:
        cls.files = walking_files(IMU_DIR)

    def _load_detection(
        self,
        path: Path,
    ) -> tuple[pd.DataFrame, np.ndarray, object]:
        frame = pd.read_csv(path)

        signal = frame["a_mag_g"].to_numpy(
            dtype=float
        )

        counter_ms = frame["counter_ms"].to_numpy(
            dtype=float
        )

        times_s = (
            counter_ms - counter_ms[0]
        ) / 1000.0

        from stride_variability import detect_steps

        detection = detect_steps(
            signal,
            times_s,
        )

        return frame, times_s, detection

    def _steady_peaks(
        self,
        peaks: np.ndarray,
        times_s: np.ndarray,
        start_margin_s: float = 3.0,
        end_margin_s: float = 1.0,
    ) -> np.ndarray:
        duration_s = float(times_s[-1])

        return np.asarray(
            [
                int(idx)
                for idx in peaks
                if (
                    times_s[idx] >= start_margin_s
                    and times_s[idx]
                    <= duration_s - end_margin_s
                )
            ],
            dtype=int,
        )

    def _population_cv(
        self,
        values: np.ndarray,
    ) -> float:
        mean = float(np.mean(values))

        return float(
            np.std(values) / mean * 100.0
        )

    def _gyro_period(
        self,
        gyro_mag: np.ndarray,
        sampling_rate_hz: float = 50.0,
    ) -> float:
        smoothed = (
            pd.Series(gyro_mag)
            .rolling(
                window=5,
                center=True,
                min_periods=1,
            )
            .mean()
            .to_numpy(dtype=float)
        )

        centered = smoothed - np.mean(smoothed)

        min_lag = int(
            round(0.8 * sampling_rate_hz)
        )

        max_lag = int(
            round(1.8 * sampling_rate_hz)
        )

        best_lag = -1
        best_corr = -np.inf

        for lag in range(
            min_lag,
            max_lag + 1,
        ):
            if lag >= len(centered):
                break

            left = centered[:-lag]
            right = centered[lag:]

            denominator = float(
                np.sqrt(
                    np.dot(left, left)
                    * np.dot(right, right)
                )
            )

            if denominator <= 0:
                continue

            corr = float(
                np.dot(left, right)
                / denominator
            )

            if corr > best_corr:
                best_corr = corr
                best_lag = lag

        self.assertGreaterEqual(
            best_lag,
            0,
        )

        return best_lag / sampling_rate_hz

    def test_even_odd_stride_means_are_consistent(
        self,
    ) -> None:
        for path in self.files:
            _, times_s, detection = (
                self._load_detection(path)
            )

            peaks = self._steady_peaks(
                detection.final_peaks,
                times_s,
            )

            even_peaks = peaks[0::2]
            odd_peaks = peaks[1::2]

            even_strides = np.diff(
                times_s[even_peaks]
            )

            odd_strides = np.diff(
                times_s[odd_peaks]
            )

            even_mean = float(
                np.mean(even_strides)
            )

            odd_mean = float(
                np.mean(odd_strides)
            )

            difference_percent = (
                abs(even_mean - odd_mean)
                / (
                    (even_mean + odd_mean)
                    / 2.0
                )
                * 100.0
            )

            with self.subTest(file=path.name):
                self.assertLessEqual(
                    difference_percent,
                    1.1,
                )

    def test_gyro_period_matches_accel_stride_period(
        self,
    ) -> None:
        for path in self.files:
            frame, times_s, detection = (
                self._load_detection(path)
            )

            peaks = self._steady_peaks(
                detection.final_peaks,
                times_s,
            )

            stride_intervals = (
                times_s[peaks[2:]]
                - times_s[peaks[:-2]]
            )

            accel_stride_mean = float(
                np.mean(stride_intervals)
            )

            gyro_period = self._gyro_period(
                frame["g_mag_lsb"].to_numpy(
                    dtype=float
                )
            )

            difference_percent = (
                abs(
                    gyro_period
                    - accel_stride_mean
                )
                / accel_stride_mean
                * 100.0
            )

            with self.subTest(file=path.name):
                self.assertLessEqual(
                    difference_percent,
                    2.0,
                )

    def test_trim_sensitivity_remains_bounded(
        self,
    ) -> None:
        trim_configs = [
            (3.0, 1.0),
            (2.0, 1.0),
            (1.0, 1.0),
            (2.0, 0.5),
        ]

        for path in self.files:
            _, times_s, detection = (
                self._load_detection(path)
            )

            cvs = []

            for start_margin, end_margin in (
                trim_configs
            ):
                peaks = self._steady_peaks(
                    detection.final_peaks,
                    times_s,
                    start_margin,
                    end_margin,
                )

                stride_intervals = (
                    times_s[peaks[2:]]
                    - times_s[peaks[:-2]]
                )

                cvs.append(
                    self._population_cv(
                        stride_intervals
                    )
                )

            baseline = cvs[0]

            max_delta = max(
                abs(value - baseline)
                for value in cvs
            )

            with self.subTest(file=path.name):
                self.assertLessEqual(
                    max_delta,
                    1.1,
                )

if __name__ == "__main__":
    unittest.main(verbosity=2)
