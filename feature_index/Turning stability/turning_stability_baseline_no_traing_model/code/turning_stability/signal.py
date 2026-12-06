"""Load, resample and segment chest-mounted 6-axis IMU recordings."""

from __future__ import annotations

import csv
from dataclasses import dataclass
from pathlib import Path

import numpy as np


TARGET_HZ = 30.0
REQUIRED_COLUMNS = ("time_s", "ax_g", "ay_g", "az_g", "gx_dps", "gy_dps", "gz_dps")


@dataclass(frozen=True)
class PreparedSignal:
    time_s: np.ndarray
    accel_g: np.ndarray
    gyro_dps: np.ndarray
    gravity_unit: np.ndarray
    vertical_rate_dps: np.ndarray


@dataclass(frozen=True)
class TurnInterval:
    start_index: int
    end_index: int
    start_s: float
    end_s: float
    signed_angle_deg: float


def _lowpass(values: np.ndarray, cutoff_hz: float, sample_rate_hz: float) -> np.ndarray:
    if len(values) == 0:
        return values.copy()
    dt = 1.0 / sample_rate_hz
    rc = 1.0 / (2.0 * np.pi * cutoff_hz)
    alpha = dt / (rc + dt)
    output = np.empty_like(values, dtype=float)
    output[0] = values[0]
    for index in range(1, len(values)):
        output[index] = output[index - 1] + alpha * (values[index] - output[index - 1])
    return output


def _read_csv(path: str | Path) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    source = Path(path)
    with source.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        missing = [name for name in REQUIRED_COLUMNS if name not in (reader.fieldnames or [])]
        if missing:
            raise ValueError(f"{source} is missing columns: {', '.join(missing)}")
        rows = list(reader)
    if len(rows) < 3:
        raise ValueError(f"{source} must contain at least three samples")
    matrix = np.asarray([[float(row[name]) for name in REQUIRED_COLUMNS] for row in rows], dtype=float)
    if not np.isfinite(matrix).all():
        raise ValueError(f"{source} contains missing, NaN, or infinite values")
    times = matrix[:, 0]
    if np.any(np.diff(times) <= 0):
        raise ValueError(f"time_s must be strictly increasing in {source}")
    return times, matrix[:, 1:4], matrix[:, 4:7]


def load_and_prepare(path: str | Path, target_hz: float = TARGET_HZ) -> PreparedSignal:
    """Read a CSV and resample every channel onto an exact 30 Hz time grid."""
    times, accel, gyro = _read_csv(path)
    step = 1.0 / target_hz
    uniform_time = np.arange(times[0], times[-1] + step * 0.25, step)
    if len(uniform_time) < int(target_hz):
        raise ValueError("The recording is shorter than one second and cannot support reliable turn detection")
    resampled_accel = np.column_stack(
        [np.interp(uniform_time, times, accel[:, axis]) for axis in range(3)]
    )
    resampled_gyro = np.column_stack(
        [np.interp(uniform_time, times, gyro[:, axis]) for axis in range(3)]
    )

    # Chest sensor orientation may change. Low-frequency acceleration estimates
    # gravity, then gyro is projected onto that direction to obtain yaw rate.
    gravity = _lowpass(resampled_accel, cutoff_hz=0.35, sample_rate_hz=target_hz)
    norms = np.linalg.norm(gravity, axis=1, keepdims=True)
    gravity_unit = gravity / np.maximum(norms, 1e-8)
    vertical_rate = np.sum(resampled_gyro * gravity_unit, axis=1)
    quiet_bias = float(np.median(vertical_rate))
    vertical_rate = vertical_rate - quiet_bias
    vertical_rate = _lowpass(vertical_rate, cutoff_hz=4.0, sample_rate_hz=target_hz)
    return PreparedSignal(uniform_time, resampled_accel, resampled_gyro, gravity_unit, vertical_rate)


def _fill_short_gaps(mask: np.ndarray, max_gap: int) -> np.ndarray:
    result = mask.copy()
    index = 0
    while index < len(result):
        if result[index]:
            index += 1
            continue
        start = index
        while index < len(result) and not result[index]:
            index += 1
        if start > 0 and index < len(result) and index - start <= max_gap:
            result[start:index] = True
    return result


def detect_turns(
    signal: PreparedSignal,
    rate_threshold_dps: float = 20.0,
    minimum_angle_deg: float = 45.0,
) -> list[TurnInterval]:
    """Detect candidate turns; stability classification is deliberately separate."""
    active = np.abs(signal.vertical_rate_dps) >= rate_threshold_dps
    active = _fill_short_gaps(active, round(TARGET_HZ * 0.35))
    minimum_samples = round(TARGET_HZ * 0.40)
    padding = round(TARGET_HZ * 0.20)
    intervals: list[TurnInterval] = []
    index = 0
    while index < len(active):
        if not active[index]:
            index += 1
            continue
        start = index
        while index < len(active) and active[index]:
            index += 1
        end = index - 1
        if end - start + 1 < minimum_samples:
            continue
        start = max(0, start - padding)
        end = min(len(active) - 1, end + padding)
        angle = float(np.trapezoid(signal.vertical_rate_dps[start : end + 1], signal.time_s[start : end + 1]))
        if abs(angle) >= minimum_angle_deg:
            intervals.append(TurnInterval(start, end, float(signal.time_s[start]), float(signal.time_s[end]), angle))
    return intervals
