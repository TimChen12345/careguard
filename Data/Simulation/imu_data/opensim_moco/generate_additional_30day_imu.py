"""Add the other three metric-specific actions to the 30-day IMU dataset.

The existing turning trials remain untouched.  This script adds one daily
trial for each of:

* stride variability: repeated walking-like cycles with low/high cadence
  variability;
* postural sway: quiet standing with low/high trunk sway;
* inactivity duration: low-motion intervals with short/long duration.

All files use the legacy device schema.  The accompanying manifest carries
the metric and condition labels because the raw device schema intentionally
contains sensor attributes only.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import random
from datetime import date, timedelta
from pathlib import Path

from generate_turning_30day_imu import (
    GRAVITY_MPS2,
    GYRO_DPS_PER_LSB,
    GYRO_RANGE_DPS,
    OUTPUT_FIELDS,
    BaseSample,
    add,
    cross,
    interpolate,
    magnitude,
    rotate_z,
    scale,
)


ALL_MANIFEST_FIELDS = [
    "day_number",
    "date",
    "indicator",
    "file_name",
    "subject_id",
    "age_group",
    "label",
    "condition",
    "turn_direction",
    "turn_angle_deg",
    "action_start_s",
    "action_end_s",
    "inactivity_duration_s",
    "sample_rate_hz",
    "row_count",
    "gyro_range_dps",
    "gyro_dps_per_lsb",
    "sensor_position",
    "sensor_orientation",
    "source_method",
]
SOURCE_METHOD = "OpenSim + Moco base cycle + metric-specific synthetic observation layer"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    root = Path(__file__).resolve().parents[4]
    parser.add_argument(
        "--base-cycle",
        type=Path,
        default=root / "Data" / "Simulation" / "imu_data" / "opensim_moco" / "opensim_moco_chest_imu_cycle.csv",
    )
    parser.add_argument(
        "--output-root",
        type=Path,
        default=root / "Data" / "Simulation" / "imu_data" / "opensim_moco" / "30day",
    )
    parser.add_argument("--subject-id", default="SYN-OLDER-001")
    parser.add_argument("--start-date", default="2026-10-01")
    parser.add_argument("--days", type=int, default=30)
    parser.add_argument("--sample-rate", type=int, default=50)
    parser.add_argument("--seed", type=int, default=20261012)
    return parser.parse_args()


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open("r", newline="", encoding="utf-8-sig") as handle:
        return list(csv.DictReader(handle))


def write_csv(path: Path, fields: list[str], rows: list[dict[str, object]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def device_row(
    elapsed_s: float,
    acceleration: tuple[float, float, float],
    gyro_rads: tuple[float, float, float],
) -> dict[str, float | int]:
    acceleration_g = scale(acceleration, 1.0 / GRAVITY_MPS2)
    gyro_lsb = scale(gyro_rads, 180.0 / math.pi / GYRO_DPS_PER_LSB)
    return {
        "elapsed_s": round(elapsed_s, 6),
        "ax_g": round(acceleration_g[0], 8),
        "ay_g": round(acceleration_g[1], 8),
        "az_g": round(acceleration_g[2], 8),
        "a_mag_g": round(magnitude(acceleration_g), 8),
        "gx_lsb": round(gyro_lsb[0]),
        "gy_lsb": round(gyro_lsb[1]),
        "gz_lsb": round(gyro_lsb[2]),
        "g_mag_lsb": round(magnitude(gyro_lsb)),
        "counter_ms": int(round(elapsed_s * 1000.0)),
    }


def base_motion(
    base_cycle: list[BaseSample],
    elapsed_s: float,
    gain: float,
) -> tuple[tuple[float, float, float], tuple[float, float, float]]:
    period = base_cycle[-1].time_s - base_cycle[0].time_s
    base = interpolate(base_cycle, elapsed_s % period)
    acceleration = (
        base.acc_mps2[0] * gain,
        base.acc_mps2[1] * gain,
        GRAVITY_MPS2 + (base.acc_mps2[2] - GRAVITY_MPS2) * gain,
    )
    return acceleration, scale(base.gyro_rads, gain)


def add_noise(
    acceleration: tuple[float, float, float],
    gyro_rads: tuple[float, float, float],
    rng: random.Random,
    acc_std: float,
    gyro_std: float,
) -> tuple[tuple[float, float, float], tuple[float, float, float]]:
    acceleration = add(
        acceleration,
        tuple(rng.gauss(0.0, acc_std) for _ in range(3)),  # type: ignore[arg-type]
    )
    gyro_rads = add(
        gyro_rads,
        tuple(rng.gauss(0.0, gyro_std) for _ in range(3)),  # type: ignore[arg-type]
    )
    return acceleration, gyro_rads


def generate_stride_trial(
    base_cycle: list[BaseSample],
    sample_rate: int,
    condition: str,
    rng: random.Random,
) -> tuple[list[dict[str, float | int]], float]:
    duration = 20.0
    total = int(round(duration * sample_rate)) + 1
    rows = []
    phase = 0.0
    previous_phase = 0.0
    for index in range(total):
        elapsed = index / sample_rate
        if condition == "low_variability":
            stride_period = 1.05 + 0.015 * math.sin(2.0 * math.pi * elapsed / 8.0)
        else:
            stride_period = 1.05 + 0.18 * math.sin(2.0 * math.pi * elapsed / 5.5)
        phase += (1.0 / stride_period) / sample_rate
        phase_delta = (phase - previous_phase) * sample_rate
        previous_phase = phase
        base_acc, base_gyro = base_motion(base_cycle, elapsed, 0.025)
        gait_acc = (
            0.08 * math.sin(2.0 * math.pi * phase),
            0.04 * math.cos(2.0 * math.pi * phase),
            0.11 * math.sin(4.0 * math.pi * phase),
        )
        gait_gyro = (
            0.03 * math.sin(2.0 * math.pi * phase),
            0.05 * math.cos(2.0 * math.pi * phase),
            0.10 * (phase_delta - 1.0),
        )
        acceleration, gyro = add_noise(
            add(base_acc, gait_acc),
            add(base_gyro, gait_gyro),
            rng,
            0.010,
            0.0012,
        )
        rows.append(device_row(elapsed, acceleration, gyro))
    return rows, duration


def generate_sway_trial(
    base_cycle: list[BaseSample],
    sample_rate: int,
    condition: str,
    rng: random.Random,
) -> tuple[list[dict[str, float | int]], float]:
    duration = 20.0
    total = int(round(duration * sample_rate)) + 1
    amplitude = math.radians(1.5 if condition == "low_sway" else 5.0)
    rows = []
    for index in range(total):
        elapsed = index / sample_rate
        roll = amplitude * math.sin(2.0 * math.pi * elapsed / 4.5)
        pitch = amplitude * 0.75 * math.sin(2.0 * math.pi * elapsed / 6.0 + 0.7)
        roll_rate = amplitude * 2.0 * math.pi / 4.5 * math.cos(2.0 * math.pi * elapsed / 4.5)
        pitch_rate = amplitude * 0.75 * 2.0 * math.pi / 6.0 * math.cos(2.0 * math.pi * elapsed / 6.0 + 0.7)
        base_acc, base_gyro = base_motion(base_cycle, elapsed, 0.008)
        gravity_sensor = (
            -GRAVITY_MPS2 * math.sin(pitch),
            GRAVITY_MPS2 * math.sin(roll) * math.cos(pitch),
            GRAVITY_MPS2 * math.cos(roll) * math.cos(pitch),
        )
        acceleration, gyro = add_noise(
            add(gravity_sensor, scale(base_acc, 0.03)),
            add(base_gyro, (roll_rate, pitch_rate, 0.0)),
            rng,
            0.006 if condition == "low_sway" else 0.012,
            0.0008 if condition == "low_sway" else 0.0020,
        )
        rows.append(device_row(elapsed, acceleration, gyro))
    return rows, duration


def generate_inactivity_trial(
    base_cycle: list[BaseSample],
    sample_rate: int,
    inactivity_duration: float,
    rng: random.Random,
) -> tuple[list[dict[str, float | int]], float, float, float]:
    duration = 30.0
    action_start = 3.0
    action_end = action_start + inactivity_duration
    total = int(round(duration * sample_rate)) + 1
    rows = []
    for index in range(total):
        elapsed = index / sample_rate
        inactive = action_start <= elapsed <= action_end
        base_acc, base_gyro = base_motion(base_cycle, elapsed, 0.003 if inactive else 0.020)
        if inactive:
            acceleration = (0.0, 0.0, GRAVITY_MPS2)
            gyro = (0.0, 0.0, 0.0)
            acc_std, gyro_std = 0.002, 0.00025
        else:
            acceleration, gyro = base_acc, base_gyro
            acc_std, gyro_std = 0.010, 0.0010
        acceleration, gyro = add_noise(acceleration, gyro, rng, acc_std, gyro_std)
        rows.append(device_row(elapsed, acceleration, gyro))
    return rows, duration, action_start, action_end


def manifest_row(
    day_number: int,
    day_date: date,
    indicator: str,
    file_name: str,
    subject_id: str,
    label: str,
    condition: str,
    action_start_s: float,
    action_end_s: float,
    sample_rate: int,
    row_count: int,
    inactivity_duration_s: float = 0.0,
) -> dict[str, object]:
    return {
        "day_number": day_number,
        "date": day_date.isoformat(),
        "indicator": indicator,
        "file_name": file_name,
        "subject_id": subject_id,
        "age_group": "older_adult_synthetic",
        "label": label,
        "condition": condition,
        "turn_direction": "",
        "turn_angle_deg": "",
        "action_start_s": action_start_s,
        "action_end_s": action_end_s,
        "inactivity_duration_s": inactivity_duration_s,
        "sample_rate_hz": sample_rate,
        "row_count": row_count,
        "gyro_range_dps": GYRO_RANGE_DPS,
        "gyro_dps_per_lsb": GYRO_DPS_PER_LSB,
        "sensor_position": "CHEST",
        "sensor_orientation": "synthetic chest frame",
        "source_method": SOURCE_METHOD,
    }


def existing_turning_rows(output_root: Path) -> list[dict[str, object]]:
    turning_root = output_root / "turning_stability"
    path = turning_root / "turning_30day_manifest.csv"
    rows = read_csv(path)
    return [
        {
            "day_number": row["day_number"],
            "date": row["date"],
            "indicator": "turning_stability",
            "file_name": f"turning_stability/{row['file_name']}",
            "subject_id": row["subject_id"],
            "age_group": row["age_group"],
            "label": row["label"],
            "condition": row.get("unstable_type", "") or "normal_turn",
            "turn_direction": row["turn_direction"],
            "turn_angle_deg": row["turn_angle_deg"],
            "action_start_s": row["turning_start_s"],
            "action_end_s": row["turning_end_s"],
            "inactivity_duration_s": "",
            "sample_rate_hz": row["sample_rate_hz"],
            "row_count": row["row_count"],
            "gyro_range_dps": row["gyro_range_dps"],
            "gyro_dps_per_lsb": row["gyro_dps_per_lsb"],
            "sensor_position": row["sensor_position"],
            "sensor_orientation": row["sensor_orientation"],
            "source_method": row["source_method"],
        }
        for row in rows
    ]


def main() -> None:
    args = parse_args()
    if args.days <= 0 or args.sample_rate <= 0:
        raise ValueError("--days and --sample-rate must be positive")
    base_cycle_path = args.base_cycle.expanduser().resolve()
    output_root = args.output_root.expanduser().resolve()
    base_cycle = []
    with base_cycle_path.open(newline="", encoding="utf-8-sig") as handle:
        for raw in csv.DictReader(handle):
            base_cycle.append(
                BaseSample(
                    time_s=float(raw["timestamp_seconds"]),
                    acc_mps2=(float(raw["acc_x"]), float(raw["acc_y"]), float(raw["acc_z"])),
                    gyro_rads=(float(raw["gyro_x"]), float(raw["gyro_y"]), float(raw["gyro_z"])),
                )
            )
    if len(base_cycle) < 2:
        raise ValueError("The OpenSim/Moco base cycle is empty or too short")

    start_date = date.fromisoformat(args.start_date)
    rows: list[dict[str, object]] = []
    rows.extend(existing_turning_rows(output_root))
    for day_number in range(1, args.days + 1):
        day_date = start_date + timedelta(days=day_number - 1)

        stride_condition = "low_variability" if day_number % 2 else "high_variability"
        stride_rng = random.Random(args.seed + day_number * 101)
        stride_rows, stride_duration = generate_stride_trial(
            base_cycle, args.sample_rate, stride_condition, stride_rng
        )
        stride_name = f"day_{day_number:02d}_stride_{stride_condition}.csv"
        write_csv(output_root / "stride_variability" / stride_name, OUTPUT_FIELDS, stride_rows)
        rows.append(
            manifest_row(
                day_number, day_date, "stride_variability", f"stride_variability/{stride_name}",
                args.subject_id, "stride_variability", stride_condition, 0.0, stride_duration,
                args.sample_rate, len(stride_rows),
            )
        )

        sway_condition = "low_sway" if day_number % 2 else "high_sway"
        sway_rng = random.Random(args.seed + day_number * 103)
        sway_rows, sway_duration = generate_sway_trial(
            base_cycle, args.sample_rate, sway_condition, sway_rng
        )
        sway_name = f"day_{day_number:02d}_postural_{sway_condition}.csv"
        write_csv(output_root / "postural_sway" / sway_name, OUTPUT_FIELDS, sway_rows)
        rows.append(
            manifest_row(
                day_number, day_date, "postural_sway", f"postural_sway/{sway_name}",
                args.subject_id, "postural_sway", sway_condition, 0.0, sway_duration,
                args.sample_rate, len(sway_rows),
            )
        )

        inactivity_duration = 8.0 + (day_number % 8) * 2.0 if day_number % 2 else 16.0 + (day_number % 5) * 1.5
        inactivity_rng = random.Random(args.seed + day_number * 107)
        inactivity_rows, _, action_start, action_end = generate_inactivity_trial(
            base_cycle, args.sample_rate, inactivity_duration, inactivity_rng
        )
        inactivity_condition = "short_inactivity" if inactivity_duration < 16.0 else "long_inactivity"
        inactivity_name = f"day_{day_number:02d}_inactivity_{inactivity_duration:g}s.csv"
        write_csv(output_root / "inactivity_duration" / inactivity_name, OUTPUT_FIELDS, inactivity_rows)
        rows.append(
            manifest_row(
                day_number, day_date, "inactivity_duration", f"inactivity_duration/{inactivity_name}",
                args.subject_id, "inactivity_duration", inactivity_condition, action_start, action_end,
                args.sample_rate, len(inactivity_rows), inactivity_duration,
            )
        )

    if len(rows) != args.days * 4:
        raise ValueError(f"Expected {args.days * 4} manifest rows, found {len(rows)}")
    write_csv(output_root / "all_indicators_30day_manifest.csv", ALL_MANIFEST_FIELDS, rows)
    config = {
        "subject_id": args.subject_id,
        "age_group": "older_adult_synthetic",
        "days": args.days,
        "sample_rate_hz": args.sample_rate,
        "indicators": [
            "stride_variability",
            "turning_stability",
            "postural_sway",
            "inactivity_duration",
        ],
        "daily_trials_per_indicator": 1,
        "output_fields": OUTPUT_FIELDS,
        "manifest": "all_indicators_30day_manifest.csv",
        "source_method": SOURCE_METHOD,
        "model_scope": {
            "turning_stability": "Training_Model/Turning stability/synthetic_30day",
            "other_indicators": "Prepared for other group members; excluded from Turning Stability models",
        },
        "limitations": [
            "Synthetic older-adult prior, not real participant data.",
            "The OpenSim/Moco base cycle is combined with metric-specific observation layers.",
            "Each metric has one daily trial; these are not 24-hour continuous recordings.",
        ],
    }
    (output_root / "all_indicators_generation_config.json").write_text(
        json.dumps(config, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print(f"Added {args.days} daily trials for each of 3 additional indicators")
    print(f"Total manifest rows including turning stability: {len(rows)}")
    print(f"Manifest: {output_root / 'all_indicators_30day_manifest.csv'}")


if __name__ == "__main__":
    main()
