"""Build step-level reports and compare a month with the previous month.

The existing classifier answers whether a short synthetic recording resembles
the low/high variability construction conditions.  This module answers a
different question: how a subject's current step timing and, when a trustworthy
source exists, step length compare with the subject's previous calendar month.

Absolute step length is never inferred by double-integrating chest acceleration.
It is accepted only from explicit per-step values or integrated forward speed.
"""
from __future__ import annotations

import argparse
import json
import math
import re
import statistics
from dataclasses import asdict, dataclass
from datetime import date
from pathlib import Path
from typing import Iterable, Sequence

import numpy as np
import pandas as pd

from stride_variability import (
    END_MARGIN_S,
    MIN_VALID_STRIDES,
    START_MARGIN_S,
    detect_steps,
)


ALGORITHM_ID = "chest_step_personal_baseline_v1"
METADATA_FIELDS = (
    "subject_id",
    "source_type",
    "protocol_id",
    "algorithm_id",
    "sensor_position",
    "sample_rate_hz",
)
MONTH_PATTERN = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")


@dataclass(frozen=True)
class StepEvent:
    step_index: int
    start_time_s: float
    end_time_s: float
    event_time_s: float
    step_time_s: float
    step_length_m: float | None
    length_method: str | None
    start_peak_recovered: bool
    end_peak_recovered: bool
    quality: str = "valid"


def _finite(value: object) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def previous_month(month_key: str) -> str:
    if not MONTH_PATTERN.fullmatch(month_key):
        raise ValueError("month_key must use YYYY-MM")
    year, month = map(int, month_key.split("-"))
    if month == 1:
        return f"{year - 1:04d}-12"
    return f"{year:04d}-{month - 1:02d}"


def _steady_peaks(times_s: np.ndarray, peak_indices: Sequence[int]) -> np.ndarray:
    if len(times_s) < 2:
        return np.asarray([], dtype=int)
    end = float(times_s[-1]) - END_MARGIN_S
    peaks = np.asarray(peak_indices, dtype=int)
    if len(peaks) and (np.any(peaks < 0) or np.any(peaks >= len(times_s))):
        raise ValueError("peak index is outside the timestamp array")
    return peaks[(times_s[peaks] >= START_MARGIN_S) & (times_s[peaks] <= end)]


def build_step_events(
    times_s: Sequence[float],
    peak_indices: Sequence[int],
    *,
    recovered_peak_indices: Sequence[int] = (),
    step_lengths_m: Sequence[float] | None = None,
    forward_speed_mps: Sequence[float] | None = None,
) -> list[dict[str, object]]:
    """Return one event for each interval between consecutive detected steps.

    ``step_lengths_m`` must contain one value per returned interval.  As an
    alternative, ``forward_speed_mps`` must align one-to-one with ``times_s``;
    its trapezoidal integral between peaks is reported as estimated length.
    Supplying neither source keeps length null and timing remains usable.
    """
    times = np.asarray(times_s, dtype=float)
    if len(times) < 2 or not np.isfinite(times).all() or np.any(np.diff(times) <= 0):
        raise ValueError("times_s must be finite and strictly increasing")
    peaks = _steady_peaks(times, peak_indices)
    event_count = max(0, len(peaks) - 1)

    if step_lengths_m is not None and forward_speed_mps is not None:
        raise ValueError("provide either step_lengths_m or forward_speed_mps, not both")
    lengths = None
    length_method = None
    if step_lengths_m is not None:
        lengths = np.asarray(step_lengths_m, dtype=float)
        if len(lengths) != event_count or not np.isfinite(lengths).all() or np.any(lengths <= 0):
            raise ValueError("step_lengths_m must contain one positive finite value per step event")
        length_method = "provided_step_length"
    elif forward_speed_mps is not None:
        speed = np.asarray(forward_speed_mps, dtype=float)
        if len(speed) != len(times) or not np.isfinite(speed).all() or np.any(speed < 0):
            raise ValueError("forward_speed_mps must be non-negative, finite, and align with times_s")
        lengths = np.asarray([
            float(np.trapezoid(speed[left:right + 1], times[left:right + 1]))
            for left, right in zip(peaks[:-1], peaks[1:])
        ])
        if np.any(lengths <= 0):
            raise ValueError("integrated forward speed produced a non-positive step length")
        length_method = "integrated_forward_speed"

    recovered = {int(index) for index in recovered_peak_indices}
    events = []
    for offset, (left_value, right_value) in enumerate(zip(peaks[:-1], peaks[1:]), start=1):
        left, right = int(left_value), int(right_value)
        event = StepEvent(
            step_index=offset,
            start_time_s=float(times[left]),
            end_time_s=float(times[right]),
            event_time_s=float(times[right]),
            step_time_s=float(times[right] - times[left]),
            step_length_m=float(lengths[offset - 1]) if lengths is not None else None,
            length_method=length_method,
            start_peak_recovered=left in recovered,
            end_peak_recovered=right in recovered,
        )
        events.append(asdict(event))
    return events


