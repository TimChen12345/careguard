"""Interpretable stability features computed only inside a detected turn."""

from __future__ import annotations

import numpy as np

from .signal import TARGET_HZ, PreparedSignal, TurnInterval


FEATURE_NAMES = [
    "turn_duration_s",
    "turn_angle_abs_deg",
    "mean_abs_yaw_rate_dps",
    "peak_abs_yaw_rate_dps",
    "yaw_rate_std_dps",
    "pause_fraction",
    "pause_count",
    "longest_pause_s",
    "direction_change_count",
    "correction_angle_ratio",
    "normalized_yaw_jerk",
    "horizontal_accel_rms_g",
    "horizontal_accel_peak_g",
    "trunk_tilt_variability_deg",
]


def _direction_changes(rate: np.ndarray, ignore_below_dps: float = 10.0) -> int:
    signs = np.sign(rate[np.abs(rate) >= ignore_below_dps])
    return int(np.sum(signs[1:] != signs[:-1])) if len(signs) > 1 else 0


def pause_metrics(time: np.ndarray, rate: np.ndarray, minimum_s: float = 0.2) -> tuple[int, float]:
    """Internal low-speed runs only; exclude normal entry/exit below 10 deg/s.

    Duration uses sample support (number of samples times median dt).
    These metrics apply to detected intervals, not pauses between intervals.
    """
    active = np.flatnonzero(np.abs(rate) >= 10.0)
    if len(active) < 2:
        return 0, 0.0
    dt = float(np.median(np.diff(time)))
    low = np.abs(rate[active[0]:active[-1] + 1]) < 10.0
    edges = np.diff(np.r_[False, low, False].astype(int))
    durations = (np.flatnonzero(edges == -1) - np.flatnonzero(edges == 1)) * dt
    valid = durations[durations + 1e-9 >= minimum_s]
    return len(valid), float(np.max(valid)) if len(valid) else 0.0


def extract_turn_features(signal: PreparedSignal, interval: TurnInterval) -> dict[str, float]:
    slc = slice(interval.start_index, interval.end_index + 1)
    time = signal.time_s[slc]
    rate = signal.vertical_rate_dps[slc]
    abs_rate = np.abs(rate)
    accel = signal.accel_g[slc]
    gravity = signal.gravity_unit[slc]
    duration = float(time[-1] - time[0])
    signed_angle = float(np.trapezoid(rate, time))
    absolute_angle = float(np.trapezoid(abs_rate, time))
    dominant_sign = 1.0 if signed_angle >= 0 else -1.0
    opposite = np.maximum(-dominant_sign * rate, 0.0)
    correction_angle = float(np.trapezoid(opposite, time))

    vertical_accel = np.sum(accel * gravity, axis=1, keepdims=True) * gravity
    horizontal_accel = np.linalg.norm(accel - vertical_accel, axis=1)
    horizontal_dynamic = horizontal_accel - np.mean(horizontal_accel)

    reference_gravity = np.mean(gravity, axis=0)
    reference_gravity /= max(float(np.linalg.norm(reference_gravity)), 1e-8)
    cos_tilt = np.clip(gravity @ reference_gravity, -1.0, 1.0)
    tilt_deg = np.degrees(np.arccos(cos_tilt))

    pause_count, longest_pause = pause_metrics(time, rate)
    derivative = np.diff(rate) / np.diff(time)
    normalized_jerk = float(np.sqrt(np.mean(derivative**2)) * duration / max(absolute_angle, 1e-6))
    return {
        "turn_duration_s": duration,
        "turn_angle_abs_deg": abs(signed_angle),
        "mean_abs_yaw_rate_dps": float(np.mean(abs_rate)),
        # A 95th percentile is more robust than a single noisy maximum sample.
        "peak_abs_yaw_rate_dps": float(np.percentile(abs_rate, 95.0)),
        "yaw_rate_std_dps": float(np.std(rate)),
        "pause_fraction": float(np.mean(abs_rate < 10.0)),
        "pause_count": pause_count,
        "longest_pause_s": longest_pause,
        "direction_change_count": float(_direction_changes(rate)),
        "correction_angle_ratio": correction_angle / max(absolute_angle, 1e-6),
        "normalized_yaw_jerk": normalized_jerk,
        "horizontal_accel_rms_g": float(np.sqrt(np.mean(horizontal_dynamic**2))),
        "horizontal_accel_peak_g": float(np.max(np.abs(horizontal_dynamic))),
        "trunk_tilt_variability_deg": float(np.std(tilt_deg)),
    }
