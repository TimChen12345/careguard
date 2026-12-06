"""Generate reproducible synthetic elderly daily IMU data.

The generator uses the UNSW IMU sample as the statistical reference for
basic sensor behaviour, then expands it into a realistic 30-day elderly
daily-activity simulation.

The pipeline includes:

1. Activity-conditioned six-axis IMU generation.
2. A realistic 24-hour activity schedule.
3. Controlled day-to-day variability for the SAME elderly subject.
4. Expanded activity labels.
5. Sensor noise, bias and slow drift.
6. Wearing-position and orientation variation.
7. Reproducible generation using a fixed random seed.

The output uses one-minute windows rather than millions of raw high-frequency
samples. Each row still contains six-axis IMU values and metadata describing
the simulated wearing condition.
"""

from __future__ import annotations

import argparse
import csv
import math
import random
from collections import Counter, defaultdict
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path

from simulation_config import (
    ACC_BIAS_STD,
    ACC_DRIFT_STD_PER_MINUTE,
    ACC_NOISE_STD,
    ACTIVITY_LABELS,
    DAILY_ACTIVITY_SCALE_RANGE,
    DAILY_CADENCE_SCALE_RANGE,
    DAILY_SLEEP_VARIATION_MINUTES,
    DAILY_WALKING_SPEED_SCALE_RANGE,
    DEFAULT_SEED,
    GYRO_BIAS_STD,
    GYRO_DRIFT_STD_PER_MINUTE,
    GYRO_NOISE_STD,
    ORIENTATION_VARIATION_DEG,
    POSITION_VARIATION_M,
    SIMULATION_DAYS,
    SIMULATION_MODEL,
    SUBJECT_ID,
    SUPPORTED_SENSOR_POSITIONS,
)


# ---------------------------------------------------------------------------
# Existing UNSW CSV sensor columns
# ---------------------------------------------------------------------------

NUMERIC_FIELDS = (
    "acc_x",
    "acc_y",
    "acc_z",
    "gyro_x",
    "gyro_y",
    "gyro_z",
)


# Labels available in the original UNSW sample.
BASE_SAMPLE_LABELS = (
    "INACTIVE",
    "SIT_TO_STAND",
    "SITTING",
    "STANDING",
    "WALKING",
)


# Expanded labels required by the project.
LABELS = ACTIVITY_LABELS

MODEL_NAME = SIMULATION_MODEL


# ---------------------------------------------------------------------------
# Mapping expanded activities to the closest UNSW sensor distribution.
#
# The original sample does not contain every activity required by the project.
# Therefore, related activities reuse an appropriate empirical sensor
# distribution and are then modified below to create activity-specific motion.
# ---------------------------------------------------------------------------

SENSOR_SOURCE_MAP = {
    "SLEEP": "INACTIVE",
    "LYING": "INACTIVE",

    "SITTING": "SITTING",
    "STANDING": "STANDING",

    "SIT_TO_STAND": "SIT_TO_STAND",
    "STAND_TO_SIT": "SIT_TO_STAND",

    "WALKING": "WALKING",
    "SLOW_WALKING": "WALKING",
    "FAST_WALKING": "WALKING",
    "OUTDOOR_WALKING": "WALKING",

    "TURNING": "STANDING",
    "BENDING": "STANDING",

    "HOUSEHOLD_ACTIVITY": "STANDING",

    "GETTING_OUT_OF_BED": "SIT_TO_STAND",
    "GOING_TO_BED": "SIT_TO_STAND",
}


# ---------------------------------------------------------------------------
# Command-line arguments
# ---------------------------------------------------------------------------

def parse_args() -> argparse.Namespace:
    root = Path(__file__).resolve().parent.parent

    parser = argparse.ArgumentParser(description=__doc__)

    parser.add_argument(
        "--sample",
        type=Path,
        default=root / "imu_data" / "sample_imu_multiday(UNSW).csv",
    )

    parser.add_argument(
        "--output",
        type=Path,
        default=root / "imu_data" / "generated_imu_august_2026.csv",
    )

    parser.add_argument(
        "--start-date",
        default="2026-08-01",
    )

    parser.add_argument(
        "--days",
        type=int,
        default=SIMULATION_DAYS,
    )

    parser.add_argument(
        "--seed",
        type=int,
        default=DEFAULT_SEED,
    )

    return parser.parse_args()


