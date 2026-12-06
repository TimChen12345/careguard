"""Generate a reproducible 30-day turning IMU dataset.

The base movement is taken from an OpenSim/Moco chest-IMU cycle.  This
script adds a bounded 90-degree yaw-turn observation layer so that every
daily trial contains exactly one turn.  The output intentionally matches
the legacy device schema used by the Turning Stability pipeline:

    elapsed_s, ax_g, ay_g, az_g, a_mag_g,
    gx_lsb, gy_lsb, gz_lsb, g_mag_lsb, counter_ms

This is synthetic data for pipeline development.  It is not a clinical
measurement and should not be described as a real older adult recording.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import random
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path
from typing import Iterable


OUTPUT_FIELDS = [
    "elapsed_s",
    "ax_g",
    "ay_g",
    "az_g",
    "a_mag_g",
    "gx_lsb",
    "gy_lsb",
    "gz_lsb",
    "g_mag_lsb",
    "counter_ms",
]
MANIFEST_FIELDS = [
    "day_number",
    "date",
    "file_name",
    "subject_id",
    "age_group",
    "label",
    "unstable_type",
    "turn_direction",
    "turn_angle_deg",
    "turning_start_s",
    "turning_end_s",
    "sample_rate_hz",
    "row_count",
    "gyro_range_dps",
    "gyro_dps_per_lsb",
    "sensor_position",
    "sensor_orientation",
    "source_method",
]

GRAVITY_MPS2 = 9.80665
GYRO_RANGE_DPS = 2000.0
GYRO_DPS_PER_LSB = 0.06103515625
TURN_ANGLE_DEG = 90.0
SOURCE_METHOD = "OpenSim + Moco base cycle + synthetic turning observation layer"
UNSTABLE_TYPES = (
    "pause_mid_turn",
    "corrective_steps",
    "trunk_sway",
    "speed_variation",
)


@dataclass(frozen=True)
class BaseSample:
    time_s: float
    acc_mps2: tuple[float, float, float]
    gyro_rads: tuple[float, float, float]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    root = Path(__file__).resolve().parents[4]
    default_cycle = root / "Data" / "Simulation" / "imu_data" / "opensim_moco" / "opensim_moco_chest_imu_cycle.csv"
    default_output = root / "Data" / "Simulation" / "imu_data" / "opensim_moco" / "30day" / "turning_stability"
    parser.add_argument("--base-cycle", type=Path, default=default_cycle)
    parser.add_argument("--output-dir", type=Path, default=default_output)
    parser.add_argument("--subject-id", default="SYN-OLDER-001")
    parser.add_argument("--start-date", default="2026-10-01")
    parser.add_argument("--days", type=int, default=30)
    parser.add_argument("--sample-rate", type=int, default=50)
    parser.add_argument("--duration", type=float, default=12.0)
    parser.add_argument("--turning-start", type=float, default=3.5)
    parser.add_argument("--turning-duration", type=float, default=2.5)
    parser.add_argument("--turn-angle-deg", type=float, default=TURN_ANGLE_DEG)
    parser.add_argument("--seed", type=int, default=20261012)
    return parser.parse_args()


def read_base_cycle(path: Path) -> list[BaseSample]:
    if not path.is_file():
        raise FileNotFoundError(f"OpenSim/Moco base cycle not found: {path}")
    with path.open(newline="", encoding="utf-8") as file:
        reader = csv.DictReader(file)
        required = {"timestamp_seconds", "acc_x", "acc_y", "acc_z", "gyro_x", "gyro_y", "gyro_z"}
        missing = required.difference(reader.fieldnames or [])
        if missing:
            raise ValueError(f"Base cycle is missing columns: {', '.join(sorted(missing))}")
        samples = [
            BaseSample(
                time_s=float(row["timestamp_seconds"]),
                acc_mps2=(float(row["acc_x"]), float(row["acc_y"]), float(row["acc_z"])),
                gyro_rads=(float(row["gyro_x"]), float(row["gyro_y"]), float(row["gyro_z"])),
            )
            for row in reader
        ]
    if len(samples) < 2 or samples[-1].time_s <= samples[0].time_s:
        raise ValueError("Base cycle must contain at least two increasing time samples")
    return samples


def interpolate(values: list[BaseSample], target_s: float) -> BaseSample:
    start = values[0].time_s
    end = values[-1].time_s
    duration = end - start
    wrapped = start + ((target_s - start) % duration)
    for index in range(1, len(values)):
        right = values[index]
        if wrapped <= right.time_s:
            left = values[index - 1]
            span = max(right.time_s - left.time_s, 1e-12)
            weight = (wrapped - left.time_s) / span
            acc = tuple(
                left.acc_mps2[axis] + weight * (right.acc_mps2[axis] - left.acc_mps2[axis])
                for axis in range(3)
            )
            gyro = tuple(
                left.gyro_rads[axis] + weight * (right.gyro_rads[axis] - left.gyro_rads[axis])
                for axis in range(3)
            )
            return BaseSample(wrapped, acc, gyro)
    return values[-1]


def smoothstep(value: float) -> float:
    value = max(0.0, min(1.0, value))
    return value * value * (3.0 - 2.0 * value)


def smoothstep_derivative(value: float) -> float:
    value = max(0.0, min(1.0, value))
    return 6.0 * value * (1.0 - value)


def turn_position_and_rate(
    progress: float,
    turn_duration_s: float,
    direction: float,
    turn_angle_deg: float,
    unstable_type: str | None,
) -> tuple[float, float]:
    """Return yaw in radians and yaw rate in radians/second."""

    angle_rad = math.radians(turn_angle_deg)
    u = max(0.0, min(1.0, progress))

    if unstable_type is None:
        position = angle_rad * smoothstep(u)
        derivative = angle_rad * smoothstep_derivative(u) / turn_duration_s
    elif unstable_type == "pause_mid_turn":
        # Reach 45 degrees, pause, then complete the turn.
        if u < 0.40:
            local = u / 0.40
            position = angle_rad * 0.5 * smoothstep(local)
            derivative = angle_rad * 0.5 * smoothstep_derivative(local) / (0.40 * turn_duration_s)
        elif u < 0.58:
            position = angle_rad * 0.5
            derivative = 0.0
        else:
            local = (u - 0.58) / 0.42
            position = angle_rad * (0.5 + 0.5 * smoothstep(local))
            derivative = angle_rad * 0.5 * smoothstep_derivative(local) / (0.42 * turn_duration_s)
    elif unstable_type == "corrective_steps":
        position = angle_rad * smoothstep(u)
        correction = math.radians(5.0) * math.sin(4.0 * math.pi * u) * math.sin(math.pi * u)
        correction_rate = math.radians(5.0) * (
            4.0 * math.pi * math.cos(4.0 * math.pi * u) * math.sin(math.pi * u)
            + math.pi * math.sin(4.0 * math.pi * u) * math.cos(math.pi * u)
        ) / turn_duration_s
        position += correction
        derivative = angle_rad * smoothstep_derivative(u) / turn_duration_s + correction_rate
    elif unstable_type == "trunk_sway":
        position = angle_rad * smoothstep(u)
        sway = math.radians(3.0) * math.sin(2.0 * math.pi * u) * math.sin(math.pi * u)
        sway_rate = math.radians(3.0) * (
            2.0 * math.pi * math.cos(2.0 * math.pi * u) * math.sin(math.pi * u)
            + math.pi * math.sin(2.0 * math.pi * u) * math.cos(math.pi * u)
        ) / turn_duration_s
        position += sway
        derivative = angle_rad * smoothstep_derivative(u) / turn_duration_s + sway_rate
    elif unstable_type == "speed_variation":
        # The integrated position still ends at exactly 90 degrees, but the
        # velocity has two uneven phases.
        if u < 0.30:
            local = u / 0.30
            position = angle_rad * 0.20 * smoothstep(local)
            derivative = angle_rad * 0.20 * smoothstep_derivative(local) / (0.30 * turn_duration_s)
        else:
            local = (u - 0.30) / 0.70
            position = angle_rad * (0.20 + 0.80 * smoothstep(local))
            derivative = angle_rad * 0.80 * smoothstep_derivative(local) / (0.70 * turn_duration_s)
    else:
        raise ValueError(f"Unknown unstable type: {unstable_type}")

    return direction * position, direction * derivative


def rotate_z(vector: tuple[float, float, float], yaw_rad: float) -> tuple[float, float, float]:
    cosine = math.cos(yaw_rad)
    sine = math.sin(yaw_rad)
    return (
        cosine * vector[0] - sine * vector[1],
        sine * vector[0] + cosine * vector[1],
        vector[2],
    )


def cross(left: tuple[float, float, float], right: tuple[float, float, float]) -> tuple[float, float, float]:
    return (
        left[1] * right[2] - left[2] * right[1],
        left[2] * right[0] - left[0] * right[2],
        left[0] * right[1] - left[1] * right[0],
    )


def add(left: tuple[float, float, float], right: tuple[float, float, float]) -> tuple[float, float, float]:
    return tuple(left[index] + right[index] for index in range(3))  # type: ignore[return-value]


def scale(vector: tuple[float, float, float], factor: float) -> tuple[float, float, float]:
    return tuple(value * factor for value in vector)  # type: ignore[return-value]


def magnitude(vector: tuple[float, float, float]) -> float:
    return math.sqrt(sum(value * value for value in vector))


def generate_trial(
    base_cycle: list[BaseSample],
    sample_rate: int,
    duration_s: float,
    turning_start_s: float,
    turning_duration_s: float,
    direction: float,
    turn_angle_deg: float,
    unstable_type: str | None,
    rng: random.Random,
) -> list[dict[str, float | int]]:
    total_samples = int(round(duration_s * sample_rate)) + 1
    base_period = base_cycle[-1].time_s - base_cycle[0].time_s
    base_gain = rng.uniform(0.035, 0.060)
    acc_bias = tuple(rng.gauss(0.0, 0.012) for _ in range(3))
    gyro_bias = tuple(rng.gauss(0.0, 0.0015) for _ in range(3))
    sensor_radius = rng.uniform(0.20, 0.28)
    rows: list[dict[str, float | int]] = []
    previous_yaw_rate = 0.0

    for index in range(total_samples):
        elapsed = index / sample_rate
        base = interpolate(base_cycle, (index / sample_rate) % base_period)
        base_acc = (
            base.acc_mps2[0] * base_gain,
            base.acc_mps2[1] * base_gain,
            GRAVITY_MPS2 + (base.acc_mps2[2] - GRAVITY_MPS2) * base_gain,
        )
        base_gyro = scale(base.gyro_rads, base_gain)

        if turning_start_s <= elapsed <= turning_start_s + turning_duration_s:
            progress = (elapsed - turning_start_s) / turning_duration_s
            yaw, yaw_rate = turn_position_and_rate(
                progress, turning_duration_s, direction, turn_angle_deg, unstable_type
            )
        elif elapsed < turning_start_s:
            yaw, yaw_rate = 0.0, 0.0
        else:
            yaw, yaw_rate = direction * math.radians(turn_angle_deg), 0.0

        delta_t = 1.0 / sample_rate
        yaw_acceleration = (yaw_rate - previous_yaw_rate) / delta_t
        previous_yaw_rate = yaw_rate

        rotated_acc = rotate_z(base_acc, yaw)
        angular_velocity = add(base_gyro, (0.0, 0.0, yaw_rate))
        lever_arm = (sensor_radius, 0.0, 0.0)
        tangential = cross((0.0, 0.0, yaw_acceleration), lever_arm)
        centripetal = cross((0.0, 0.0, yaw_rate), cross((0.0, 0.0, yaw_rate), lever_arm))
        acceleration = add(rotated_acc, add(tangential, centripetal))

        if unstable_type == "trunk_sway" and turning_start_s <= elapsed <= turning_start_s + turning_duration_s:
            local = (elapsed - turning_start_s) / turning_duration_s
            angular_velocity = add(
                angular_velocity,
                (
                    0.18 * math.sin(2.0 * math.pi * local),
                    0.12 * math.sin(3.0 * math.pi * local),
                    0.0,
                ),
            )
        if unstable_type == "corrective_steps" and turning_start_s <= elapsed <= turning_start_s + turning_duration_s:
            local = (elapsed - turning_start_s) / turning_duration_s
            acceleration = add(
                acceleration,
                (0.10 * math.sin(5.0 * math.pi * local), 0.0, 0.04 * math.sin(4.0 * math.pi * local)),
            )

        acceleration = add(
            acceleration,
            tuple(acc_bias[axis] + rng.gauss(0.0, 0.012) for axis in range(3)),  # type: ignore[arg-type]
        )
        angular_velocity = add(
            angular_velocity,
            tuple(gyro_bias[axis] + rng.gauss(0.0, 0.0015) for axis in range(3)),  # type: ignore[arg-type]
        )

        acceleration_g = scale(acceleration, 1.0 / GRAVITY_MPS2)
        gyro_lsb = scale(angular_velocity, 180.0 / math.pi / GYRO_DPS_PER_LSB)
        rows.append(
            {
                "elapsed_s": round(elapsed, 6),
                "ax_g": round(acceleration_g[0], 8),
                "ay_g": round(acceleration_g[1], 8),
                "az_g": round(acceleration_g[2], 8),
                "a_mag_g": round(magnitude(acceleration_g), 8),
                "gx_lsb": round(gyro_lsb[0]),
                "gy_lsb": round(gyro_lsb[1]),
                "gz_lsb": round(gyro_lsb[2]),
                "g_mag_lsb": round(magnitude(gyro_lsb)),
                "counter_ms": int(round(elapsed * 1000.0)),
            }
        )
    return rows


def write_csv(path: Path, fields: list[str], rows: Iterable[dict[str, object]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def main() -> None:
    args = parse_args()
    if args.days <= 0 or args.sample_rate <= 0:
        raise ValueError("--days and --sample-rate must be positive")
    if args.duration <= 0 or args.turning_duration <= 0:
        raise ValueError("--duration and --turning-duration must be positive")
    if args.turning_start < 0 or args.turning_start + args.turning_duration > args.duration:
        raise ValueError("The turning interval must fit inside the trial duration")
    if args.turn_angle_deg <= 0 or args.turn_angle_deg > 180:
        raise ValueError("--turn-angle-deg must be in (0, 180]")

    base_cycle = read_base_cycle(args.base_cycle.expanduser().resolve())
    output_dir = args.output_dir.expanduser().resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    start_date = date.fromisoformat(args.start_date)
    manifest: list[dict[str, object]] = []

    for day_number in range(1, args.days + 1):
        day_date = start_date + timedelta(days=day_number - 1)
        stable = day_number % 2 == 1
        label = "stable" if stable else "unstable"
        unstable_type = None if stable else UNSTABLE_TYPES[((day_number // 2) - 1) % len(UNSTABLE_TYPES)]
        direction = 1.0 if day_number % 4 in (1, 2) else -1.0
        direction_name = "right" if direction > 0 else "left"
        rng = random.Random(args.seed + day_number * 1009)
        rows = generate_trial(
            base_cycle=base_cycle,
            sample_rate=args.sample_rate,
            duration_s=args.duration,
            turning_start_s=args.turning_start,
            turning_duration_s=args.turning_duration,
            direction=direction,
            turn_angle_deg=args.turn_angle_deg,
            unstable_type=unstable_type,
            rng=rng,
        )
        file_name = f"day_{day_number:02d}_{label}_{direction_name}.csv"
        write_csv(output_dir / file_name, OUTPUT_FIELDS, rows)
        manifest.append(
            {
                "day_number": day_number,
                "date": day_date.isoformat(),
                "file_name": file_name,
                "subject_id": args.subject_id,
                "age_group": "older_adult_synthetic",
                "label": label,
                "unstable_type": unstable_type or "",
                "turn_direction": direction_name,
                "turn_angle_deg": args.turn_angle_deg,
                "turning_start_s": args.turning_start,
                "turning_end_s": args.turning_start + args.turning_duration,
                "sample_rate_hz": args.sample_rate,
                "row_count": len(rows),
                "gyro_range_dps": GYRO_RANGE_DPS,
                "gyro_dps_per_lsb": GYRO_DPS_PER_LSB,
                "sensor_position": "CHEST",
                "sensor_orientation": "synthetic chest frame; yaw follows the turn",
                "source_method": SOURCE_METHOD,
            }
        )

    write_csv(output_dir / "turning_30day_manifest.csv", MANIFEST_FIELDS, manifest)
    config = {
        "subject_id": args.subject_id,
        "age_group": "older_adult_synthetic",
        "days": args.days,
        "start_date": args.start_date,
        "sample_rate_hz": args.sample_rate,
        "trial_duration_s": args.duration,
        "turning_start_s": args.turning_start,
        "turning_end_s": args.turning_start + args.turning_duration,
        "turn_angle_deg": args.turn_angle_deg,
        "stable_days": (args.days + 1) // 2,
        "unstable_days": args.days // 2,
        "unstable_types": list(UNSTABLE_TYPES),
        "gyro_range_dps": GYRO_RANGE_DPS,
        "gyro_dps_per_lsb": GYRO_DPS_PER_LSB,
        "output_fields": OUTPUT_FIELDS,
        "base_cycle": str(args.base_cycle.expanduser().resolve()),
        "source_method": SOURCE_METHOD,
        "limitations": [
            "Synthetic older-adult prior, not a real participant recording.",
            "The OpenSim/Moco base cycle is combined with a bounded yaw-turn observation layer.",
            "Each daily file is a turning trial, not 24 hours of continuous raw sensor data.",
        ],
    }
    (output_dir / "generation_config.json").write_text(
        json.dumps(config, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print(f"Generated {args.days} daily turning CSV files in {output_dir}")
    print(f"Stable: {(args.days + 1) // 2}; unstable: {args.days // 2}; rows per trial: {len(rows)}")
    print(f"Manifest: {output_dir / 'turning_30day_manifest.csv'}")


if __name__ == "__main__":
    main()
