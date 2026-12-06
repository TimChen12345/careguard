"""Extract daily movement features from generated IMU data.

The same feature-extraction structure can later be reused for real IMU data,
which is important for synthetic-to-real baseline comparison.

Input:
    generated_imu_august_2026.csv

Output:
    daily_features.csv
"""

from __future__ import annotations

import argparse
import csv
import math
from collections import defaultdict
from pathlib import Path

from simulation_config import (
    ACTIVE_ACTIVITIES,
    CADENCE_STEPS_PER_MIN,
    INACTIVE_ACTIVITIES,
    WALKING_ACTIVITIES,
    WALKING_SPEED_M_PER_S,
)


ACC_FIELDS = (
    "acc_x",
    "acc_y",
    "acc_z",
)

GYRO_FIELDS = (
    "gyro_x",
    "gyro_y",
    "gyro_z",
)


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
            / "generated_imu_august_2026.csv"
        ),
    )

    parser.add_argument(
        "--output",
        type=Path,
        default=(
            root
            / "imu_data"
            / "daily_features.csv"
        ),
    )

    return parser.parse_args()


def read_rows(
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

    required = {
        "timestamp",
        "day",
        "activity",
        "window_minutes",
        "acc_x",
        "acc_y",
        "acc_z",
        "gyro_x",
        "gyro_y",
        "gyro_z",
    }

    missing = required - set(rows[0])

    if missing:
        raise ValueError(
            "Input is missing columns: "
            + ", ".join(sorted(missing))
        )

    return rows


def vector_magnitude(
    x: float,
    y: float,
    z: float,
) -> float:

    return math.sqrt(
        x * x
        + y * y
        + z * z
    )


def mean(
    values: list[float],
) -> float:

    if not values:
        return 0.0

    return sum(values) / len(values)


def standard_deviation(
    values: list[float],
) -> float:

    if not values:
        return 0.0

    avg = mean(values)

    variance = (
        sum(
            (value - avg) ** 2
            for value in values
        )
        / len(values)
    )

    return math.sqrt(
        variance
    )


def count_episodes(
    activities: list[str],
    target_activities: set[str],
) -> int:

    """Count continuous episodes of target activities."""

    episodes = 0
    inside_episode = False

    for activity in activities:

        if activity in target_activities:

            if not inside_episode:
                episodes += 1
                inside_episode = True

        else:
            inside_episode = False

    return episodes


def count_prolonged_inactive_periods(
    activities: list[str],
    minimum_minutes: int = 60,
) -> int:

    """Count inactive episodes lasting at least minimum_minutes."""

    count = 0
    current_length = 0

    for activity in activities:

        if activity in INACTIVE_ACTIVITIES:

            current_length += 1

        else:

            if current_length >= minimum_minutes:
                count += 1

            current_length = 0

    if current_length >= minimum_minutes:
        count += 1

    return count


def calculate_fragmentation(
    activities: list[str],
) -> float:

    """Estimate how frequently activity state changes during a day."""

    if len(activities) <= 1:
        return 0.0

    transitions = 0

    for previous, current in zip(
        activities,
        activities[1:],
    ):

        if previous != current:
            transitions += 1

    return transitions / (
        len(activities) - 1
    )


def estimate_steps(
    rows: list[dict[str, str]],
) -> float:

    total_steps = 0.0

    for row in rows:

        activity = row["activity"]

        if activity not in WALKING_ACTIVITIES:
            continue

        cadence = CADENCE_STEPS_PER_MIN.get(
            activity,
            100,
        )

        cadence_scale = float(
            row.get(
                "cadence_scale",
                1.0,
            )
        )

        window_minutes = float(
            row["window_minutes"]
        )

        total_steps += (
            cadence
            * cadence_scale
            * window_minutes
        )

    return total_steps


def estimate_walking_distance(
    rows: list[dict[str, str]],
) -> float:

    """Estimate distance walked in metres."""

    total_metres = 0.0

    for row in rows:

        activity = row["activity"]

        if activity not in WALKING_ACTIVITIES:
            continue

        speed = WALKING_SPEED_M_PER_S.get(
            activity,
            0.9,
        )

        speed_scale = float(
            row.get(
                "walking_speed_scale",
                1.0,
            )
        )

        duration_seconds = (
            float(row["window_minutes"])
            * 60
        )

        total_metres += (
            speed
            * speed_scale
            * duration_seconds
        )

    return total_metres


def calculate_day_features(
    rows: list[dict[str, str]],
) -> dict[str, object]:

    activities = [
        row["activity"]
        for row in rows
    ]

    window_minutes = [
        float(row["window_minutes"])
        for row in rows
    ]

    total_minutes = sum(
        window_minutes
    )

    active_minutes = sum(
        float(row["window_minutes"])
        for row in rows
        if row["activity"]
        in ACTIVE_ACTIVITIES
    )

    walking_minutes = sum(
        float(row["window_minutes"])
        for row in rows
        if row["activity"]
        in WALKING_ACTIVITIES
    )

    sedentary_minutes = sum(
        float(row["window_minutes"])
        for row in rows
        if row["activity"]
        in INACTIVE_ACTIVITIES
    )

    sitting_minutes = sum(
        float(row["window_minutes"])
        for row in rows
        if row["activity"]
        == "SITTING"
    )

    standing_minutes = sum(
        float(row["window_minutes"])
        for row in rows
        if row["activity"]
        == "STANDING"
    )

    sleep_minutes = sum(
        float(row["window_minutes"])
        for row in rows
        if row["activity"]
        == "SLEEP"
    )

    lying_minutes = sum(
        float(row["window_minutes"])
        for row in rows
        if row["activity"]
        == "LYING"
    )

    sit_to_stand_count = sum(
        1
        for activity in activities
        if activity == "SIT_TO_STAND"
    )

    stand_to_sit_count = sum(
        1
        for activity in activities
        if activity == "STAND_TO_SIT"
    )

    turn_count = sum(
        1
        for activity in activities
        if activity == "TURNING"
    )

    bending_count = sum(
        1
        for activity in activities
        if activity == "BENDING"
    )

    walking_episodes = count_episodes(
        activities,
        WALKING_ACTIVITIES,
    )

    prolonged_inactive_periods = (
        count_prolonged_inactive_periods(
            activities,
            minimum_minutes=60,
        )
    )

    acc_magnitudes = []

    gyro_magnitudes = []

    for row in rows:

        acc_magnitudes.append(
            vector_magnitude(
                float(row["acc_x"]),
                float(row["acc_y"]),
                float(row["acc_z"]),
            )
        )

        gyro_magnitudes.append(
            vector_magnitude(
                float(row["gyro_x"]),
                float(row["gyro_y"]),
                float(row["gyro_z"]),
            )
        )

    average_acceleration_magnitude = mean(
        acc_magnitudes
    )

    acceleration_std = (
        standard_deviation(
            acc_magnitudes
        )
    )

    average_gyro_magnitude = mean(
        gyro_magnitudes
    )

    gyro_std = standard_deviation(
        gyro_magnitudes
    )

    # A simple generic movement-intensity measure.
    movement_intensity = mean(
        [
            acc + gyro
            for acc, gyro
            in zip(
                acc_magnitudes,
                gyro_magnitudes,
            )
        ]
    )

    daily_movement_variability = (
        standard_deviation(
            [
                acc + gyro
                for acc, gyro
                in zip(
                    acc_magnitudes,
                    gyro_magnitudes,
                )
            ]
        )
    )

    fragmentation = (
        calculate_fragmentation(
            activities
        )
    )

    estimated_steps = estimate_steps(
        rows
    )

    walking_distance_m = (
        estimate_walking_distance(
            rows
        )
    )

    if walking_minutes > 0:

        estimated_cadence = (
            estimated_steps
            / walking_minutes
        )

        estimated_walking_speed = (
            walking_distance_m
            / (
                walking_minutes
                * 60
            )
        )

    else:

        estimated_cadence = 0.0
        estimated_walking_speed = 0.0

    walking_cadences = []

    for row in rows:

        activity = row["activity"]

        if activity in WALKING_ACTIVITIES:

            cadence = (
                CADENCE_STEPS_PER_MIN.get(
                    activity,
                    100,
                )
                * float(
                    row.get(
                        "cadence_scale",
                        1.0,
                    )
                )
            )

            walking_cadences.append(
                cadence
            )

    stride_variability = (
        standard_deviation(
            walking_cadences
        )
    )

    day_number = int(
        rows[0]["day"]
    )

    date_value = (
        rows[0]["timestamp"][:10]
    )

    return {
        "day": day_number,
        "date": date_value,

        "total_observed_minutes": round(
            total_minutes,
            2,
        ),

        "total_active_minutes": round(
            active_minutes,
            2,
        ),

        "total_walking_minutes": round(
            walking_minutes,
            2,
        ),

        "sedentary_minutes": round(
            sedentary_minutes,
            2,
        ),

        "sitting_minutes": round(
            sitting_minutes,
            2,
        ),

        "standing_minutes": round(
            standing_minutes,
            2,
        ),

        "sleep_minutes": round(
            sleep_minutes,
            2,
        ),

        "lying_minutes": round(
            lying_minutes,
            2,
        ),

        "walking_episodes": (
            walking_episodes
        ),

        "sit_to_stand_events": (
            sit_to_stand_count
        ),

        "stand_to_sit_events": (
            stand_to_sit_count
        ),

        "turn_events": (
            turn_count
        ),

        "bending_events": (
            bending_count
        ),

        "prolonged_inactive_periods": (
            prolonged_inactive_periods
        ),

        "estimated_steps": round(
            estimated_steps
        ),

        "estimated_cadence_steps_per_min": round(
            estimated_cadence,
            2,
        ),

        "estimated_walking_speed_m_per_s": round(
            estimated_walking_speed,
            3,
        ),

        "estimated_walking_distance_m": round(
            walking_distance_m,
            2,
        ),

        "stride_variability": round(
            stride_variability,
            3,
        ),

        "mean_acceleration_magnitude": round(
            average_acceleration_magnitude,
            6,
        ),

        "acceleration_magnitude_std": round(
            acceleration_std,
            6,
        ),

        "mean_gyroscope_magnitude": round(
            average_gyro_magnitude,
            6,
        ),

        "gyroscope_magnitude_std": round(
            gyro_std,
            6,
        ),

        "movement_intensity": round(
            movement_intensity,
            6,
        ),

        "daily_movement_variability": round(
            daily_movement_variability,
            6,
        ),

        "activity_fragmentation": round(
            fragmentation,
            6,
        ),
    }


def extract_daily_features(
    rows: list[dict[str, str]],
) -> list[dict[str, object]]:

    grouped = defaultdict(list)

    for row in rows:

        grouped[int(row["day"])].append(
            row
        )

    daily_features = []

    for day in sorted(grouped):

        daily_features.append(
            calculate_day_features(
                grouped[day]
            )
        )

    return daily_features


def write_features(
    path: Path,
    features: list[dict[str, object]],
) -> None:

    if not features:
        raise ValueError(
            "No daily features generated."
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
                features[0]
            ),
        )

        writer.writeheader()

        writer.writerows(
            features
        )


def main() -> None:

    args = parse_args()

    rows = read_rows(
        args.input
    )

    features = extract_daily_features(
        rows
    )

    write_features(
        args.output,
        features,
    )

    print()
    print(
        f"Processed {len(rows):,} IMU windows"
    )

    print(
        f"Generated daily features for "
        f"{len(features)} days"
    )

    print(
        f"Output: {args.output}"
    )

    print()

    if features:

        first = features[0]

        print(
            "Day 1 example:"
        )

        print(
            f"  Active time: "
            f"{first['total_active_minutes']} min"
        )

        print(
            f"  Walking time: "
            f"{first['total_walking_minutes']} min"
        )

        print(
            f"  Estimated steps: "
            f"{first['estimated_steps']}"
        )

        print(
            f"  Sit-to-stand: "
            f"{first['sit_to_stand_events']}"
        )

        print(
            f"  Turns: "
            f"{first['turn_events']}"
        )

        print(
            f"  Movement intensity: "
            f"{first['movement_intensity']}"
        )


if __name__ == "__main__":
    main()