def _mean(values: Iterable[float]) -> float | None:
    values = list(values)
    return float(statistics.fmean(values)) if values else None


def _population_sd(values: Sequence[float]) -> float | None:
    return float(statistics.pstdev(values)) if values else None


def _cv(values: Sequence[float]) -> float | None:
    average = _mean(values)
    return float(_population_sd(values) / average * 100) if average and average > 0 else None


def summarize_day(
    report_date: str,
    events: Sequence[dict[str, object]],
    metadata: dict[str, object],
    *,
    minimum_valid_steps: int = MIN_VALID_STRIDES,
) -> dict[str, object]:
    """Summarise valid step events without treating missing length as zero."""
    date.fromisoformat(report_date)
    if minimum_valid_steps < 1:
        raise ValueError("minimum_valid_steps must be positive")
    missing = [field for field in METADATA_FIELDS if metadata.get(field) in (None, "")]
    if missing:
        raise ValueError(f"missing metadata: {', '.join(missing)}")
    sample_rate = metadata["sample_rate_hz"]
    if not _finite(sample_rate) or float(sample_rate) <= 0:
        raise ValueError("sample_rate_hz must be positive and finite")

    times = []
    lengths = []
    methods = set()
    for event in events:
        if event.get("quality", "valid") != "valid":
            continue
        step_time = event.get("step_time_s")
        if not _finite(step_time) or float(step_time) <= 0:
            raise ValueError("valid step event has invalid step_time_s")
        times.append(float(step_time))
        step_length = event.get("step_length_m")
        if step_length is not None:
            if not _finite(step_length) or float(step_length) <= 0:
                raise ValueError("valid step event has invalid step_length_m")
            method = event.get("length_method")
            if not isinstance(method, str) or not method:
                raise ValueError("step length requires length_method")
            lengths.append(float(step_length))
            methods.add(method)
    if len(methods) > 1:
        raise ValueError("one daily report cannot mix step-length methods")

    ready = len(times) >= minimum_valid_steps
    # One stride spans two consecutive step intervals (same foot to same foot).
    # Adjacent values overlap intentionally: [L->R + R->L], then [R->L + L->R].
    stride_times = [times[index] + times[index + 1] for index in range(len(times) - 1)]
    stride_ready = len(stride_times) >= minimum_valid_steps
    return {
        **{field: metadata[field] for field in METADATA_FIELDS},
        "report_date": report_date,
        "status": "ready" if ready else "insufficient_steps",
        "valid_step_count": len(times),
        "valid_length_step_count": len(lengths),
        "length_status": (
            "ready" if ready and len(lengths) == len(times)
            else "unavailable" if not lengths
            else "incomplete"
        ),
        "length_method": next(iter(methods), None),
        "mean_step_time_s": _mean(times) if ready else None,
        "median_step_time_s": float(statistics.median(times)) if ready else None,
        "step_time_std_s": _population_sd(times) if ready else None,
        "step_time_cv_percent": _cv(times) if ready else None,
        "mean_stride_time_s": _mean(stride_times) if stride_ready else None,
        "stride_time_std_s": _population_sd(stride_times) if stride_ready else None,
        "stride_time_cv_percent": _cv(stride_times) if stride_ready else None,
        "valid_stride_count": len(stride_times),
        "mean_step_length_m": _mean(lengths) if ready and len(lengths) == len(times) else None,
        "median_step_length_m": (
            float(statistics.median(lengths)) if ready and len(lengths) == len(times) else None
        ),
        "step_length_std_m": _population_sd(lengths) if ready and len(lengths) == len(times) else None,
        "step_length_cv_percent": _cv(lengths) if ready and len(lengths) == len(times) else None,
        "events": list(events),
    }


