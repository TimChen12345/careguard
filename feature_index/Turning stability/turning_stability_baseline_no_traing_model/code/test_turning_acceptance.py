"""Normal, boundary and abnormal cases for the seven baseline requirements.

These tests exercise numerical functions, not model training or file upload.
Abnormal cases cover missing/unsupported data handled by these functions.
"""
import time
import unittest

import numpy as np

from comparison_metrics import change, describe_score_change, duration_cv
from compare_month_zips import compare, feature_medians
from turning_stability.features import FEATURE_NAMES, pause_metrics


def feature_row(**overrides):
    row = {name: 1.0 for name in FEATURE_NAMES}
    row.update(turn_direction='left', angle_bucket='50_100')
    row.update(overrides)
    return row


def pauses(rate):
    rate = np.asarray(rate, dtype=float)
    return pause_metrics(np.arange(len(rate)) / 30, rate)


class TurningAcceptanceTests(unittest.TestCase):
    def test_tc43_monthly_result_is_deterministic_and_within_time_limit(self):
        row = feature_row()
        started = time.perf_counter()
        first = compare([row] * 10, [row] * 5)
        second = compare([row] * 10, [row] * 5)
        elapsed = time.perf_counter() - started

        self.assertEqual(first, second)
        self.assertEqual(first['overall_turning_stability_score_0_to_100'], 100)
        self.assertEqual(first['scoring_coverage_percent'], 100)
        self.assertEqual(first['scored_current_turn_count'], 5)
        self.assertLess(elapsed, 1.0)

    def test_ts01_normal_internal_pause_excludes_edges_and_short_dip(self):
        rate = np.r_[np.zeros(10), np.full(15, 40), np.zeros(9),
                     np.full(15, 40), np.zeros(3), np.full(15, 40), np.zeros(10)]
        count, longest = pauses(rate)
        self.assertEqual(count, 1)
        self.assertAlmostEqual(longest, 0.3)

    def test_ts01_boundary_pause_duration_threshold(self):
        for samples, expected in ((5, 0), (6, 1), (7, 1)):
            with self.subTest(low_speed_samples=samples):
                count, longest = pauses(np.r_[np.full(15, 40), np.zeros(samples), np.full(15, 40)])
                self.assertEqual(count, expected)
                self.assertAlmostEqual(longest, samples / 30 if expected else 0)

    def test_ts01_abnormal_no_active_interval(self):
        self.assertEqual(pauses(np.zeros(30)), (0, 0.0))

    def test_ts02_normal_continuous_turn_both_directions(self):
        for speed in (40, -40):
            with self.subTest(speed=speed):
                self.assertEqual(pauses(np.full(30, speed)), (0, 0.0))

    def test_ts02_boundary_internal_speed_threshold(self):
        for speed, expected in ((9.99, 1), (10, 0), (10.01, 0), (-10, 0)):
            with self.subTest(speed=speed):
                count, longest = pauses(np.r_[np.full(15, 40), np.full(9, speed), np.full(15, 40)])
                self.assertEqual(count, expected)
                self.assertAlmostEqual(longest, 0.3 if expected else 0)

    def test_ts02_abnormal_empty_or_single_active_sample(self):
        for rate in ([], [40], [0, 40, 0]):
            with self.subTest(rate=rate):
                self.assertEqual(pauses(rate), (0, 0.0))

    def test_ts03_normal_duration_cv(self):
        self.assertAlmostEqual(duration_cv([{'turn_duration_s': 1}, {'turn_duration_s': 3}]), 50)

    def test_ts03_boundary_sample_count_and_zero_baseline(self):
        self.assertIsNone(duration_cv([{'turn_duration_s': 1}]))
        self.assertEqual(duration_cv([{'turn_duration_s': 1}] * 2), 0)
        self.assertEqual(change(0, 1), {'baseline': 0, 'current': 1, 'difference': 1, 'change_percent': None})

    def test_ts03_abnormal_empty_or_nonpositive_mean(self):
        for values in ([], [0, 0], [-1, -3]):
            with self.subTest(values=values):
                self.assertIsNone(duration_cv([{'turn_duration_s': v} for v in values]))

    def test_ts04_normal_supported_group_scores(self):
        row = feature_row()
        report = compare([row] * 12, [row] * 6)
        self.assertEqual(report['overall_turning_stability_score_0_to_100'], 100)
        self.assertEqual(report['scored_current_turn_count'], 6)

    def test_ts04_boundary_other_excluded_even_with_enough_turns(self):
        row = feature_row(angle_bucket='other')
        for baseline_count, current_count in ((10, 5), (20, 10)):
            with self.subTest(baseline=baseline_count, current=current_count):
                report = compare([row] * baseline_count, [row] * current_count)
                self.assertIsNone(report['groups'][0]['turning_stability_score_0_to_100'])
                self.assertIsNone(report['overall_turning_stability_score_0_to_100'])
                self.assertEqual(report['unscored_current_turn_count'], current_count)

    def test_ts04_abnormal_mixed_supported_and_other_groups(self):
        valid, other = feature_row(), feature_row(angle_bucket='other')
        report = compare([valid] * 10 + [other] * 10, [valid] * 5 + [other] * 5)
        self.assertEqual(report['overall_turning_stability_score_0_to_100'], 100)
        self.assertEqual(report['scored_current_turn_count'], 5)
        self.assertEqual(report['unscored_current_turn_count'], 5)
        self.assertEqual(report['scoring_coverage_percent'], 50)

    def test_ts05_normal_nonempty_month(self):
        row = feature_row()
        self.assertEqual(feature_medians([row])['turn_duration_s'], 1)
        self.assertEqual(compare([row] * 10, [row] * 5)['scoring_coverage_percent'], 100)

    def test_ts05_boundary_both_months_empty(self):
        self.assertTrue(all(value is None for value in feature_medians([]).values()))
        report = compare([], [])
        self.assertIsNone(report['overall_turning_stability_score_0_to_100'])
        self.assertIsNone(report['scoring_coverage_percent'])
        self.assertEqual(report['groups'], [])
        self.assertEqual(report['scored_current_turn_count'], 0)
        self.assertEqual(report['unscored_current_turn_count'], 0)

    def test_ts05_abnormal_one_month_missing(self):
        row = feature_row()
        for baseline, current, coverage, unscored in (([], [row] * 5, 0, 5), ([row] * 10, [], None, 0)):
            with self.subTest(baseline_count=len(baseline), current_count=len(current)):
                report = compare(baseline, current)
                self.assertIsNone(report['overall_turning_stability_score_0_to_100'])
                self.assertEqual(report['scoring_coverage_percent'], coverage)
                self.assertEqual(report['unscored_current_turn_count'], unscored)

    def test_ts06_normal_descriptive_changes_do_not_change_score(self):
        baseline = feature_row()
        current = feature_row(pause_count=4, longest_pause_s=0.3)
        report = compare([baseline] * 12, [current] * 6)
        self.assertEqual(report['overall_turning_stability_score_0_to_100'], 100)
        self.assertEqual(report['scoring_coverage_percent'], 100)
        features = report['groups'][0]['feature_comparisons']
        self.assertEqual(features['pause_count']['difference'], 3)
        self.assertAlmostEqual(features['longest_pause_s']['difference'], -0.7)

    def test_ts06_boundary_minimum_group_counts(self):
        row = feature_row()
        for baseline_count, current_count, expected in ((10, 5, 100), (9, 5, None), (10, 4, None)):
            with self.subTest(baseline=baseline_count, current=current_count):
                report = compare([row] * baseline_count, [row] * current_count)
                self.assertEqual(report['overall_turning_stability_score_0_to_100'], expected)
                self.assertEqual(report['scoring_coverage_percent'], 100 if expected is not None else 0)

    def test_ts06_abnormal_direction_or_angle_mismatch(self):
        baseline = feature_row()
        for current in (feature_row(turn_direction='right'), feature_row(angle_bucket='100_150')):
            with self.subTest(current=current):
                report = compare([baseline] * 10, [current] * 5)
                self.assertIsNone(report['overall_turning_stability_score_0_to_100'])
                self.assertEqual(report['scored_current_turn_count'], 0)
                self.assertEqual(report['unscored_current_turn_count'], 5)

    def test_ts07_normal_score_decline(self):
        result = describe_score_change(89.15402126462797)
        self.assertEqual(result['baseline_score'], 100)
        self.assertAlmostEqual(result['current_score'], 89.15402126462797)
        self.assertAlmostEqual(result['difference_points'], -10.84597873537203)
        self.assertAlmostEqual(result['change_percent'], -10.84597873537203)
        self.assertEqual(result['status'], 'declined')

    def test_ts07_boundary_score_endpoints(self):
        for score, delta, status in ((100, 0, 'unchanged'), (0, -100, 'declined')):
            with self.subTest(score=score):
                result = describe_score_change(score)
                self.assertEqual(result['difference_points'], delta)
                self.assertEqual(result['change_percent'], delta)
                self.assertEqual(result['status'], status)

    def test_ts07_abnormal_unavailable_score(self):
        expected = {'baseline_score': 100.0, 'current_score': None,
                    'difference_points': None, 'change_percent': None, 'status': 'unavailable'}
        self.assertEqual(describe_score_change(None), expected)
        self.assertEqual(compare([], [])['turning_stability_score_change'], expected)


if __name__ == '__main__':
    unittest.main()
