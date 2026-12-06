import csv
from pathlib import Path
import tempfile
import unittest

import numpy as np
from analyze_sway import RAW_COLUMNS, calculate_features, read_data


class SwayFeatureTests(unittest.TestCase):
    def read_rows(self, rows):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'test.csv'
            with path.open('w', newline='', encoding='utf-8') as handle:
                writer = csv.writer(handle)
                writer.writerow(RAW_COLUMNS)
                writer.writerows(rows)
            return read_data(path)

    def test_constant_signals_have_zero_centred_features(self):
        acc = np.tile([0.0, 0.0, 1.0], (100, 1))
        gyro = np.tile([100.0, -20.0, 0.0], (100, 1))
        values = calculate_features(acc, gyro)
        self.assertEqual(len(values), 8)
        self.assertTrue(all(value == 0.0 for value in values.values()))

    def test_rms_and_ranges_match_known_values(self):
        acc = np.array([[1.0, 0.0, 1.0], [-1.0, 0.0, 1.0]])
        gyro = np.array([[3.0, 4.0, 0.0], [-3.0, -4.0, 0.0]])
        values = calculate_features(acc, gyro)
        self.assertEqual(values['acc_rms_x_g'], 1.0)
        self.assertEqual(values['acc_range_x_g'], 2.0)
        self.assertEqual(values['acc_rms_total_g'], 1.0)
        self.assertEqual(values['gyro_rms_total_lsb'], 5.0)

    def test_constant_bias_does_not_change_centred_features(self):
        rng = np.random.default_rng(3888)
        acc, gyro = rng.normal(size=(500, 3)), rng.normal(size=(500, 3))
        first = calculate_features(acc, gyro)
        second = calculate_features(acc + [0.1, -0.2, 1.0], gyro + [40, -50, 60])
        self.assertEqual(first, second)

    def test_reader_preserves_units_and_reports_50hz(self):
        time, acc, gyro, rate, invalid, duplicates, backwards = self.read_rows([
            [1000, 0.1, 0.2, 1.0, 10, 20, 30],
            [1020, 0.3, 0.4, 1.0, 40, 50, 60],
            [1040, 0.5, 0.6, 1.0, 70, 80, 90],
        ])
        np.testing.assert_allclose(time, [0, 0.02, 0.04])
        np.testing.assert_allclose(acc[0], [0.1, 0.2, 1.0])
        np.testing.assert_allclose(gyro[0], [10, 20, 30])
        self.assertAlmostEqual(rate, 50.0)
        self.assertEqual((invalid, duplicates, backwards), (0, 0, 0))

    def test_reader_reports_invalid_duplicate_and_backwards_rows(self):
        time, _, _, _, invalid, duplicates, backwards = self.read_rows([
            [40, 0, 0, 1, 0, 0, 0],
            [20, 0, 0, 1, 0, 0, 0],
            [20, 0, 0, 1, 0, 0, 0],
            [60, 'nan', 0, 1, 0, 0, 0],
        ])
        self.assertEqual((invalid, duplicates, backwards), (1, 1, 1))
        np.testing.assert_allclose(time, [0, 0.02])

    def test_insufficient_unique_samples_are_rejected(self):
        with self.assertRaisesRegex(ValueError, 'unique timestamps'):
            self.read_rows([[20, 0, 0, 1, 0, 0, 0]] * 2)

    def test_no_valid_samples_are_rejected(self):
        with self.assertRaisesRegex(ValueError, 'valid samples'):
            self.read_rows([[0, 'nan', 0, 1, 0, 0, 0]])


if __name__ == '__main__':
    unittest.main()
