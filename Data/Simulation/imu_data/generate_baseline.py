"""Generate a 30-day baseline profile from daily IMU features.

Input:
    daily_features.csv

Outputs:
    baseline_statistics.csv
    baseline_profile.csv

For every numeric daily feature the script calculates:
    mean
    median
    standard deviation
    minimum
    maximum
    25th percentile
    75th percentile
"""

from __future__ import annotations

import argparse
import csv
import math
import statistics
from pathlib import Path


NON_METRIC_FIELDS = {
    "day",
    "date",
}


def parse_args() -> argparse.Namespace:

    root = Path(__file__).resolve().parent.parent

    parser = argparse.ArgumentParser(
        description=__doc__
    )

    parser.add_argument(
        "--input",
        type=Path,
        default=(
            root
            / "imu_data"
            / "daily_features.csv"
        ),
    )

    parser.add_argument(
        "--statistics-output",
        type=Path,
        default=(
            root
            / "imu_data"
            / "baseline_statistics.csv"
        ),
    )

    parser.add_argument(
        "--profile-output",
        type=Path,
        default=(
            root
            / "imu_data"
            / "baseline_profile.csv"
        ),
    )

    return parser.parse_args()


def read_daily_features(
    path: Path,
) -> list[dict[str, str]]:

    with path.open(
        newline="",
        encoding="utf-8-sig",
    ) as file:

        rows = list(
            csv.DictReader(file)
        )

    if not rows:

        raise ValueError(
            f"No rows found in {path}"
        )

    return rows


def percentile(
    values: list[float],
    percentile_value: float,
) -> float:

    """Calculate percentile using linear interpolation."""

    if not values:

        return 0.0

    ordered = sorted(values)

    if len(ordered) == 1:
        return ordered[0]

    position = (
        percentile_value
        / 100
        * (len(ordered) - 1)
    )

    lower_index = math.floor(
        position
    )

    upper_index = math.ceil(
        position
    )

    if lower_index == upper_index:
        return ordered[lower_index]

    weight = (
        position
        - lower_index
    )

    return (
        ordered[lower_index]
        * (1 - weight)
        + ordered[upper_index]
        * weight
    )


def calculate_statistics(
    rows: list[dict[str, str]],
) -> list[dict[str, object]]:

    fields = [
        field
        for field in rows[0]
        if field not in NON_METRIC_FIELDS
    ]

    results = []

    for field in fields:

        values = [
            float(row[field])
            for row in rows
            if row[field] != ""
        ]

        if not values:
            continue

        mean_value = statistics.mean(
            values
        )

        median_value = statistics.median(
            values
        )

        if len(values) > 1:

            std_value = statistics.stdev(
                values
            )

        else:

            std_value = 0.0

        results.append(
            {
                "metric": field,

                "mean": round(
                    mean_value,
                    6,
                ),

                "median": round(
                    median_value,
                    6,
                ),

                "std": round(
                    std_value,
                    6,
                ),

                "min": round(
                    min(values),
                    6,
                ),

                "max": round(
                    max(values),
                    6,
                ),

                "p25": round(
                    percentile(
                        values,
                        25,
                    ),
                    6,
                ),

                "p75": round(
                    percentile(
                        values,
                        75,
                    ),
                    6,
                ),

                "days_observed": len(
                    values
                ),
            }
        )

    return results


def write_statistics(
    path: Path,
    rows: list[dict[str, object]],
) -> None:

    if not rows:
        raise ValueError(
            "No baseline statistics generated."
        )

    path.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    with path.open(
        "w",
        newline="",
        encoding="utf-8",
    ) as file:

        writer = csv.DictWriter(
            file,
            fieldnames=list(
                rows[0]
            ),
        )

        writer.writeheader()
        writer.writerows(
            rows
        )


def get_mean(
    statistics_rows: list[dict[str, object]],
    metric: str,
) -> float:

    for row in statistics_rows:

        if row["metric"] == metric:

            return float(
                row["mean"]
            )

    return 0.0


