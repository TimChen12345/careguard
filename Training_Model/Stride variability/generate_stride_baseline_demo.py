"""Generate a reproducible rolling three-month step baseline demonstration.

The waveform is an engineering signal test, not a new OpenSim solution or a
physiological model.  Forward-speed truth is retained so step length can be
tested without double-integrating chest acceleration. Existing classifier data
and model artifacts are never modified.
"""
from __future__ import annotations

import argparse
import bisect
import csv
import json
import math
import random
from datetime import date, timedelta
from pathlib import Path

from stride_baseline import ALGORITHM_ID, analyze_recording, compare_months


FIELDS = (
    "elapsed_s", "ax_g", "ay_g", "az_g", "a_mag_g",
    "gx_lsb", "gy_lsb", "gz_lsb", "g_mag_lsb", "counter_ms",
    "forward_speed_mps",
)
SUBJECT_ID = "SYN-STRIDE-BASELINE-001"
PROTOCOL_ID = "synthetic_chest_walk_60s_50hz_baseline_v1"
SAMPLE_RATE_HZ = 50.0
DURATION_S = 60.0


def scenario_parameters(scenario: str) -> tuple[float, float, float, float]:
    """Return mean time, time SD, mean length and length SD."""
    definitions = {
        "baseline_normal": (0.70, 0.014, 0.65, 0.016),
        "normal": (0.70, 0.016, 0.65, 0.018),
        "slower": (0.77, 0.020, 0.64, 0.020),
        "shorter_step": (0.71, 0.018, 0.57, 0.018),
        "irregular": (0.72, 0.055, 0.61, 0.050),
    }
    try:
        return definitions[scenario]
    except KeyError:
        raise ValueError(f"unknown scenario: {scenario}") from None


def generate_step_truth(scenario: str, rng: random.Random) -> tuple[list[float], list[float]]:
    mean_time, time_sd, mean_length, length_sd = scenario_parameters(scenario)
    contacts = [0.0]
    lengths = []
    while contacts[-1] <= DURATION_S + 1.0:
        step_time = min(0.95, max(0.52, rng.gauss(mean_time, time_sd)))
        step_length = min(0.90, max(0.35, rng.gauss(mean_length, length_sd)))
        contacts.append(contacts[-1] + step_time)
        lengths.append(step_length)
    return contacts, lengths


def generate_recording(path: Path, scenario: str, seed: int) -> dict[str, object]:
    rng = random.Random(seed)
    contacts, lengths = generate_step_truth(scenario, rng)
    rows = []
    samples = int(round(DURATION_S * SAMPLE_RATE_HZ)) + 1
    for sample_index in range(samples):
        elapsed = sample_index / SAMPLE_RATE_HZ
        interval = max(0, min(bisect.bisect_right(contacts, elapsed) - 1, len(lengths) - 1))
        start, end = contacts[interval], contacts[interval + 1]
        progress = min(1.0, max(0.0, (elapsed - start) / (end - start)))
        phase = 2.0 * math.pi * progress
        # A smooth chest-magnitude proxy with one dominant maximum per step.
        dynamic = 0.12 * math.cos(phase) + 0.015 * math.cos(2.0 * phase)
        noise = rng.gauss(0.0, 0.0025)
        a_mag = 1.0 + dynamic + noise
        ax = 0.055 * math.sin(phase) + rng.gauss(0.0, 0.0015)
        ay = 0.025 * math.cos(phase) + rng.gauss(0.0, 0.0010)
        az = math.sqrt(max(0.0, a_mag * a_mag - ax * ax - ay * ay))
        gx = 35.0 * math.sin(phase)
        gy = 18.0 * math.cos(phase)
        gz = 5.0 * math.sin(2.0 * phase)
        g_mag = math.sqrt(gx * gx + gy * gy + gz * gz)
        rows.append({
            "elapsed_s": round(elapsed, 6),
            "ax_g": round(ax, 8),
            "ay_g": round(ay, 8),
            "az_g": round(az, 8),
            "a_mag_g": round(math.sqrt(ax * ax + ay * ay + az * az), 8),
            "gx_lsb": round(gx),
            "gy_lsb": round(gy),
            "gz_lsb": round(gz),
            "g_mag_lsb": round(g_mag),
            "counter_ms": int(round(elapsed * 1000)),
            "forward_speed_mps": round(lengths[interval] / (end - start), 8),
        })
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    supported_intervals = [
        index for index in range(len(lengths))
        if START <= contacts[index] and contacts[index + 1] <= END
    ]
    return {
        "scenario": scenario,
        "seed": seed,
        "sample_count": samples,
        "constructed_step_count": len(supported_intervals),
        "constructed_mean_step_time_s": sum(
            contacts[index + 1] - contacts[index] for index in supported_intervals
        ) / max(1, len(supported_intervals)),
    }