def analyze_recording(
    path: Path,
    report_date: str,
    metadata: dict[str, object],
    *,
    step_lengths_m: Sequence[float] | None = None,
) -> dict[str, object]:
    """Detect steps in a CSV and build one daily report.

    A ``forward_speed_mps`` column is integrated when present.  Explicit
    ``step_lengths_m`` may instead be supplied by a trusted gait/position
    source.  Acceleration-only files intentionally return null step length.
    """
    frame = pd.read_csv(path)
    required = {"counter_ms", "a_mag_g"}
    missing = required - set(frame.columns)
    if missing:
        raise ValueError(f"{path.name}: missing columns {sorted(missing)}")
    counter = frame["counter_ms"].to_numpy(dtype=float)
    signal = frame["a_mag_g"].to_numpy(dtype=float)
    if len(counter) < 3 or not np.isfinite(counter).all() or not np.isfinite(signal).all():
        raise ValueError(f"{path.name}: invalid sensor samples")
    times = (counter - counter[0]) / 1000.0
    if np.any(np.diff(times) <= 0):
        raise ValueError(f"{path.name}: timestamps must increase")
    configured_rate = metadata.get("sample_rate_hz")
    if not _finite(configured_rate) or float(configured_rate) <= 0:
        raise ValueError("sample_rate_hz must be positive and finite")
    gaps = np.diff(times)
    expected_gap = 1.0 / float(configured_rate)
    measured_rate = 1.0 / float(np.median(gaps))
    if not math.isclose(measured_rate, float(configured_rate), rel_tol=0.05):
        raise ValueError(f"{path.name}: median sample rate differs from metadata")
    if np.any(gaps > 2.5 * expected_gap):
        raise ValueError(f"{path.name}: timestamp gap exceeds 2.5 sample intervals")
    detection = detect_steps(signal, times)
    speed = None
    if step_lengths_m is None and "forward_speed_mps" in frame:
        speed = frame["forward_speed_mps"].to_numpy(dtype=float)
    events = build_step_events(
        times,
        detection.final_peaks,
        recovered_peak_indices=detection.recovered_peaks,
        step_lengths_m=step_lengths_m,
        forward_speed_mps=speed,
    )
    return summarize_day(report_date, events, metadata)


def _metadata_signature(row: dict[str, object]) -> tuple[object, ...]:
    return tuple(row.get(field) for field in METADATA_FIELDS)


def _mad(values: Sequence[float]) -> float:
    centre = float(statistics.median(values))
    return float(statistics.median(abs(value - centre) for value in values))


def _compare_metric(
    current_days: Sequence[dict[str, object]],
    baseline_days: Sequence[dict[str, object]],
    field: str,
    *,
    minimum_baseline_days: int,
    minimum_baseline_steps: int,
    count_field: str,
) -> dict[str, object]:
    eligible = [
        row for row in baseline_days
        if row.get("status") == "ready" and _finite(row.get(field))
    ]
    valid_steps = sum(int(row.get(count_field, 0)) for row in eligible)
    result = {
        "status": "insufficient_baseline",
        "baseline_valid_days": len(eligible),
        "baseline_valid_steps": valid_steps,
        "baseline_mean": None,
        "baseline_median": None,
        "baseline_mad": None,
        "current_mean": None,
        "difference": None,
        "relative_change_percent": None,
        "robust_deviation": None,
    }
    current_values = [float(row[field]) for row in current_days if row.get("status") == "ready" and _finite(row.get(field))]
    if not current_values:
        result["status"] = "current_data_unavailable"
        return result
    result["current_mean"] = float(statistics.fmean(current_values))
    if len(eligible) < minimum_baseline_days or valid_steps < minimum_baseline_steps:
        return result

    baseline_values = [float(row[field]) for row in eligible]
    baseline_mean = float(statistics.fmean(baseline_values))
    baseline_median = float(statistics.median(baseline_values))
    baseline_mad = _mad(baseline_values)
    current_mean = float(result["current_mean"])
    difference = current_mean - baseline_mean
    robust_scale = max(1.4826 * baseline_mad, 0.05 * abs(baseline_median), 1e-9)
    result.update({
        "status": "ready",
        "baseline_mean": baseline_mean,
        "baseline_median": baseline_median,
        "baseline_mad": baseline_mad,
        "difference": difference,
        "relative_change_percent": difference / baseline_mean * 100 if baseline_mean else None,
        "robust_deviation": (current_mean - baseline_median) / robust_scale,
    })
    return result