def generate_profile(
    statistics_rows: list[dict[str, object]],
) -> list[dict[str, object]]:

    """Produce the main human-readable 30-day baseline profile."""

    profile_mapping = [
        (
            "Average daily steps",
            "estimated_steps",
            "steps/day",
        ),
        (
            "Average walking duration",
            "total_walking_minutes",
            "minutes/day",
        ),
        (
            "Average active duration",
            "total_active_minutes",
            "minutes/day",
        ),
        (
            "Average sedentary duration",
            "sedentary_minutes",
            "minutes/day",
        ),
        (
            "Average sitting duration",
            "sitting_minutes",
            "minutes/day",
        ),
        (
            "Average standing duration",
            "standing_minutes",
            "minutes/day",
        ),
        (
            "Average sleep duration",
            "sleep_minutes",
            "minutes/day",
        ),
        (
            "Average cadence",
            "estimated_cadence_steps_per_min",
            "steps/min",
        ),
        (
            "Average walking speed",
            "estimated_walking_speed_m_per_s",
            "m/s",
        ),
        (
            "Average walking distance",
            "estimated_walking_distance_m",
            "metres/day",
        ),
        (
            "Average walking episodes",
            "walking_episodes",
            "episodes/day",
        ),
        (
            "Average sit-to-stand",
            "sit_to_stand_events",
            "events/day",
        ),
        (
            "Average stand-to-sit",
            "stand_to_sit_events",
            "events/day",
        ),
        (
            "Average turning activity",
            "turn_events",
            "events/day",
        ),
        (
            "Average gait variability",
            "stride_variability",
            "cadence variability",
        ),
        (
            "Average movement intensity",
            "movement_intensity",
            "relative IMU units",
        ),
        (
            "Average daily IMU acceleration",
            "mean_acceleration_magnitude",
            "sensor units",
        ),
        (
            "Average gyroscope activity",
            "mean_gyroscope_magnitude",
            "sensor units",
        ),
        (
            "Average activity fragmentation",
            "activity_fragmentation",
            "ratio",
        ),
        (
            "Average daily movement variability",
            "daily_movement_variability",
            "relative IMU units",
        ),
    ]

    profile = []

    for (
        display_name,
        metric,
        unit,
    ) in profile_mapping:

        profile.append(
            {
                "baseline_metric": display_name,

                "source_metric": metric,

                "30_day_mean": round(
                    get_mean(
                        statistics_rows,
                        metric,
                    ),
                    4,
                ),

                "unit": unit,
            }
        )

    return profile


def write_profile(
    path: Path,
    rows: list[dict[str, object]],
) -> None:

    path.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    with path.open(
        "w",
        newline="",
        encoding="utf-8",
    ) as file:

        writer = csv.DictWriter(
            file,
            fieldnames=list(
                rows[0]
            ),
        )

        writer.writeheader()

        writer.writerows(
            rows
        )


def print_profile(
    profile: list[dict[str, object]],
) -> None:

    print()
    print("=" * 55)
    print("30-DAY SYNTHETIC ELDERLY BASELINE PROFILE")
    print("=" * 55)

    for row in profile:

        print(
            f"{row['baseline_metric']}: "
            f"{row['30_day_mean']} "
            f"{row['unit']}"
        )

    print("=" * 55)


def main() -> None:

    args = parse_args()

    daily_rows = read_daily_features(
        args.input
    )

    statistics_rows = calculate_statistics(
        daily_rows
    )

    write_statistics(
        args.statistics_output,
        statistics_rows,
    )

    profile = generate_profile(
        statistics_rows
    )

    write_profile(
        args.profile_output,
        profile,
    )

    print()
    print(
        f"Processed {len(daily_rows)} daily records"
    )

    print(
        f"Calculated baseline statistics for "
        f"{len(statistics_rows)} metrics"
    )

    print(
        f"Statistics output: "
        f"{args.statistics_output}"
    )

    print(
        f"Profile output: "
        f"{args.profile_output}"
    )

    print_profile(
        profile
    )


if __name__ == "__main__":
    main()