START = 3.0
END = DURATION_S - 1.0


def build_demo(output: Path, seed: int = 20261020) -> dict[str, object]:
    if output.exists():
        raise FileExistsError(f"output already exists: {output}")
    output.mkdir(parents=True)
    metadata = {
        "subject_id": SUBJECT_ID,
        "source_type": "simulation",
        "protocol_id": PROTOCOL_ID,
        "algorithm_id": ALGORITHM_ID,
        "sensor_position": "chest",
        "sample_rate_hz": SAMPLE_RATE_HZ,
    }
    rng = random.Random(seed)
    records = []
    daily_reports = []
    periods = [
        (date(2026, 9, 1), 30, lambda _index: "baseline_normal"),
        (
            date(2026, 10, 1), 31,
            lambda index: ("normal", "slower", "shorter_step", "irregular")[index % 4],
        ),
        (
            date(2026, 11, 1), 30,
            lambda index: ("normal", "irregular", "normal", "slower", "shorter_step")[index % 5],
        ),
    ]
    for start, count, choose_scenario in periods:
        for index in range(count):
            recording_date = start + timedelta(days=index)
            scenario = choose_scenario(index)
            record_seed = rng.randrange(1, 2**31)
            relative = Path(recording_date.strftime("%Y-%m")) / f"{recording_date.isoformat()}_{scenario}.csv"
            construction = generate_recording(output / relative, scenario, record_seed)
            report = analyze_recording(output / relative, recording_date.isoformat(), metadata)
            daily_reports.append(report)
            records.append({
                "date": recording_date.isoformat(),
                "file": relative.as_posix(),
                **construction,
                "detected_valid_steps": report["valid_step_count"],
                "detected_mean_step_time_s": report["mean_step_time_s"],
                "estimated_mean_step_length_m": report["mean_step_length_m"],
            })

    comparisons = {
        month: compare_months(
            daily_reports, month,
            minimum_baseline_days=7,
            minimum_baseline_steps=50,
        )
        for month in ("2026-10", "2026-11")
    }
    manifest = {
        "dataset_version": "synthetic_stride_previous_month_baseline_v1",
        "purpose": "Engineering demonstration of step-time and trusted-speed step-length comparison",
        "subject_id": SUBJECT_ID,
        "protocol_id": PROTOCOL_ID,
        "sample_rate_hz": SAMPLE_RATE_HZ,
        "duration_s_per_day": DURATION_S,
        "base_seed": seed,
        "months": ["2026-09", "2026-10", "2026-11"],
        "comparison_months": ["2026-10", "2026-11"],
        "limitations": [
            "Constructed waveform proxy, not real-person data or a new OpenSim solution.",
            "Forward speed and step length are generator truth, not inferred from chest acceleration.",
            "Scenario parameters are engineering demonstrations, not clinical thresholds.",
        ],
        "records": records,
    }
    (output / "manifest.json").write_text(
        json.dumps(manifest, indent=2, allow_nan=False) + "\n", encoding="utf-8",
    )
    (output / "daily_reports.json").write_text(
        json.dumps(daily_reports, indent=2, allow_nan=False) + "\n", encoding="utf-8",
    )
    for month, comparison in comparisons.items():
        current_label = date.fromisoformat(f"{month}-01").strftime("%B").lower()
        baseline_label = date.fromisoformat(f"{comparison['baseline_month']}-01").strftime("%B").lower()
        (output / f"{current_label}_vs_{baseline_label}.json").write_text(
            json.dumps(comparison, indent=2, allow_nan=False) + "\n", encoding="utf-8",
        )
    return {
        "manifest": manifest,
        "daily_reports": daily_reports,
        "comparisons": comparisons,
        # Backward-compatible alias for callers that inspect the original comparison.
        "comparison": comparisons["2026-10"],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--seed", type=int, default=20261020)
    args = parser.parse_args()
    result = build_demo(args.output.resolve(), args.seed)
    print(f"Generated records: {len(result['manifest']['records'])}")
    for month, comparison in result["comparisons"].items():
        metrics = comparison["metrics"]
        print(f"{month} comparison status: {comparison['status']}")
        print(f"{month} step-time change: {metrics['mean_step_time_s']['relative_change_percent']:.2f}%")
        print(f"{month} step-length change: {metrics['mean_step_length_m']['relative_change_percent']:.2f}%")
    print(f"Saved: {args.output.resolve()}")


if __name__ == "__main__":
    main()
