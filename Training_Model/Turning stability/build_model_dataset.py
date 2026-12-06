"""Build the trial-level Turning Stability dataset and grouped CV manifest.

This stage prepares data only. It deliberately does not fit a classifier.
The six confirmed turning trials are used for the stable/unstable task. The
four no-turn recordings are retained in a separate control manifest for a
future turn-detection task and are not mixed into this classifier.
"""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path


TURNING_LABELS = {"stable", "unstable"}

# Trial-level numeric features from Stage 2. Metadata, identifiers, and
# direction are intentionally excluded to avoid leakage and non-numeric input.
FEATURE_COLUMNS = [
    "interval_duration_s",
    "sample_count",
    "sample_rate_hz",
    "peak_gyro_magnitude_dps",
    "mean_gyro_magnitude_dps",
    "gyro_magnitude_std_dps",
    "gyro_magnitude_q25_dps",
    "gyro_magnitude_q75_dps",
    "dominant_signed_angle_proxy_deg",
    "dominant_absolute_angle_proxy_deg",
    "dominant_peak_count",
    "dominant_direction_change_count",
    "acceleration_magnitude_std_g",
    "acceleration_dynamic_rms_g",
    "gyro_rate_change_rms_dps_per_s",
    "low_gyro_fraction",
]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--input",
        type=Path,
        default=Path("stage2_features/turning_features.csv"),
        help="Stage 2 trial-level feature CSV, relative to this script directory",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("stage3_dataset"),
        help="Directory for the model dataset and grouped split manifest",
    )
    return parser.parse_args()


def resolve_from_script(path: Path) -> Path:
    if path.is_absolute():
        return path
    return Path(__file__).resolve().parent / path


def read_rows(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def write_csv(path: Path, fieldnames: list[str], rows: list[dict[str, object]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def numeric(value: str) -> float:
    return float(value)


def main() -> None:
    args = parse_args()
    input_path = resolve_from_script(args.input)
    output_dir = resolve_from_script(args.output_dir)
    rows = read_rows(input_path)

    turning_rows = [row for row in rows if row.get("label") in TURNING_LABELS]
    control_rows = [row for row in rows if row.get("label") == "no_turn"]
    unexpected_rows = [
        row for row in rows if row.get("label") not in TURNING_LABELS | {"no_turn"}
    ]

    if unexpected_rows:
        labels = sorted({row.get("label", "") for row in unexpected_rows})
        raise ValueError(f"Unexpected labels in Stage 2 features: {labels}")
    if len(turning_rows) < 2:
        raise ValueError("At least two turning trials are required for grouped CV")

    model_fields = ["trial_id", "label", *FEATURE_COLUMNS]
    model_dataset = []
    for row in sorted(turning_rows, key=lambda item: item["trial_id"]):
        model_dataset.append(
            {
                "trial_id": row["trial_id"],
                "label": row["label"],
                **{column: numeric(row[column]) for column in FEATURE_COLUMNS},
            }
        )

    # Leave-one-complete-trial-out is deterministic and prevents windows from
    # the same recording appearing in both train and test sets.
    trial_ids = [row["trial_id"] for row in model_dataset]
    split_rows: list[dict[str, object]] = []
    for fold_number, test_trial_id in enumerate(trial_ids, start=1):
        fold_id = f"trial_{fold_number:02d}_out"
        for row in model_dataset:
            split_rows.append(
                {
                    "fold_id": fold_id,
                    "trial_id": row["trial_id"],
                    "label": row["label"],
                    "split": "test" if row["trial_id"] == test_trial_id else "train",
                }
            )

    control_fields = [
        "trial_id",
        "label",
        "source_format",
        "interval_status",
        "interval_duration_s",
        "sample_count",
        "sample_rate_hz",
    ]
    controls = [
        {field: row.get(field, "") for field in control_fields}
        for row in sorted(control_rows, key=lambda item: item["trial_id"])
    ]

    write_csv(output_dir / "model_dataset.csv", model_fields, model_dataset)
    write_csv(
        output_dir / "split_manifest.csv",
        ["fold_id", "trial_id", "label", "split"],
        split_rows,
    )
    write_csv(output_dir / "no_turn_control_manifest.csv", control_fields, controls)

    report = {
        "stage": 3,
        "task": "turning_stability_stable_vs_unstable",
        "input": str(input_path),
        "model_dataset": str(output_dir / "model_dataset.csv"),
        "split_manifest": str(output_dir / "split_manifest.csv"),
        "no_turn_control_manifest": str(output_dir / "no_turn_control_manifest.csv"),
        "training_started": False,
        "turning_trials": len(model_dataset),
        "label_counts": {
            label: sum(row["label"] == label for row in model_dataset)
            for label in sorted(TURNING_LABELS)
        },
        "feature_columns": FEATURE_COLUMNS,
        "excluded_metadata": [
            "trial_id",
            "source_format",
            "turn_direction",
            "interval_status",
            "interval_method",
            "dominant_gyro_axis",
            "turn_threshold_dps",
        ],
        "validation": {
            "method": "leave_one_complete_trial_out",
            "fold_count": len(trial_ids),
            "random_split": False,
            "grouping_unit": "trial_id",
            "note": (
                "Only six turning trials are available, so accuracy should be "
                "reported as pilot LOOCV performance with uncertainty."
            ),
        },
        "no_turn_controls_reserved": len(controls),
    }
    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / "dataset_report.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )

    print(json.dumps({
        "model_trials": len(model_dataset),
        "control_trials": len(controls),
        "folds": len(trial_ids),
        "training_started": False,
        "output_dir": str(output_dir),
    }, indent=2))


if __name__ == "__main__":
    main()
