"""Compare a current month with a person's own grouped baseline using robust z-scores."""

from __future__ import annotations

import argparse
import csv
import json
import math
import statistics
from collections import defaultdict
from pathlib import Path
from typing import Iterable

from comparison_metrics import describe_score_change


# First version deliberately matches only the turn itself. Context is kept in
# the output as optional metadata, but walking/standing classification is not
# required for baseline scoring.
GROUP_FIELDS = ("turn_direction", "angle_bucket")

# +1: larger is worse; -1: smaller is worse.
DIMENSIONS = {
    "efficiency": {
        "turn_duration_s": 1,
        "mean_abs_yaw_rate_dps": -1,
        "peak_abs_yaw_rate_dps": -1,
    },
    "smoothness": {
        "pause_fraction": 1,
        "normalized_yaw_jerk": 1,
    },
    "control": {
        "direction_change_count": 1,
        "correction_angle_ratio": 1,
        "horizontal_accel_rms_g": 1,
        "trunk_tilt_variability_deg": 1,
    },
}
CONSISTENCY_FEATURES = (
    "turn_duration_s",
    "mean_abs_yaw_rate_dps",
    "pause_fraction",
    "horizontal_accel_rms_g",
    "trunk_tilt_variability_deg",
)
MINIMUM_BASELINE_TURNS = 10
MINIMUM_CURRENT_TURNS = 5


def median(values: Iterable[float]) -> float:
    return float(statistics.median(values))


def mad(values: list[float]) -> float:
    centre = median(values)
    return median(abs(value - centre) for value in values)


def robust_scale(values: list[float]) -> float:
    """MAD scale with a small relative floor for near-constant baselines."""
    centre = median(values)
    return max(1.4826 * mad(values), abs(centre) * 0.05, 1e-6)


def group_key(row: dict[str, str]) -> tuple[str, str, str]:
    return tuple(row[name] for name in GROUP_FIELDS)  # type: ignore[return-value]


def read_rows(path: Path, subject_id: str) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        rows = [row for row in csv.DictReader(handle) if row["subject_id"] == subject_id]
    if not rows:
        raise ValueError(f"{path} contains no data for subject_id={subject_id!r}")
    missing = [name for name in GROUP_FIELDS if name not in rows[0]]
    if missing:
        raise ValueError(f"{path} is missing grouping fields: {missing}; rebuild the feature dataset")
    return rows


def one_sided_deviation(current: float, baseline_values: list[float], direction: int) -> float:
    raw_z = direction * (current - median(baseline_values)) / robust_scale(baseline_values)
    return max(0.0, raw_z)


def score_group(baseline: list[dict[str, str]], current: list[dict[str, str]]) -> dict[str, object]:
    feature_deviations: dict[str, float] = {}
    dimension_deviations: dict[str, float] = {}
    for dimension, definitions in DIMENSIONS.items():
        values = []
        for feature, direction in definitions.items():
            baseline_values = [float(row[feature]) for row in baseline]
            current_median = median(float(row[feature]) for row in current)
            deviation = one_sided_deviation(current_median, baseline_values, direction)
            feature_deviations[feature] = deviation
            values.append(deviation)
        dimension_deviations[dimension] = median(values)

    consistency_values = []
    for feature in CONSISTENCY_FEATURES:
        baseline_values = [float(row[feature]) for row in baseline]
        current_values = [float(row[feature]) for row in current]
        baseline_spread = robust_scale(baseline_values)
        current_spread = 1.4826 * mad(current_values)
        deviation = max(0.0, (current_spread - baseline_spread) / baseline_spread)
        feature_deviations[f"{feature}__variability"] = deviation
        consistency_values.append(deviation)
    dimension_deviations["consistency"] = median(consistency_values)

    dimension_risks = {
        name: min(value / 3.0, 1.0)
        for name, value in dimension_deviations.items()
    }
    risk = sum(dimension_risks.values()) / len(dimension_risks)
    return {
        "baseline_turn_count": len(baseline),
        "current_turn_count": len(current),
        "feature_deviations": feature_deviations,
        "dimension_deviations": dimension_deviations,
        "dimension_risks_0_to_1": dimension_risks,
        "turning_risk_0_to_1": risk,
        "turning_stability_score_0_to_100": 100.0 * (1.0 - risk),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", type=Path, required=True)
    parser.add_argument("--current", type=Path, required=True)
    parser.add_argument("--subject-id", required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    baseline_rows = read_rows(args.baseline, args.subject_id)
    current_rows = read_rows(args.current, args.subject_id)
    baseline_groups: dict[tuple[str, str, str], list[dict[str, str]]] = defaultdict(list)
    current_groups: dict[tuple[str, str, str], list[dict[str, str]]] = defaultdict(list)
    for row in baseline_rows:
        baseline_groups[group_key(row)].append(row)
    for row in current_rows:
        current_groups[group_key(row)].append(row)

    group_reports = []
    unscored = []
    weighted_score_sum = 0.0
    scored_turns = 0
    for key, current_group in sorted(current_groups.items()):
        baseline_group = baseline_groups.get(key, [])
        label = dict(zip(GROUP_FIELDS, key))
        if key[1] == 'other' or len(baseline_group) < MINIMUM_BASELINE_TURNS or len(current_group) < MINIMUM_CURRENT_TURNS:
            reasons = []
            if key[1] == 'other':
                reasons.append('angle outside scoring ranges')
            if len(baseline_group) < MINIMUM_BASELINE_TURNS:
                reasons.append(f"fewer than {MINIMUM_BASELINE_TURNS} baseline turns in the matching group")
            if len(current_group) < MINIMUM_CURRENT_TURNS:
                reasons.append(f"fewer than {MINIMUM_CURRENT_TURNS} current turns in the matching group")
            unscored.append({
                **label,
                "current_turn_count": len(current_group),
                "baseline_turn_count": len(baseline_group),
                "reason": "；".join(reasons),
            })
            continue
        report = score_group(baseline_group, current_group)
        report.update(label)
        group_reports.append(report)
        count = len(current_group)
        weighted_score_sum += float(report["turning_stability_score_0_to_100"]) * count
        scored_turns += count

    overall_score = weighted_score_sum / scored_turns if scored_turns else None
    payload = {
        "subject_id": args.subject_id,
        "comparison_groups": list(GROUP_FIELDS),
        "angle_policy": "Angle bucket is used for matching only; natural-turn angle is not penalised.",
        "minimum_baseline_turns_per_group": MINIMUM_BASELINE_TURNS,
        "minimum_current_turns_per_group": MINIMUM_CURRENT_TURNS,
        "overall_turning_stability_score_0_to_100": overall_score,
        "turning_stability_score_change": describe_score_change(overall_score),
        "scored_current_turn_count": scored_turns,
        "unscored_current_turn_count": sum(item["current_turn_count"] for item in unscored),
        "groups": group_reports,
        "unscored_groups": unscored,
        "warning": "Internal engineering score; thresholds and weights are not clinically validated.",
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(payload, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
