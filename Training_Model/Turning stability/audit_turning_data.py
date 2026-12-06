"""Audit and normalise the available Turning Stability recordings.

This stage deliberately does not train a model.  It reads both supported
recording formats, converts them to one physical-unit schema, and writes
quality/label manifests for the next modelling stage.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import re
from pathlib import Path
from statistics import median
from typing import Any


DEFAULT_ACCEL_G_PER_LSB = 0.000244140625
DEFAULT_GYRO_DPS_PER_LSB = 0.06103515625
DEFAULT_RATE_HZ = 30.0

NORMALISED_FIELDS = [
    "time_s",
    "ax_g",
    "ay_g",
    "az_g",
    "a_mag_g",
    "gx_dps",
    "gy_dps",
    "gz_dps",
    "g_mag_dps",
]


def finite_float(value: Any) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def safe_name(value: str) -> str:
    value = re.sub(r"[^A-Za-z0-9]+", "_", value).strip("_").lower()
    return value or "trial"


def vector_magnitude(x: float, y: float, z: float) -> float:
    return math.sqrt(x * x + y * y + z * z)


def infer_label(name: str) -> tuple[str, str]:
    lowered = name.lower()
    if "turning_unstable" in lowered:
        return "unstable", "filename"
    if "turning_stable" in lowered:
        return "stable", "filename"
    if "no_turning" in lowered:
        return "no_turn", "filename"
    return "unknown", "filename"


def read_csv_rows(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))
    if not rows:
        raise ValueError(f"No rows found in {path}")
    return rows


def read_metadata(path: Path | None) -> dict[str, Any]:
    if path is None or not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def convert_folder_recording(
    samples_path: Path,
    metadata: dict[str, Any],
) -> tuple[list[dict[str, float]], dict[str, Any]]:
    rows = read_csv_rows(samples_path)
    device = metadata.get("device", {})
    accel_scale = float(device.get("accel_g_per_lsb", DEFAULT_ACCEL_G_PER_LSB))
    gyro_scale = float(device.get("gyro_dps_per_lsb", DEFAULT_GYRO_DPS_PER_LSB))

    timestamps: list[float] = []
    for row in rows:
        timestamp = finite_float(row.get("device_timestamp_us"))
        if timestamp is None:
            raise ValueError(f"Invalid device_timestamp_us in {samples_path}")
        timestamps.append(timestamp)

    order = sorted(range(len(rows)), key=timestamps.__getitem__)
    first_timestamp = timestamps[order[0]]
    normalised: list[dict[str, float]] = []
    invalid_values = 0
    for index in order:
        row = rows[index]
        values = [finite_float(row.get(axis)) for axis in ("ax", "ay", "az", "gx", "gy", "gz")]
        if any(value is None for value in values):
            invalid_values += 1
            continue
        ax, ay, az, gx, gy, gz = (float(value) for value in values)
        ax_g, ay_g, az_g = ax * accel_scale, ay * accel_scale, az * accel_scale
        gx_dps, gy_dps, gz_dps = gx * gyro_scale, gy * gyro_scale, gz * gyro_scale
        normalised.append(
            {
                "time_s": (timestamps[index] - first_timestamp) / 1_000_000.0,
                "ax_g": ax_g,
                "ay_g": ay_g,
                "az_g": az_g,
                "a_mag_g": vector_magnitude(ax_g, ay_g, az_g),
                "gx_dps": gx_dps,
                "gy_dps": gy_dps,
                "gz_dps": gz_dps,
                "g_mag_dps": vector_magnitude(gx_dps, gy_dps, gz_dps),
            }
        )

    return normalised, {
        "scale_source": "metadata.json",
        "accel_g_per_lsb": accel_scale,
        "gyro_dps_per_lsb": gyro_scale,
        "invalid_value_rows": invalid_values,
        "metadata": metadata,
    }


def convert_loose_recording(
    path: Path,
) -> tuple[list[dict[str, float]], dict[str, Any]]:
    rows = read_csv_rows(path)
    timestamp_values = [finite_float(row.get("counter_ms")) for row in rows]
    use_counter = all(value is not None for value in timestamp_values)
    if use_counter:
        order = sorted(range(len(rows)), key=lambda index: float(timestamp_values[index]))
        first_timestamp = float(timestamp_values[order[0]])
    else:
        elapsed_values = [finite_float(row.get("elapsed_s")) for row in rows]
        if not all(value is not None for value in elapsed_values):
            raise ValueError(f"No usable timestamp in {path}")
        order = list(range(len(rows)))
        first_timestamp = float(elapsed_values[0])

    normalised: list[dict[str, float]] = []
    invalid_values = 0
    for index in order:
        row = rows[index]
        if use_counter:
            time_s = (float(timestamp_values[index]) - first_timestamp) / 1000.0
        else:
            time_s = float(finite_float(row.get("elapsed_s")) or 0.0) - first_timestamp

        accel_values = [finite_float(row.get(axis)) for axis in ("ax_g", "ay_g", "az_g")]
        gyro_values = [finite_float(row.get(axis)) for axis in ("gx_lsb", "gy_lsb", "gz_lsb")]
        if any(value is None for value in accel_values + gyro_values):
            invalid_values += 1
            continue
        ax_g, ay_g, az_g = (float(value) for value in accel_values)
        gx_lsb, gy_lsb, gz_lsb = (float(value) for value in gyro_values)
        gx_dps = gx_lsb * DEFAULT_GYRO_DPS_PER_LSB
        gy_dps = gy_lsb * DEFAULT_GYRO_DPS_PER_LSB
        gz_dps = gz_lsb * DEFAULT_GYRO_DPS_PER_LSB
        normalised.append(
            {
                "time_s": time_s,
                "ax_g": ax_g,
                "ay_g": ay_g,
                "az_g": az_g,
                "a_mag_g": vector_magnitude(ax_g, ay_g, az_g),
                "gx_dps": gx_dps,
                "gy_dps": gy_dps,
                "gz_dps": gz_dps,
                "g_mag_dps": vector_magnitude(gx_dps, gy_dps, gz_dps),
            }
        )

    return normalised, {
        "scale_source": "default_device_scale_from_real_imu_metadata",
        "accel_g_per_lsb": None,
        "gyro_dps_per_lsb": DEFAULT_GYRO_DPS_PER_LSB,
        "invalid_value_rows": invalid_values,
        "metadata": {},
    }


def timing_quality(rows: list[dict[str, float]]) -> dict[str, float | int]:
    times = [row["time_s"] for row in rows]
    intervals = [right - left for left, right in zip(times, times[1:]) if right > left]
    if not intervals:
        return {
            "duration_s": 0.0,
            "sample_rate_hz": 0.0,
            "interval_median_ms": 0.0,
            "interval_stddev_ms": 0.0,
            "timing_gap_count": 0,
            "duplicate_or_reversed_timestamp_count": max(0, len(times) - 1),
        }

    interval_median = median(intervals)
    interval_variance = sum((interval - interval_median) ** 2 for interval in intervals) / len(intervals)
    return {
        "duration_s": times[-1] - times[0],
        "sample_rate_hz": 1.0 / interval_median,
        "interval_median_ms": interval_median * 1000.0,
        "interval_stddev_ms": math.sqrt(interval_variance) * 1000.0,
        "timing_gap_count": sum(interval > interval_median * 1.5 for interval in intervals),
        "duplicate_or_reversed_timestamp_count": len(times) - 1 - len(intervals),
    }


def write_csv(path: Path, rows: list[dict[str, Any]], fields: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def build_recording_inputs(data_root: Path) -> list[tuple[str, Path, Path | None, str]]:
    inputs: list[tuple[str, Path, Path | None, str]] = []
    for directory in sorted(data_root.iterdir()):
        if not directory.is_dir():
            continue
        samples = directory / "samples.csv"
        if samples.exists():
            inputs.append((directory.name, samples, directory / "metadata.json", "samples_csv"))
    for csv_path in sorted(data_root.glob("*.csv")):
        inputs.append((csv_path.stem, csv_path, None, "legacy_csv"))
    return inputs


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    project_root = Path(__file__).resolve().parents[2]
    parser.add_argument("--data-root", type=Path, default=project_root / "Data" / "Real" / "IMU" / "imu_logs" / "Turing_Stability_Data")
    parser.add_argument("--output-root", type=Path, default=Path(__file__).resolve().parent / "data_audit")
    args = parser.parse_args()

    args.output_root.mkdir(parents=True, exist_ok=True)
    normalised_root = args.output_root / "normalised"
    normalised_root.mkdir(parents=True, exist_ok=True)

    manifest_rows: list[dict[str, Any]] = []
    errors: list[dict[str, str]] = []
    for trial_name, source_path, metadata_path, source_format in build_recording_inputs(args.data_root):
        format_suffix = "samples" if source_format == "samples_csv" else "legacy"
        trial_id = f"{safe_name(trial_name)}__{format_suffix}"
        label, label_source = infer_label(trial_name)
        try:
            metadata = read_metadata(metadata_path)
            if source_format == "samples_csv":
                rows, conversion = convert_folder_recording(source_path, metadata)
            else:
                rows, conversion = convert_loose_recording(source_path)
            quality = timing_quality(rows)
            output_path = normalised_root / f"{trial_id}.csv"
            write_csv(output_path, rows, NORMALISED_FIELDS)
            metadata_quality = metadata.get("quality", {})
            manifest_rows.append(
                {
                    "trial_id": trial_id,
                    "label": label,
                    "label_source": label_source,
                    "source_format": source_format,
                    "source_file": str(source_path.relative_to(project_root)),
                    "normalised_file": str(output_path.relative_to(project_root)),
                    "metadata_available": bool(metadata),
                    "session_id": metadata.get("session_id", ""),
                    "sample_count": len(rows),
                    "duration_s": round(float(quality["duration_s"]), 6),
                    "sample_rate_hz": round(float(quality["sample_rate_hz"]), 6),
                    "interval_median_ms": round(float(quality["interval_median_ms"]), 6),
                    "interval_stddev_ms": round(float(quality["interval_stddev_ms"]), 6),
                    "timing_gap_count": int(quality["timing_gap_count"]),
                    "duplicate_or_reversed_timestamp_count": int(quality["duplicate_or_reversed_timestamp_count"]),
                    "invalid_value_rows": int(conversion["invalid_value_rows"]),
                    "metadata_timing_gap_flags": metadata_quality.get("timing_gap_flags", ""),
                    "metadata_saturated_samples": metadata_quality.get("saturated_samples", ""),
                    "status": "ok" if label != "unknown" and not quality["timing_gap_count"] and not conversion["invalid_value_rows"] else "review",
                }
            )
        except (OSError, ValueError, json.JSONDecodeError) as error:
            errors.append({"trial": trial_name, "source_file": str(source_path), "error": str(error)})

    manifest_fields = [
        "trial_id", "label", "label_source", "source_format", "source_file", "normalised_file",
        "metadata_available", "session_id", "sample_count", "duration_s", "sample_rate_hz",
        "interval_median_ms", "interval_stddev_ms", "timing_gap_count",
        "duplicate_or_reversed_timestamp_count", "invalid_value_rows", "metadata_timing_gap_flags",
        "metadata_saturated_samples", "status",
    ]
    write_csv(args.output_root / "dataset_manifest.csv", manifest_rows, manifest_fields)

    report = {
        "data_root": str(args.data_root),
        "output_root": str(args.output_root),
        "recordings_discovered": len(manifest_rows) + len(errors),
        "recordings_normalised": len(manifest_rows),
        "recordings_with_errors": len(errors),
        "label_counts": {
            label: sum(row["label"] == label for row in manifest_rows)
            for label in ("stable", "unstable", "no_turn", "unknown")
        },
        "source_format_counts": {
            source_format: sum(row["source_format"] == source_format for row in manifest_rows)
            for source_format in ("samples_csv", "legacy_csv")
        },
        "errors": errors,
        "training_started": False,
    }
    (args.output_root / "quality_report.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    print(json.dumps(report, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
