import argparse
import json
from datetime import date
from pathlib import Path
from math import isfinite

from analyze_sway import read_data
from sway_intensity import calculate_window


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--recording", required=True)
    parser.add_argument("--date", required=True)
    parser.add_argument("--subject-id", required=True)
    parser.add_argument("--source-type", choices=["simulation", "device"], required=True)
    parser.add_argument("--low-threshold-g", type=float, required=True)
    parser.add_argument("--high-threshold-g", type=float, required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--standing", action="store_true")
    parser.add_argument("--protocol-id", default=None)
    args = parser.parse_args()

    if not args.standing:
        parser.error("--standing is required for a confirmed standing recording")

    try:
        if not (isfinite(args.low_threshold_g) and isfinite(args.high_threshold_g) and 0 < args.low_threshold_g < args.high_threshold_g):
            raise ValueError("Threshold must satisfy 0 < low < high!!!")
        
        recording_date = date.fromisoformat(args.date).isoformat()
        time, acc, _, rate, invalid, duplicates, backwards = read_data(
            args.recording
        )

        if invalid or duplicates or backwards:
            raise ValueError(
                f"Check recording quality: invalid={invalid}, "
                f"duplicates={duplicates}, backwards={backwards}"
            )

        if not 47.5 <= rate <= 52.5:
            raise ValueError(f"Expected approximately 50 Hz, found {rate:.2f}")

        windows = []
        start = 0.0
        recording_end = float(time[-1]) + 1.0 / 50.0

        while start + 10.0 <= recording_end + 1e-9:
            windows.append(
                calculate_window(
                    time,
                    acc,
                    start_s=start,
                    known_standing=True,
                    low_threshold_g=args.low_threshold_g,
                    high_threshold_g=args.high_threshold_g,
                )
            )
            start += 5.0

        report = {
            "subject_id": args.subject_id,
            "date": recording_date,
            "recording_id": Path(args.recording).name,
            "source_type": args.source_type,
            "window_seconds": 10,
            "step_seconds": 5,
            "thresholds_g": {"low": args.low_threshold_g, "high": args.high_threshold_g},
            "windows": windows,
            "algorithm_id": "mean_centered_total_acc_rms_v1",
            "acceleration_unit": "g",
            "sample_rate_hz": 50.0,
            "protocol_id": args.protocol_id,
        }

        output = Path(args.output)
        output.parent.mkdir(parents=True, exist_ok=True)

        with output.open("x", encoding="utf-8") as handle:
            json.dump(report, handle, indent=2, allow_nan=False)

    except (ValueError, FileExistsError) as error:
        parser.error(str(error))

    valid = sum(row["status"] == "valid" for row in windows)
    print(f"Windows: {len(windows)}; valid: {valid}")
    print(f"Saved: {output}")


if __name__ == "__main__":
    main()