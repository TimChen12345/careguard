import unittest
import numpy as np
from turning_stability.features import pause_metrics, FEATURE_NAMES
from comparison_metrics import duration_cv, change, describe_score_change
from compare_month_zips import compare, feature_medians


class AddedMetricsTests(unittest.TestCase):
    def test_internal_pause_excludes_edges_and_short_dips(self):
        rate = np.r_[np.zeros(10), np.ones(15)*40, np.zeros(9),
                     np.ones(15)*40, np.zeros(3), np.ones(15)*40, np.zeros(10)]
        count, duration = pause_metrics(np.arange(len(rate))/30, rate)
        self.assertEqual(count, 1)
        self.assertAlmostEqual(duration, .3)

    def test_continuous_turn_has_no_pause(self):
        self.assertEqual(pause_metrics(np.arange(30)/30, np.ones(30)*40), (0, 0.))

    def test_cv_and_zero_baseline(self):
        self.assertAlmostEqual(duration_cv([{'turn_duration_s': 1}, {'turn_duration_s': 3}]), 50)
        self.assertIsNone(duration_cv([{'turn_duration_s': 1}]))
        self.assertIsNone(change(0, 1)['change_percent'])

    def test_other_is_never_scored(self):
        row = {name: 1. for name in FEATURE_NAMES}
        row.update(turn_direction='left', angle_bucket='other')
        self.assertIsNone(compare([row]*10, [row]*5)['overall_turning_stability_score_0_to_100'])

    def test_empty_month(self):
        self.assertIsNone(feature_medians([])['turn_duration_s'])
        self.assertIsNone(compare([], [])['scoring_coverage_percent'])

    def test_identical_baseline_scores_100_and_new_metrics_are_descriptive(self):
        row = {name: 1. for name in FEATURE_NAMES}
        row.update(turn_direction='left', angle_bucket='50_100')
        current = dict(row, pause_count=4, longest_pause_s=.3)
        report = compare([row]*10, [current]*5)
        self.assertEqual(report['overall_turning_stability_score_0_to_100'], 100)
        self.assertEqual(report['scoring_coverage_percent'], 100)
        self.assertEqual(report['groups'][0]['feature_comparisons']['pause_count']['difference'], 3)

    def test_score_change_is_dashboard_ready(self):
        change_result = describe_score_change(89.15402126462797)
        self.assertEqual(change_result['baseline_score'], 100.0)
        self.assertAlmostEqual(change_result['current_score'], 89.15402126462797)
        self.assertAlmostEqual(change_result['difference_points'], -10.84597873537203)
        self.assertAlmostEqual(change_result['change_percent'], -10.84597873537203)
        self.assertEqual(change_result['status'], 'declined')

        report = compare([], [])
        self.assertEqual(report['turning_stability_score_change']['status'], 'unavailable')


if __name__ == '__main__':
    unittest.main()
