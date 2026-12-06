import argparse
import json
from datetime import date, timedelta
from math import isclose, isfinite
from pathlib import Path
from statistics import median


METADATA_FIELDS = (
    "subject_id",
    "source_type",
    "protocol_id",
    "algorithm_id",
    "acceleration_unit",
    "sample_rate_hz",
    "window_seconds",
    "step_seconds",
)


def interval_seconds(intervals):

    total = 0.0
    previous_end = None

    for start, end in sorted(intervals):
        if previous_end is None or start >= previous_end:
            total += end - start
        elif end > previous_end:
            total += end - previous_end

        previous_end = end if previous_end is None else max(previous_end, end)

    return total


def analyze_reports(reports, current_date, lookback_days=30, minimum_days=7):
    """
    Compare the current day's median window RMS with historical daily medians.

    minimum_days is an engineering eligibility setting, not a clinical rule.
    """
    target = date.fromisoformat(current_date)

    if (not isinstance(lookback_days, int) or not isinstance(minimum_days, int) or not 1 <= minimum_days <= lookback_days):

        raise ValueError("Require 1 <= minimum_days <= lookback_days")

    expected_metadata = None
    seen_recordings = set()
    days = {}

    for report in reports:
        recording_date = date.fromisoformat(report["date"])

        # Future observations must not enter this as-of-date analysis.
        if recording_date > target:
            continue

        metadata = {key: report.get(key) for key in METADATA_FIELDS}

        for key, value in metadata.items():
            if value is None or (isinstance(value, str) and not value.strip()):

                raise ValueError(f"Missing metadata: {key}")

        if metadata["acceleration_unit"] != "g":
            raise ValueError("Acceleration RMS must use g")

        if metadata["source_type"] not in ("simulation", "device"):
            raise ValueError("Unknown source_type")

        for key in ("sample_rate_hz", "window_seconds", "step_seconds"):
            value = float(metadata[key])
            if not isfinite(value) or value <= 0:
                raise ValueError(f"Invalid metadata: {key}")

        if expected_metadata is None:

            expected_metadata = metadata

        elif metadata != expected_metadata:

            raise ValueError("Reports must share subject, source, protocol and processing settings")

        recording_id = report.get("recording_id")
        if not isinstance(recording_id, str) or not recording_id.strip():
            raise ValueError("Missing recording_id")

        recording_key = (recording_date, recording_id)
        if recording_key in seen_recordings:
            raise ValueError("Duplicate recording report")
        seen_recordings.add(recording_key)

        day_key = recording_date.isoformat()
        day = days.setdefault(day_key, {
            "values": [],
            "recording_count": 0,
            "invalid_window_count": 0,
            "valid_window_support_seconds": 0.0,
        })
        day["recording_count"] += 1

        intervals = []
        seen_windows = set()

        for window in report["windows"]:
            status = window.get("status")

            if status not in ("valid", "unavailable", "not_assessed"):
                raise ValueError("Unknown window status")

            if status != "valid":
                day["invalid_window_count"] += 1
                continue

            rms = float(window["rms_g"])
            start = float(window["window_start_s"])
            end = float(window["window_end_s"])

            if (not all(isfinite(value) for value in (rms, start, end)) or rms < 0 or start < 0 or end <= start):

                raise ValueError("Invalid valid-window result")

            if not isclose(end - start, float(metadata["window_seconds"]), rel_tol=0, abs_tol=1e-6):

                raise ValueError("Window duration does not match metadata")

            window_key = (start, end)
            if window_key in seen_windows:
                raise ValueError("Duplicate window within recording")
            seen_windows.add(window_key)

            day["values"].append(rms)
            intervals.append((start, end))

        day["valid_window_support_seconds"] += interval_seconds(intervals)

    if expected_metadata is None:

        raise ValueError("No reports on or before current_date")

    daily = []
    for day_key, day in sorted(days.items()):
        values = day["values"]
        daily.append({
            "date": day_key,
            "median_rms_g": float(median(values)) if values else None,
            "valid_window_count": len(values),
            "invalid_window_count": day["invalid_window_count"],
            "recording_count": day["recording_count"],
            "valid_window_support_seconds": round(
                day["valid_window_support_seconds"], 6
            ),
        })

    baseline_start = target - timedelta(days=lookback_days)

    history = [day for day in daily if baseline_start <= date.fromisoformat(day["date"]) < target and day["median_rms_g"] is not None]

    current = next((day for day in daily if day["date"] == target.isoformat()), None,)

    comparison = {
        "current_date": target.isoformat(),
        "baseline_start": baseline_start.isoformat(),
        "baseline_end": (target - timedelta(days=1)).isoformat(),
        "lookback_days": lookback_days,
        "minimum_baseline_days": minimum_days,
        "baseline_valid_days": len(history),
        "baseline_is_full_window": len(history) == lookback_days,
        "baseline_dates": [day["date"] for day in history],
        "status": "insufficient_baseline",
        "baseline_median_rms_g": None,
        "current_median_rms_g": (current["median_rms_g"] if current else None),
        "difference_g": None,
        "relative_change_percent": None,
    }

    if current is None or current["median_rms_g"] is None:

        comparison["status"] = "current_data_unavailable"

    elif len(history) >= minimum_days:
        baseline = float(median(day["median_rms_g"] for day in history))

        current_value = current["median_rms_g"]
        difference = current_value - baseline

        comparison.update({
            "status": "ready",
            "baseline_median_rms_g": baseline,
            "difference_g": difference,
            "relative_change_percent": (difference / baseline * 100 if baseline > 0 else None),
        })

    return {
        "metadata": expected_metadata,
        "daily": daily,
        "comparison": comparison,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--reports-dir", required=True)
    parser.add_argument("--current-date", required=True)
    parser.add_argument("--lookback-days", type=int, default=30)
    parser.add_argument("--minimum-days", type=int, default=7)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()

    paths = sorted(Path(args.reports_dir).glob("*.json"))
    if not paths:
        parser.error("No JSON reports found")

    try:
        reports = [json.loads(path.read_text(encoding="utf-8")) for path in paths]
        
        result = analyze_reports(reports, args.current_date, args.lookback_days, args.minimum_days)

        # Serialize before creating the output file.
        content = json.dumps(result, indent=2, allow_nan=False)
        output = Path(args.output)
        output.parent.mkdir(parents=True, exist_ok=True)

        with output.open("x", encoding="utf-8") as handle:
            handle.write(content)

    except (ValueError, TypeError, KeyError, OSError) as error:
        parser.error(str(error))

    comparison = result["comparison"]
    print(f"Status: {comparison['status']}")
    print(f"Baseline valid days: {comparison['baseline_valid_days']}")
    print(f"Baseline RMS: {comparison['baseline_median_rms_g']}")
    print(f"Current RMS: {comparison['current_median_rms_g']}")
    print(f"Change (%): {comparison['relative_change_percent']}")
    print(f"Saved: {output}")


if __name__ == "__main__":
    main()