"""Use provisional full-trial intervals and extract Turning Stability features.

This is stage two of the pipeline.  It does not train a classifier.  The
Each turning recording contains one action. Exact onset/offset are unverified;
the full recording is used provisionally, not as a validated turn boundary.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
from pathlib import Path
from typing import Any


AXES = ("gx_dps", "gy_dps", "gz_dps")
ACCEL_AXES = ("ax_g", "ay_g", "az_g")


def finite_float(value: Any) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def mean(values: list[float]) -> float:
    return sum(values) / len(values) if values else 0.0


def standard_deviation(values: list[float]) -> float:
    if not values:
        return 0.0
    average = mean(values)
    return math.sqrt(sum((value - average) ** 2 for value in values) / len(values))


def percentile(values: list[float], fraction: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    position = fraction * (len(ordered) - 1)
    lower = math.floor(position)
    upper = math.ceil(position)
    if lower == upper:
        return ordered[lower]
    weight = position - lower
    return ordered[lower] * (1.0 - weight) + ordered[upper] * weight


def median_absolute_deviation(values: list[float], centre: float) -> float:
    return percentile([abs(value - centre) for value in values], 0.5)


def moving_average(values: list[float], window: int) -> list[float]:
    if window <= 1 or len(values) <= 2:
        return values[:]
    half = window // 2
    output: list[float] = []
    for index in range(len(values)):
        start = max(0, index - half)
        end = min(len(values), index + half + 1)
        output.append(mean(values[start:end]))
    return output


def integrate(values: list[float], times: list[float]) -> float:
    if len(values) < 2:
        return 0.0
    return sum(
        0.5 * (left + right) * (right_time - left_time)
        for left, right, left_time, right_time in zip(values, values[1:], times, times[1:])
        if right_time > left_time
    )


def count_runs(mask: list[bool], minimum_length: int) -> list[tuple[int, int]]:
    runs: list[tuple[int, int]] = []
    start: int | None = None
    for index, active in enumerate(mask + [False]):
        if active and start is None:
            start = index
        elif not active and start is not None:
            if index - start >= minimum_length:
                runs.append((start, index - 1))
            start = None
    return runs


def fill_short_gaps(mask: list[bool], maximum_gap: int) -> list[bool]:
    result = mask[:]
    index = 0
    while index < len(result):
        if result[index]:
            index += 1
            continue
        start = index
        while index < len(result) and not result[index]:
            index += 1
        if start > 0 and index < len(result) and index - start <= maximum_gap:
            for gap_index in range(start, index):
                result[gap_index] = True
    return result


def read_rows(path: Path) -> list[dict[str, float]]:
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        rows: list[dict[str, float]] = []
        for raw in reader:
            row: dict[str, float] = {}
            for field in raw:
                value = finite_float(raw.get(field))
                if value is not None:
                    row[field] = value
            rows.append(row)
    if not rows:
        raise ValueError(f"No rows found in {path}")
    return rows


def detect_turning_interval(
    rows: list[dict[str, float]],
    sample_rate_hz: float,
) -> tuple[int | None, int | None, float, str]:
    signal = moving_average([row["g_mag_dps"] for row in rows], max(3, round(sample_rate_hz * 0.15)))
    baseline = percentile(signal, 0.50)
    spread = percentile(signal, 0.75) - percentile(signal, 0.25)
    mad = median_absolute_deviation(signal, baseline)
    threshold = max(baseline + 0.35 * spread, baseline + 3.0 * mad, percentile(signal, 0.60))

    active = [value >= threshold for value in signal]
    active = fill_short_gaps(active, max(1, round(sample_rate_hz * 0.50)))
    runs = count_runs(active, max(2, round(sample_rate_hz * 0.20)))
    if not runs:
        return None, None, threshold, "no_candidate"

    # A turn may contain a pause, so use the span from the first to the last
    # substantial active segment instead of selecting only one short peak.
    start = runs[0][0]
    end = runs[-1][1]
    padding = max(1, round(sample_rate_hz * 0.20))
    return max(0, start - padding), min(len(rows) - 1, end + padding), threshold, "gyro_magnitude_threshold"


def count_local_peaks(values: list[float], threshold: float, minimum_gap: int) -> int:
    candidates = [
        index
        for index in range(1, len(values) - 1)
        if values[index] >= values[index - 1]
        and values[index] > values[index + 1]
        and values[index] >= threshold
    ]
    selected: list[int] = []
    for index in sorted(candidates, key=lambda item: values[item], reverse=True):
        if all(abs(index - previous) >= minimum_gap for previous in selected):
            selected.append(index)
    return len(selected)


def feature_row(
    trial: dict[str, Any],
    rows: list[dict[str, float]],
) -> tuple[dict[str, Any], dict[str, Any]]:
    times = [row["time_s"] for row in rows]
    sample_rate = float(trial["sample_rate_hz"])
    label = trial["label"]

    if label == "no_turn":
        start_index, end_index = 0, len(rows) - 1
        interval_status = "no_turn_control"
        interval_method = "not_applicable"
        threshold = 0.0
    else:
        start_index, end_index = 0, len(rows) - 1
        interval_status = "provisional_full_trial"
        interval_method = "single_turn_confirmed_boundaries_unverified"
        signal = [row["g_mag_dps"] for row in rows]
        baseline = percentile(signal, 0.50)
        spread = percentile(signal, 0.75) - percentile(signal, 0.25)
        mad = median_absolute_deviation(signal, baseline)
        threshold = max(baseline + 0.35 * spread, baseline + 3.0 * mad, percentile(signal, 0.60))

    selected = rows[start_index : end_index + 1]
    selected_times = times[start_index : end_index + 1]
    gyro_series = {axis: [row[axis] for row in selected] for axis in AXES}
    accel_series = {axis: [row[axis] for row in selected] for axis in ACCEL_AXES}
    axis_scores = {axis: sum(abs(value) for value in values) for axis, values in gyro_series.items()}
    dominant_axis = max(axis_scores, key=axis_scores.get)
    dominant_values = gyro_series[dominant_axis]
    dominant_absolute = [abs(value) for value in dominant_values]
    gyro_magnitude = [row["g_mag_dps"] for row in selected]
    acceleration_magnitude = [row["a_mag_g"] for row in selected]
    dynamic_acceleration = [value - mean(acceleration_magnitude) for value in acceleration_magnitude]
    dominant_threshold = max(threshold * 0.35, percentile(dominant_absolute, 0.50))
    sign_changes = 0
    previous_sign = 0
    for value in dominant_values:
        if abs(value) < dominant_threshold:
            continue
        current_sign = 1 if value > 0 else -1
        if previous_sign and current_sign != previous_sign:
            sign_changes += 1
        previous_sign = current_sign

    dt_values = [right - left for left, right in zip(selected_times, selected_times[1:])]
    if any(dt <= 0 for dt in dt_values):
        raise ValueError("Timestamps must be strictly increasing")
    duration = selected_times[-1] - selected_times[0] if len(selected_times) > 1 else 0.0
    turn_direction = "left" if "left" in trial["trial_id"] else "right" if "right" in trial["trial_id"] else "unknown"
    features = {
        "trial_id": trial["trial_id"],
        "label": label,
        "source_format": trial["source_format"],
        "turn_direction": turn_direction,
        "interval_status": interval_status,
        "interval_method": interval_method,
        "interval_start_s": round(selected_times[0], 6),
        "interval_end_s": round(selected_times[-1], 6),
        "interval_duration_s": round(duration, 6),
        "sample_count": len(selected),
        "sample_rate_hz": round(sample_rate, 6),
        "dominant_gyro_axis": dominant_axis,
        "turn_threshold_dps": round(threshold, 6),
        "peak_gyro_magnitude_dps": round(max(gyro_magnitude, default=0.0), 6),
        "mean_gyro_magnitude_dps": round(mean(gyro_magnitude), 6),
        "gyro_magnitude_std_dps": round(standard_deviation(gyro_magnitude), 6),
        "gyro_magnitude_q25_dps": round(percentile(gyro_magnitude, 0.25), 6),
        "gyro_magnitude_q75_dps": round(percentile(gyro_magnitude, 0.75), 6),
        "dominant_signed_angle_proxy_deg": round(abs(integrate(dominant_values, selected_times)), 6),
        "dominant_absolute_angle_proxy_deg": round(integrate(dominant_absolute, selected_times), 6),
        "dominant_peak_count": count_local_peaks(dominant_absolute, dominant_threshold, max(1, round(sample_rate * 0.20))),
        "dominant_direction_change_count": sign_changes,
        "acceleration_magnitude_std_g": round(standard_deviation(acceleration_magnitude), 6),
        "acceleration_dynamic_rms_g": round(math.sqrt(mean([value * value for value in dynamic_acceleration])), 6),
        "gyro_rate_change_rms_dps_per_s": round(
            math.sqrt(
                mean([
                    ((right - left) / dt) ** 2
                    for left, right, dt in zip(dominant_values, dominant_values[1:], dt_values)
                    if dt > 0
                ])
            ),
            6,
        ),
        "low_gyro_fraction": round(
            mean([float(value < dominant_threshold) for value in dominant_absolute]),
            6,
        ),
    }
    interval = {
        "trial_id": trial["trial_id"],
        "label": label,
        "source_format": trial["source_format"],
        "turn_direction": turn_direction,
        "interval_status": interval_status,
        "interval_method": interval_method,
        "start_s": round(selected_times[0], 6),
        "end_s": round(selected_times[-1], 6),
        "duration_s": round(duration, 6),
        "threshold_dps": round(threshold, 6),
        "dominant_gyro_axis": dominant_axis,
        "review_note": "One turn confirmed; exact onset/offset unverified. Full recording is provisional.",
    }
    return interval, features


def write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fields = list(rows[0]) if rows else []
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    script_root = Path(__file__).resolve().parent
    parser.add_argument("--audit-root", type=Path, default=script_root / "data_audit")
    parser.add_argument("--output-root", type=Path, default=script_root / "stage2_features")
    args = parser.parse_args()

    manifest_path = args.audit_root / "dataset_manifest.csv"
    if not manifest_path.exists():
        raise FileNotFoundError(f"Run audit_turning_data.py first: {manifest_path}")

    with manifest_path.open("r", encoding="utf-8-sig", newline="") as handle:
        manifest = list(csv.DictReader(handle))

    normalised_root = args.audit_root / "normalised"
    intervals: list[dict[str, Any]] = []
    features: list[dict[str, Any]] = []
    errors: list[dict[str, str]] = []
    for trial in manifest:
        try:
            path = normalised_root / f"{trial['trial_id']}.csv"
            rows = read_rows(path)
            interval, feature = feature_row(trial, rows)
            intervals.append(interval)
            features.append(feature)
        except (OSError, KeyError, ValueError) as error:
            errors.append({"trial_id": trial.get("trial_id", ""), "error": str(error)})

    args.output_root.mkdir(parents=True, exist_ok=True)
    write_csv(args.output_root / "turning_intervals_review.csv", intervals)
    write_csv(args.output_root / "turning_features.csv", features)
    report = {
        "recordings_processed": len(features),
        "recordings_with_errors": len(errors),
        "provisional_full_trial_turning_intervals": sum(
            row["interval_status"] == "provisional_full_trial" for row in intervals
        ),
        "no_turn_controls": sum(row["interval_status"] == "no_turn_control" for row in intervals),
        "training_started": False,
        "errors": errors,
    }
    (args.output_root / "feature_report.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    print(json.dumps(report, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
