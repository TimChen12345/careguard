"""Descriptive comparisons, independent of the existing score weights."""
import numpy as np
from turning_stability.features import FEATURE_NAMES


def duration_cv(rows):
    values = np.asarray([float(r['turn_duration_s']) for r in rows])
    if len(values) < 2 or np.mean(values) <= 0:
        return None
    return float(100 * np.std(values) / np.mean(values))


def change(baseline, current):
    delta = current - baseline if baseline is not None and current is not None else None
    return {'baseline': baseline, 'current': current, 'difference': delta,
            'change_percent': 100 * delta / abs(baseline) if delta is not None and baseline != 0 else None}


def describe_score_change(current_score, baseline_score=100.0):
    """Return a dashboard-ready change from the ideal personal baseline score."""
    if current_score is None:
        return {
            'baseline_score': baseline_score,
            'current_score': None,
            'difference_points': None,
            'change_percent': None,
            'status': 'unavailable',
        }
    difference = float(current_score) - float(baseline_score)
    if difference < 0:
        status = 'declined'
    elif difference > 0:
        status = 'improved'
    else:
        status = 'unchanged'
    return {
        'baseline_score': float(baseline_score),
        'current_score': float(current_score),
        'difference_points': difference,
        'change_percent': 100 * difference / abs(float(baseline_score)),
        'status': status,
    }


def describe_group(baseline, current):
    features = {}
    for name in FEATURE_NAMES:
        b = [float(r[name]) for r in baseline]
        c = [float(r[name]) for r in current]
        features[name] = {
            **change(float(np.median(b)) if b else None, float(np.median(c)) if c else None),
            'baseline_p25': float(np.percentile(b, 25)) if b else None,
            'baseline_p75': float(np.percentile(b, 75)) if b else None,
        }
    return {'feature_comparisons': features,
            'turn_duration_cv_percent': change(duration_cv(baseline), duration_cv(current))}