def compare_months(
    daily_reports: Sequence[dict[str, object]],
    current_month: str,
    *,
    minimum_baseline_days: int = 7,
    minimum_baseline_steps: int = 50,
) -> dict[str, object]:
    """Compare equal-weighted current daily means with the previous month."""
    baseline_month = previous_month(current_month)
    if minimum_baseline_days < 1 or minimum_baseline_steps < 1:
        raise ValueError("baseline eligibility requirements must be positive")
    if not daily_reports:
        raise ValueError("daily_reports cannot be empty")
    signatures = {_metadata_signature(row) for row in daily_reports}
    if len(signatures) != 1 or any(value in (None, "") for value in next(iter(signatures))):
        raise ValueError("all reports must share complete subject and processing metadata")
    dates = [str(row.get("report_date", "")) for row in daily_reports]
    if len(dates) != len(set(dates)):
        raise ValueError("duplicate daily report")
    for value in dates:
        date.fromisoformat(value)

    baseline_days = sorted(
        [row for row in daily_reports if str(row["report_date"]).startswith(f"{baseline_month}-")],
        key=lambda row: str(row["report_date"]),
    )
    current_days = sorted(
        [row for row in daily_reports if str(row["report_date"]).startswith(f"{current_month}-")],
        key=lambda row: str(row["report_date"]),
    )
    length_methods = {
        row.get("length_method") for row in [*baseline_days, *current_days]
        if row.get("length_method") not in (None, "")
    }
    if len(length_methods) > 1:
        raise ValueError("baseline and current reports must use the same step-length method")
    time_comparison = _compare_metric(
        current_days, baseline_days, "mean_step_time_s",
        minimum_baseline_days=minimum_baseline_days,
        minimum_baseline_steps=minimum_baseline_steps,
        count_field="valid_step_count",
    )
    length_comparison = _compare_metric(
        current_days, baseline_days, "mean_step_length_m",
        minimum_baseline_days=minimum_baseline_days,
        minimum_baseline_steps=minimum_baseline_steps,
        count_field="valid_length_step_count",
    )
    stride_cv_comparison = _compare_metric(
        current_days, baseline_days, "stride_time_cv_percent",
        minimum_baseline_days=minimum_baseline_days,
        minimum_baseline_steps=minimum_baseline_steps,
        count_field="valid_stride_count",
    )
    statuses = {
        time_comparison["status"],
        length_comparison["status"],
        stride_cv_comparison["status"],
    }
    status = "ready" if statuses == {"ready"} else "partial" if "ready" in statuses else (
        "current_data_unavailable" if statuses == {"current_data_unavailable"}
        else "insufficient_baseline"
    )
    return {
        **dict(zip(METADATA_FIELDS, next(iter(signatures)))),
        "status": status,
        "current_month": current_month,
        "baseline_month": baseline_month,
        "minimum_baseline_days": minimum_baseline_days,
        "minimum_baseline_steps": minimum_baseline_steps,
        "baseline_dates": [row["report_date"] for row in baseline_days],
        "current_dates": [row["report_date"] for row in current_days],
        "metrics": {
            "mean_step_time_s": time_comparison,
            "mean_step_length_m": length_comparison,
            "stride_time_cv_percent": stride_cv_comparison,
        },
    }


def add_event_baseline_deltas(
    events: Sequence[dict[str, object]], comparison: dict[str, object]
) -> list[dict[str, object]]:
    """Attach descriptive per-step deltas; no good/bad clinical label is added."""
    metrics = comparison.get("metrics", {})
    time_baseline = metrics.get("mean_step_time_s", {}).get("baseline_mean")
    length_baseline = metrics.get("mean_step_length_m", {}).get("baseline_mean")
    rows = []
    for event in events:
        row = dict(event)
        step_time = row.get("step_time_s")
        step_length = row.get("step_length_m")
        row["step_time_difference_from_baseline_s"] = (
            float(step_time) - float(time_baseline)
            if _finite(step_time) and _finite(time_baseline) else None
        )
        row["step_length_difference_from_baseline_m"] = (
            float(step_length) - float(length_baseline)
            if _finite(step_length) and _finite(length_baseline) else None
        )
        rows.append(row)
    return rows


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--daily-reports", type=Path, required=True,
                        help="JSON array of daily reports produced by this module")
    parser.add_argument("--current-month", required=True, help="Month to report, YYYY-MM")
    parser.add_argument("--minimum-baseline-days", type=int, default=7)
    parser.add_argument("--minimum-baseline-steps", type=int, default=50)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    reports = json.loads(args.daily_reports.read_text(encoding="utf-8"))
    if not isinstance(reports, list):
        parser.error("--daily-reports must contain a JSON array")
    result = compare_months(
        reports, args.current_month,
        minimum_baseline_days=args.minimum_baseline_days,
        minimum_baseline_steps=args.minimum_baseline_steps,
    )
    content = json.dumps(result, indent=2, allow_nan=False) + "\n"
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("x", encoding="utf-8") as handle:
        handle.write(content)
    print(f"Status: {result['status']}")
    print(f"Baseline month: {result['baseline_month']}")
    print(f"Saved: {args.output}")


if __name__ == "__main__":
    main()