# ---------------------------------------------------------------------------
# Read real/sample IMU reference data
# ---------------------------------------------------------------------------

def read_sample(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8-sig") as file:
        rows = list(csv.DictReader(file))

    if not rows:
        raise ValueError(f"No rows found in sample file: {path}")

    required_columns = {
        "timestamp",
        "label",
        *NUMERIC_FIELDS,
    }

    missing = required_columns - set(rows[0])

    if missing:
        raise ValueError(
            f"Sample is missing columns: {', '.join(sorted(missing))}"
        )

    return rows


# ---------------------------------------------------------------------------
# Fit statistical model from sample
# ---------------------------------------------------------------------------

def fit_activity_model(
    rows: list[dict[str, str]],
) -> tuple[dict, dict]:

    values: dict[str, dict[str, list[float]]] = defaultdict(
        lambda: defaultdict(list)
    )

    transitions: dict[str, Counter[str]] = defaultdict(Counter)

    previous = None

    for row in sorted(rows, key=lambda row: row["timestamp"]):

        label = row["label"].strip().upper()

        if label not in BASE_SAMPLE_LABELS:
            continue

        for field in NUMERIC_FIELDS:
            values[label][field].append(float(row[field]))

        if previous is not None:
            transitions[previous][label] += 1

        previous = label

    stats = {}

    for label in BASE_SAMPLE_LABELS:

        stats[label] = {}

        for field in NUMERIC_FIELDS:

            series = values[label][field]

            if not series:
                raise ValueError(
                    f"No reference samples found for activity '{label}' "
                    f"and field '{field}'."
                )

            mean = sum(series) / len(series)

            variance = (
                sum((value - mean) ** 2 for value in series)
                / len(series)
            )

            stats[label][field] = (
                mean,
                max(math.sqrt(variance), 0.0005),
            )

    return stats, transitions


# ---------------------------------------------------------------------------
# Utility
# ---------------------------------------------------------------------------

def weighted_choice(
    rng: random.Random,
    options: list[tuple[str, float]],
) -> str:

    total = sum(weight for _, weight in options)

    if total <= 0:
        raise ValueError("Activity option weights must be positive.")

    cursor = rng.random() * total

    for value, weight in options:

        cursor -= weight

        if cursor <= 0:
            return value

    return options[-1][0]


# ---------------------------------------------------------------------------
# Controlled variation for one elderly person
# ---------------------------------------------------------------------------

def generate_day_profile(
    rng: random.Random,
    day_index: int,
) -> dict[str, float | int | str]:

    activity_scale = rng.uniform(
        *DAILY_ACTIVITY_SCALE_RANGE
    )

    walking_speed_scale = rng.uniform(
        *DAILY_WALKING_SPEED_SCALE_RANGE
    )

    cadence_scale = rng.uniform(
        *DAILY_CADENCE_SCALE_RANGE
    )

    sleep_shift = rng.randint(
        -DAILY_SLEEP_VARIATION_MINUTES,
        DAILY_SLEEP_VARIATION_MINUTES,
    )

    sensor_position = rng.choice(
        SUPPORTED_SENSOR_POSITIONS
    )

    orientation_x = rng.uniform(
        -ORIENTATION_VARIATION_DEG,
        ORIENTATION_VARIATION_DEG,
    )

    orientation_y = rng.uniform(
        -ORIENTATION_VARIATION_DEG,
        ORIENTATION_VARIATION_DEG,
    )

    orientation_z = rng.uniform(
        -ORIENTATION_VARIATION_DEG,
        ORIENTATION_VARIATION_DEG,
    )

    # A few days naturally have more/less activity.
    day_type_options = [
        ("NORMAL", 0.60),
        ("LOW_ACTIVITY", 0.18),
        ("HIGH_ACTIVITY", 0.14),
        ("MORE_WALKING", 0.08),
    ]

    day_type = weighted_choice(
        rng,
        day_type_options,
    )

    return {
        "day_index": day_index,
        "activity_scale": activity_scale,
        "walking_speed_scale": walking_speed_scale,
        "cadence_scale": cadence_scale,
        "sleep_shift": sleep_shift,
        "sensor_position": sensor_position,
        "orientation_x": orientation_x,
        "orientation_y": orientation_y,
        "orientation_z": orientation_z,
        "day_type": day_type,
    }


# ---------------------------------------------------------------------------
# 24-hour elderly daily activity profile
# ---------------------------------------------------------------------------

def schedule_options(
    day_index: int,
    minute: int,
    profile: dict[str, float | int | str],
) -> list[tuple[str, float]]:

    """Return realistic activity probabilities for one minute of the day."""

    sleep_shift = int(profile["sleep_shift"])

    wake_time = 390 + sleep_shift
    bed_time = 1290 + sleep_shift

    wake_time = max(330, min(450, wake_time))
    bed_time = max(1230, min(1350, bed_time))

    activity_scale = float(profile["activity_scale"])
    day_type = str(profile["day_type"])

    walking_multiplier = activity_scale

    if day_type == "LOW_ACTIVITY":
        walking_multiplier *= 0.65

    elif day_type == "HIGH_ACTIVITY":
        walking_multiplier *= 1.25

    elif day_type == "MORE_WALKING":
        walking_multiplier *= 1.45

    exercise_day = day_index % 7 in (1, 3, 6)

    # ------------------------------------------------------------------
    # Night
    # ------------------------------------------------------------------

    if minute < wake_time or minute >= bed_time:

        return [
            ("SLEEP", 0.94),
            ("LYING", 0.05),
            ("TURNING", 0.01),
        ]

    # ------------------------------------------------------------------
    # Wake-up
    # ------------------------------------------------------------------

    if minute < wake_time + 30:

        return [
            ("GETTING_OUT_OF_BED", 0.06),
            ("SITTING", 0.34),
            ("STANDING", 0.22),
            ("SLOW_WALKING", 0.16 * walking_multiplier),
            ("TURNING", 0.08),
            ("BENDING", 0.05),
            ("HOUSEHOLD_ACTIVITY", 0.09),
        ]

    # ------------------------------------------------------------------
    # Morning personal care / breakfast
    # ------------------------------------------------------------------

    if minute < 540:

        return [
            ("SITTING", 0.43),
            ("STANDING", 0.18),
            ("SIT_TO_STAND", 0.035),
            ("STAND_TO_SIT", 0.035),
            ("SLOW_WALKING", 0.08 * walking_multiplier),
            ("HOUSEHOLD_ACTIVITY", 0.18),
            ("TURNING", 0.04),
            ("BENDING", 0.035),
        ]

    # ------------------------------------------------------------------
    # Morning activity / walking
    # ------------------------------------------------------------------

    if minute < 660:

        if exercise_day:

            return [
                ("SITTING", 0.30),
                ("STANDING", 0.15),
                ("WALKING", 0.16 * walking_multiplier),
                ("OUTDOOR_WALKING", 0.16 * walking_multiplier),
                ("SLOW_WALKING", 0.05),
                ("HOUSEHOLD_ACTIVITY", 0.09),
                ("TURNING", 0.04),
                ("SIT_TO_STAND", 0.025),
                ("STAND_TO_SIT", 0.025),
            ]

        return [
            ("SITTING", 0.48),
            ("STANDING", 0.18),
            ("SLOW_WALKING", 0.08 * walking_multiplier),
            ("WALKING", 0.06 * walking_multiplier),
            ("HOUSEHOLD_ACTIVITY", 0.12),
            ("TURNING", 0.03),
            ("SIT_TO_STAND", 0.025),
            ("STAND_TO_SIT", 0.025),
        ]

    # ------------------------------------------------------------------
    # Late morning
    # ------------------------------------------------------------------

    if minute < 780:

        return [
            ("SITTING", 0.58),
            ("STANDING", 0.16),
            ("SLOW_WALKING", 0.06 * walking_multiplier),
            ("HOUSEHOLD_ACTIVITY", 0.11),
            ("TURNING", 0.035),
            ("BENDING", 0.025),
            ("SIT_TO_STAND", 0.025),
            ("STAND_TO_SIT", 0.025),
        ]

    # ------------------------------------------------------------------
    # Lunch / afternoon rest
    # ------------------------------------------------------------------

    if minute < 900:

        return [
            ("SITTING", 0.64),
            ("STANDING", 0.12),
            ("SLOW_WALKING", 0.045 * walking_multiplier),
            ("HOUSEHOLD_ACTIVITY", 0.08),
            ("LYING", 0.06),
            ("SIT_TO_STAND", 0.025),
            ("STAND_TO_SIT", 0.025),
        ]

    # ------------------------------------------------------------------
    # Afternoon activity
    # ------------------------------------------------------------------

    if minute < 1020:

        if exercise_day:

            return [
                ("SITTING", 0.39),
                ("STANDING", 0.15),
                ("WALKING", 0.10 * walking_multiplier),
                ("OUTDOOR_WALKING", 0.11 * walking_multiplier),
                ("HOUSEHOLD_ACTIVITY", 0.13),
                ("TURNING", 0.04),
                ("BENDING", 0.03),
                ("SIT_TO_STAND", 0.025),
                ("STAND_TO_SIT", 0.025),
            ]

        return [
            ("SITTING", 0.50),
            ("STANDING", 0.17),
            ("SLOW_WALKING", 0.07 * walking_multiplier),
            ("WALKING", 0.04 * walking_multiplier),
            ("HOUSEHOLD_ACTIVITY", 0.12),
            ("TURNING", 0.03),
            ("SIT_TO_STAND", 0.025),
            ("STAND_TO_SIT", 0.025),
        ]

    # ------------------------------------------------------------------
    # Late afternoon rest
    # ------------------------------------------------------------------

    if minute < 1140:

        return [
            ("SITTING", 0.61),
            ("STANDING", 0.13),
            ("SLOW_WALKING", 0.045 * walking_multiplier),
            ("HOUSEHOLD_ACTIVITY", 0.08),
            ("LYING", 0.05),
            ("TURNING", 0.025),
            ("SIT_TO_STAND", 0.025),
            ("STAND_TO_SIT", 0.025),
        ]

    # ------------------------------------------------------------------
    # Dinner
    # ------------------------------------------------------------------

    if minute < 1230:

        return [
            ("SITTING", 0.52),
            ("STANDING", 0.14),
            ("HOUSEHOLD_ACTIVITY", 0.16),
            ("SLOW_WALKING", 0.055 * walking_multiplier),
            ("TURNING", 0.035),
            ("BENDING", 0.025),
            ("SIT_TO_STAND", 0.025),
            ("STAND_TO_SIT", 0.025),
        ]

    # ------------------------------------------------------------------
    # Evening
    # ------------------------------------------------------------------

    if minute < bed_time - 20:

        return [
            ("SITTING", 0.61),
            ("STANDING", 0.10),
            ("SLOW_WALKING", 0.05 * walking_multiplier),
            ("HOUSEHOLD_ACTIVITY", 0.07),
            ("TURNING", 0.025),
            ("LYING", 0.08),
            ("SIT_TO_STAND", 0.02),
            ("STAND_TO_SIT", 0.025),
        ]

    # ------------------------------------------------------------------
    # Going to bed
    # ------------------------------------------------------------------

    return [
        ("GOING_TO_BED", 0.08),
        ("STANDING", 0.12),
        ("SLOW_WALKING", 0.08),
        ("SITTING", 0.32),
        ("LYING", 0.35),
        ("TURNING", 0.05),
    ]


# ---------------------------------------------------------------------------
# Markov smoothing
# ---------------------------------------------------------------------------

def markov_label(
    rng: random.Random,
    previous: str | None,
    intended: list[tuple[str, float]],
    transitions: dict[str, Counter[str]],
) -> str:
    """Choose an activity while preserving realistic episode duration.

    Daily schedule probabilities determine which activities are plausible
    at the current time, but activity persistence prevents unrealistic
    minute-by-minute switching.
    """

    if previous is None:
        return weighted_choice(rng, intended)

    intended_labels = {
        label
        for label, _ in intended
    }

    # Probability that the current activity continues for another minute.
    #
    # Higher values create realistic multi-minute episodes for sleeping,
    # sitting and walking instead of re-sampling the state every minute.
    persistence_probability = {
        "SLEEP": 0.995,
        "LYING": 0.94,

        "SITTING": 0.94,
        "STANDING": 0.82,

        "WALKING": 0.88,
        "SLOW_WALKING": 0.90,
        "FAST_WALKING": 0.82,
        "OUTDOOR_WALKING": 0.93,

        "HOUSEHOLD_ACTIVITY": 0.88,

        "TURNING": 0.20,
        "BENDING": 0.15,

        "SIT_TO_STAND": 0.05,
        "STAND_TO_SIT": 0.05,

        "GETTING_OUT_OF_BED": 0.05,
        "GOING_TO_BED": 0.05,
    }

    # Continue the existing episode if that activity is still plausible
    # during the current time-of-day block.
    if previous in intended_labels:

        persistence = persistence_probability.get(
            previous,
            0.70,
        )

        if rng.random() < persistence:
            return previous

    # Otherwise choose a new activity from the daily schedule.
    previous_source = SENSOR_SOURCE_MAP.get(
        previous,
        previous,
    )

    learned_transitions = transitions.get(
        previous_source
    )

    if not learned_transitions:
        return weighted_choice(
            rng,
            intended,
        )

    adjusted_options = []

    for label, weight in intended:

        source_label = SENSOR_SOURCE_MAP.get(
            label,
            label,
        )

        learned_count = learned_transitions.get(
            source_label,
            0,
        )

        adjusted_weight = (
            weight
            * (
                1.0
                + min(
                    learned_count,
                    20,
                )
                * 0.025
            )
        )

        adjusted_options.append(
            (
                label,
                adjusted_weight,
            )
        )

    return weighted_choice(
        rng,
        adjusted_options,
    )


# ---------------------------------------------------------------------------
# Simple 3D rotation
# ---------------------------------------------------------------------------

def rotate_vector(
    x: float,
    y: float,
    z: float,
    angle_x_deg: float,
    angle_y_deg: float,
    angle_z_deg: float,
) -> tuple[float, float, float]:

    ax = math.radians(angle_x_deg)
    ay = math.radians(angle_y_deg)
    az = math.radians(angle_z_deg)

    # X rotation
    y, z = (
        y * math.cos(ax) - z * math.sin(ax),
        y * math.sin(ax) + z * math.cos(ax),
    )

    # Y rotation
    x, z = (
        x * math.cos(ay) + z * math.sin(ay),
        -x * math.sin(ay) + z * math.cos(ay),
    )

    # Z rotation
    x, y = (
        x * math.cos(az) - y * math.sin(az),
        x * math.sin(az) + y * math.cos(az),
    )

    return x, y, z


# ---------------------------------------------------------------------------
# Activity-specific sensor behaviour
# ---------------------------------------------------------------------------

def apply_activity_adjustment(
    values: dict[str, float],
    label: str,
    minute_index: int,
    profile: dict[str, float | int | str],
) -> None:

    phase = minute_index * 0.65

    speed_scale = float(
        profile["walking_speed_scale"]
    )

    cadence_scale = float(
        profile["cadence_scale"]
    )

    # ---------------------------------------------------------------
    # Walking
    # ---------------------------------------------------------------

    if label in {
        "WALKING",
        "SLOW_WALKING",
        "FAST_WALKING",
        "OUTDOOR_WALKING",
    }:

        intensity = {
            "SLOW_WALKING": 0.72,
            "WALKING": 1.00,
            "FAST_WALKING": 1.30,
            "OUTDOOR_WALKING": 1.08,
        }[label]

        intensity *= speed_scale

        walking_phase = phase * cadence_scale

        values["acc_x"] *= intensity
        values["acc_y"] *= intensity

        values["acc_z"] += (
            0.025
            * intensity
            * math.sin(walking_phase)
        )

        values["gyro_x"] *= intensity
        values["gyro_y"] += (
            0.018
            * intensity
            * math.cos(walking_phase)
        )

        values["gyro_z"] *= intensity

    # ---------------------------------------------------------------
    # Turning
    # ---------------------------------------------------------------

    elif label == "TURNING":

        values["gyro_z"] += (
            0.07
            * math.sin(phase)
        )

        values["gyro_y"] += (
            0.025
            * math.cos(phase)
        )

    # ---------------------------------------------------------------
    # Bending
    # ---------------------------------------------------------------

    elif label == "BENDING":

        values["acc_x"] += (
            0.03
            * math.sin(phase)
        )

        values["gyro_y"] += (
            0.045
            * math.cos(phase)
        )

    # ---------------------------------------------------------------
    # Household movement
    # ---------------------------------------------------------------

    elif label == "HOUSEHOLD_ACTIVITY":

        values["acc_x"] += (
            0.018
            * math.sin(phase)
        )

        values["acc_y"] += (
            0.014
            * math.cos(phase * 0.8)
        )

        values["gyro_z"] += (
            0.020
            * math.sin(phase * 0.6)
        )

    # ---------------------------------------------------------------
    # Stand-to-sit
    # ---------------------------------------------------------------

    elif label == "STAND_TO_SIT":

        values["acc_z"] *= 0.92

        values["gyro_y"] *= -0.85

    # ---------------------------------------------------------------
    # Getting out of bed
    # ---------------------------------------------------------------

    elif label == "GETTING_OUT_OF_BED":

        values["acc_x"] *= 0.85
        values["acc_z"] *= 0.90
        values["gyro_y"] *= 1.15

    # ---------------------------------------------------------------
    # Going to bed
    # ---------------------------------------------------------------

    elif label == "GOING_TO_BED":

        values["acc_x"] *= 0.78
        values["acc_z"] *= 0.82
        values["gyro_y"] *= -0.95

    # ---------------------------------------------------------------
    # Sleep
    # ---------------------------------------------------------------

    elif label == "SLEEP":

        for field in NUMERIC_FIELDS:
            values[field] *= 0.25

    # ---------------------------------------------------------------
    # Lying
    # ---------------------------------------------------------------

    elif label == "LYING":

        for field in NUMERIC_FIELDS:
            values[field] *= 0.40


# ---------------------------------------------------------------------------
# Sensor generation
# ---------------------------------------------------------------------------

def sample_sensor_values(
    rng: random.Random,
    label: str,
    stats: dict,
    minute_index: int,
    profile: dict[str, float | int | str],
    bias: dict[str, float],
    drift: dict[str, float],
) -> dict[str, float]:

    source_label = SENSOR_SOURCE_MAP[label]

    values = {}

    for field in NUMERIC_FIELDS:

        mean, std = stats[source_label][field]

        values[field] = rng.gauss(
            mean,
            std,
        )

    # Add activity-specific dynamics.
    apply_activity_adjustment(
        values,
        label,
        minute_index,
        profile,
    )

    # Add fixed sensor bias + slowly changing drift.
    for field in NUMERIC_FIELDS:

        values[field] += bias[field]
        values[field] += drift[field]

    # Add random measurement noise.
    for field in (
        "acc_x",
        "acc_y",
        "acc_z",
    ):

        values[field] += rng.gauss(
            0,
            ACC_NOISE_STD,
        )

    for field in (
        "gyro_x",
        "gyro_y",
        "gyro_z",
    ):

        values[field] += rng.gauss(
            0,
            GYRO_NOISE_STD,
        )

    # Simulate imperfect wearing orientation.
    acc = rotate_vector(
        values["acc_x"],
        values["acc_y"],
        values["acc_z"],
        float(profile["orientation_x"]),
        float(profile["orientation_y"]),
        float(profile["orientation_z"]),
    )

    gyro = rotate_vector(
        values["gyro_x"],
        values["gyro_y"],
        values["gyro_z"],
        float(profile["orientation_x"]),
        float(profile["orientation_y"]),
        float(profile["orientation_z"]),
    )

    values["acc_x"] = acc[0]
    values["acc_y"] = acc[1]
    values["acc_z"] = acc[2]

    values["gyro_x"] = gyro[0]
    values["gyro_y"] = gyro[1]
    values["gyro_z"] = gyro[2]

    return values


# ---------------------------------------------------------------------------
# Initial sensor bias
# ---------------------------------------------------------------------------

def create_sensor_bias(
    rng: random.Random,
) -> dict[str, float]:

    return {
        "acc_x": rng.gauss(0, ACC_BIAS_STD),
        "acc_y": rng.gauss(0, ACC_BIAS_STD),
        "acc_z": rng.gauss(0, ACC_BIAS_STD),

        "gyro_x": rng.gauss(0, GYRO_BIAS_STD),
        "gyro_y": rng.gauss(0, GYRO_BIAS_STD),
        "gyro_z": rng.gauss(0, GYRO_BIAS_STD),
    }


def create_sensor_drift() -> dict[str, float]:

    return {
        field: 0.0
        for field in NUMERIC_FIELDS
    }


def update_sensor_drift(
    rng: random.Random,
    drift: dict[str, float],
) -> None:

    for field in (
        "acc_x",
        "acc_y",
        "acc_z",
    ):

        drift[field] += rng.gauss(
            0,
            ACC_DRIFT_STD_PER_MINUTE,
        )

    for field in (
        "gyro_x",
        "gyro_y",
        "gyro_z",
    ):

        drift[field] += rng.gauss(
            0,
            GYRO_DRIFT_STD_PER_MINUTE,
        )


# ---------------------------------------------------------------------------
# Generate complete simulation
# ---------------------------------------------------------------------------

def generate_rows(
    sample_rows: list[dict[str, str]],
    start: date,
    days: int,
    seed: int,
) -> list[dict[str, object]]:

    stats, transitions = fit_activity_model(
        sample_rows
    )

    rng = random.Random(seed)

    rows = []

    previous = None

    total_minutes = days * 24 * 60

    # Generate one normal-variation profile for each simulated day.
    day_profiles = {
        day_index: generate_day_profile(
            rng,
            day_index,
        )
        for day_index in range(days)
    }

    # Each day gets a slightly different sensor bias.
    daily_bias = {
        day_index: create_sensor_bias(
            rng
        )
        for day_index in range(days)
    }

    # Drift starts at zero at the beginning of each day.
    daily_drift = {
        day_index: create_sensor_drift()
        for day_index in range(days)
    }

    # ---------------------------------------------------------------
    # Generate every one-minute window
    # ---------------------------------------------------------------

    for index in range(total_minutes):

        day_index, minute = divmod(
            index,
            24 * 60,
        )

        profile = day_profiles[
            day_index
        ]

        timestamp = datetime.combine(
            start
            + timedelta(
                days=day_index
            ),
            time(
                minute // 60,
                minute % 60,
            ),
            tzinfo=timezone.utc,
        )

        intended = schedule_options(
            day_index,
            minute,
            profile,
        )

        candidate_label = markov_label(
            rng,
            previous,
            intended,
            transitions,
        )

        # -----------------------------------------------------------
        # Explicit sit/stand transition events
        # -----------------------------------------------------------
        #
        # A transition minute is labelled SIT_TO_STAND or
        # STAND_TO_SIT, while candidate_label represents the
        # posture/activity reached after that transition.

        if (
            previous == "SITTING"
            and candidate_label
            in {
                "STANDING",
                "WALKING",
                "SLOW_WALKING",
                "FAST_WALKING",
                "OUTDOOR_WALKING",
                "HOUSEHOLD_ACTIVITY",
            }
        ):

            label = "SIT_TO_STAND"

        elif (
            previous
            in {
                "STANDING",
                "WALKING",
                "SLOW_WALKING",
                "FAST_WALKING",
                "OUTDOOR_WALKING",
                "HOUSEHOLD_ACTIVITY",
            }
            and candidate_label
            == "SITTING"
        ):

            label = "STAND_TO_SIT"

        else:

            label = candidate_label

        if label in {
            "WALKING",
            "SLOW_WALKING",
            "FAST_WALKING",
            "OUTDOOR_WALKING",
            "HOUSEHOLD_ACTIVITY",
            "STANDING",
        }:

            if rng.random() < 0.045:

                label = "TURNING"

        # -----------------------------------------------------------
        # Sensor drift update
        # -----------------------------------------------------------

        drift = daily_drift[
            day_index
        ]

        update_sensor_drift(
            rng,
            drift,
        )

        # -----------------------------------------------------------
        # Generate six-axis IMU
        # -----------------------------------------------------------

        sensors = sample_sensor_values(
            rng,
            label,
            stats,
            index,
            profile,
            daily_bias[
                day_index
            ],
            drift,
        )

        # Small positional variation representing chest-mounted IMU
        # movement relative to the nominal attachment location.
        position_offset_x = rng.uniform(
            -POSITION_VARIATION_M,
            POSITION_VARIATION_M,
        )

        position_offset_y = rng.uniform(
            -POSITION_VARIATION_M,
            POSITION_VARIATION_M,
        )

        position_offset_z = rng.uniform(
            -POSITION_VARIATION_M,
            POSITION_VARIATION_M,
        )

        # -----------------------------------------------------------
        # IMPORTANT:
        # This append MUST remain inside the for-loop.
        # -----------------------------------------------------------

        rows.append(
            {
                "timestamp": (
                    timestamp
                    .isoformat(
                        timespec="milliseconds"
                    )
                    .replace(
                        "+00:00",
                        "Z",
                    )
                ),

                "day": (
                    day_index + 1
                ),

                "subject_id": SUBJECT_ID,

                **{
                    field: round(
                        sensors[field],
                        5,
                    )
                    for field
                    in NUMERIC_FIELDS
                },

                "sample_rate_hz": 1,

                "window_minutes": 1,

                "battery_level": max(
                    74,
                    96
                    - int(
                        index
                        / total_minutes
                        * 22
                    ),
                ),

                "wear_status": "WORN",

                "label": label,

                "activity": label,

                "signal_quality": round(
                    max(
                        0.88,
                        min(
                            0.99,
                            rng.gauss(
                                0.965,
                                0.015,
                            ),
                        ),
                    ),
                    3,
                ),

                "sensor_position": profile[
                    "sensor_position"
                ],

                "sensor_position_offset_x_m": round(
                    position_offset_x,
                    4,
                ),

                "sensor_position_offset_y_m": round(
                    position_offset_y,
                    4,
                ),

                "sensor_position_offset_z_m": round(
                    position_offset_z,
                    4,
                ),

                "orientation_x_deg": round(
                    float(
                        profile[
                            "orientation_x"
                        ]
                    ),
                    2,
                ),

                "orientation_y_deg": round(
                    float(
                        profile[
                            "orientation_y"
                        ]
                    ),
                    2,
                ),

                "orientation_z_deg": round(
                    float(
                        profile[
                            "orientation_z"
                        ]
                    ),
                    2,
                ),

                "day_activity_scale": round(
                    float(
                        profile[
                            "activity_scale"
                        ]
                    ),
                    3,
                ),

                "walking_speed_scale": round(
                    float(
                        profile[
                            "walking_speed_scale"
                        ]
                    ),
                    3,
                ),

                "cadence_scale": round(
                    float(
                        profile[
                            "cadence_scale"
                        ]
                    ),
                    3,
                ),

                "day_type": profile[
                    "day_type"
                ],

                "generation_model": (
                    MODEL_NAME
                ),

                "simulation_id": (
                    f"{SUBJECT_ID}_"
                    f"{start.isoformat()}_"
                    f"day_"
                    f"{day_index + 1:02d}"
                ),
            }
        )

        # -----------------------------------------------------------
        # Preserve the resulting state after transition events.
        # -----------------------------------------------------------

        if label in {
            "SIT_TO_STAND",
            "STAND_TO_SIT",
        }:

            previous = (
                candidate_label
            )

        else:

            previous = label

    # IMPORTANT:
    # return is outside the loop.
    return rows


# ---------------------------------------------------------------------------
# CSV output
# ---------------------------------------------------------------------------

def write_rows(
    path: Path,
    rows: list[dict[str, object]],
) -> None:

    if not rows:
        raise ValueError(
            "No rows were generated."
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
            fieldnames=list(rows[0]),
        )

        writer.writeheader()
        writer.writerows(rows)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main() -> None:

    args = parse_args()

    start = date.fromisoformat(
        args.start_date
    )

    if args.days <= 0:
        raise ValueError(
            "--days must be greater than zero"
        )

    sample_rows = read_sample(
        args.sample
    )

    rows = generate_rows(
        sample_rows,
        start,
        args.days,
        args.seed,
    )

    write_rows(
        args.output,
        rows,
    )

    print()
    print(
        f"Generated {len(rows):,} "
        "one-minute IMU windows"
    )

    print(
        "Date range: "
        f"{start.isoformat()} "
        "to "
        f"{(
            start
            + timedelta(days=args.days - 1)
        ).isoformat()}"
    )

    print(
        f"Simulated subject: {SUBJECT_ID}"
    )

    print(
        f"Number of days: {args.days}"
    )

    print(
        f"Activities: {len(LABELS)}"
    )

    print(
        f"Model: {MODEL_NAME}"
    )

    print(
        f"Seed: {args.seed}"
    )

    print(
        f"Output: {args.output}"
    )


if __name__ == "__main__":
    main()