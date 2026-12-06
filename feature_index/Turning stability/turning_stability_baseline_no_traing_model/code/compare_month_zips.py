"""Compare two ZIP archives of continuous chest-mounted 6-axis IMU data."""

from __future__ import annotations

import argparse
import csv
import json
import statistics
import tempfile
import zipfile
from pathlib import Path

import numpy as np

from monthly_score import MINIMUM_BASELINE_TURNS, MINIMUM_CURRENT_TURNS, score_group
from turning_stability.features import FEATURE_NAMES, extract_turn_features
from turning_stability.signal import detect_turns, load_and_prepare
from comparison_metrics import describe_group, describe_score_change


def angle_bucket(angle_deg: float) -> str:
    if 50.0 <= angle_deg < 100.0:
        return "50_100"
    if 100.0 <= angle_deg < 150.0:
        return "100_150"
    if 150.0 <= angle_deg <= 210.0:
        return "150_210"
    return "other"


def safe_extract_csvs(archive_path: Path, destination: Path) -> list[Path]:
    """Extract only ordinary day_*.csv members and reject unsafe archive paths."""
    extracted = []
    with zipfile.ZipFile(archive_path) as archive:
        for member in archive.infolist():
            member_path = Path(member.filename)
            if member.is_dir() or "__MACOSX" in member_path.parts:
                continue
            if member_path.name.startswith("._") or not member_path.match("day_*.csv"):
                continue
            if member_path.is_absolute() or ".." in member_path.parts:
                raise ValueError(f"ZIP archive contains an unsafe path: {member.filename}")
            target = destination / member_path.name
            if target.exists():
                raise ValueError(f"Duplicate daily filename: {member_path.name}")
            with archive.open(member) as source, target.open("wb") as output:
                output.write(source.read())
            extracted.append(target)
    extracted.sort()
    if not extracted:
        raise ValueError(f"No day_*.csv files were found in {archive_path}")
    return extracted


def read_quality(path: Path) -> tuple[int, int, list[float]]:
    columns = ("time_s", "ax_g", "ay_g", "az_g", "gx_dps", "gy_dps", "gz_dps")
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        missing = [name for name in columns if name not in (reader.fieldnames or [])]
        if missing:
            raise ValueError(f"{path} is missing columns: {', '.join(missing)}")
        raw = list(reader)
    matrix = np.asarray([[float(row[name]) for name in columns] for row in raw], dtype=float)
    valid = np.isfinite(matrix).all(axis=1)
    return len(raw), int(len(raw) - valid.sum()), np.diff(matrix[:, 0]).tolist()


def analyze_month(paths: list[Path], period: str) -> tuple[list[dict[str, object]], dict[str, object]]:
    rows: list[dict[str, object]] = []
    sample_counts = []
    invalid_rows = 0
    time_steps: list[float] = []
    recorded_seconds = 0.0
    for day_number, path in enumerate(paths, start=1):
        count, invalid, steps = read_quality(path)
        sample_counts.append(count)
        invalid_rows += invalid
        time_steps.extend(steps)
        recorded_seconds += sum(steps)
        signal = load_and_prepare(path)
        for turn_number, interval in enumerate(detect_turns(signal), start=1):
            features = extract_turn_features(signal, interval)
            rows.append({
                "turn_id": f"{period}_D{day_number:02d}_T{turn_number:02d}",
                "subject_id": "subject_001",
                "session_id": f"{period}_day_{day_number:02d}",
                "turn_direction": "left" if interval.signed_angle_deg > 0 else "right",
                "angle_bucket": angle_bucket(features["turn_angle_abs_deg"]),
                "source_csv": path.name,
                "turn_start_s": interval.start_s,
                "turn_end_s": interval.end_s,
                **features,
            })
    quality = {
        "day_file_count": len(paths),
        "files_with_detected_turns": len({r['source_csv'] for r in rows}),
        "recorded_seconds": recorded_seconds,
        "coverage_note": "File counts represent days only when there is one file per calendar day.",
        "samples_per_day_unique": sorted(set(sample_counts)),
        "invalid_row_count": invalid_rows,
        "median_sample_interval_s": statistics.median(time_steps),
        "minimum_sample_interval_s": min(time_steps),
        "maximum_sample_interval_s": max(time_steps),
    }
    return rows, quality


def group_rows(rows: list[dict[str, object]]) -> dict[tuple[str, str], list[dict[str, object]]]:
    groups: dict[tuple[str, str], list[dict[str, object]]] = {}
    for row in rows:
        key = (str(row["turn_direction"]), str(row["angle_bucket"]))
        groups.setdefault(key, []).append(row)
    return groups


def feature_medians(rows: list[dict[str, object]]) -> dict[str, float]:
    return {
        name: float(statistics.median(float(row[name]) for row in rows)) if rows else None
        for name in FEATURE_NAMES
    }


def write_csv(path: Path, rows: list[dict[str, object]]) -> None:
    if not rows:
        return
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def compare(
    baseline: list[dict[str, object]],
    current: list[dict[str, object]],
    *,
    minimum_baseline_turns: int = MINIMUM_BASELINE_TURNS,
    minimum_current_turns: int = MINIMUM_CURRENT_TURNS,
) -> dict[str, object]:
    """Score current turns against a personal baseline (same math as monthly_score.py).

    Daily scoring can pass a lower ``minimum_current_turns`` because one day has
    fewer turns per direction/angle group than a full month.
    """
    baseline_groups = group_rows(baseline)
    current_groups = group_rows(current)
    group_reports = []
    weighted_score = 0.0
    scored_count = 0
    unscored_count = 0
    for key, current_group in sorted(current_groups.items()):
        baseline_group = baseline_groups.get(key, [])
        descriptive = describe_group(baseline_group, current_group)
        if (
            key[1] == 'other'
            or len(baseline_group) < minimum_baseline_turns
            or len(current_group) < minimum_current_turns
        ):
            group_reports.append({
                "turn_direction": key[0],
                "angle_bucket": key[1],
                "baseline_turn_count": len(baseline_group),
                "current_turn_count": len(current_group),
                "turning_stability_score_0_to_100": None,
                "reason": "Insufficient turns in the matching group or angle outside the scoring ranges",
                **descriptive,
            })
            unscored_count += len(current_group)
            continue
        report = score_group(baseline_group, current_group)  # type: ignore[arg-type]
        report.update({"turn_direction": key[0], "angle_bucket": key[1]})
        report.update(descriptive)
        group_reports.append(report)
        count = len(current_group)
        weighted_score += float(report["turning_stability_score_0_to_100"]) * count
        scored_count += count
    overall_score = weighted_score / scored_count if scored_count else None
    return {
        "overall_turning_stability_score_0_to_100": overall_score,
        "turning_stability_score_change": describe_score_change(overall_score),
        "scored_current_turn_count": scored_count,
        "unscored_current_turn_count": unscored_count,
        "scoring_coverage_percent": 100 * scored_count / len(current) if current else None,
        "groups": group_reports,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline-zip", type=Path, required=True)
    parser.add_argument("--current-zip", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()

    with tempfile.TemporaryDirectory(prefix="turning_stability_") as temporary:
        root = Path(temporary)
        baseline_dir = root / "baseline"
        current_dir = root / "current"
        baseline_dir.mkdir()
        current_dir.mkdir()
        baseline_paths = safe_extract_csvs(args.baseline_zip, baseline_dir)
        current_paths = safe_extract_csvs(args.current_zip, current_dir)
        baseline_rows, baseline_quality = analyze_month(baseline_paths, "baseline")
        current_rows, current_quality = analyze_month(current_paths, "current")

    comparison = compare(baseline_rows, current_rows)
    payload = {
        "method": "personal baseline comparison from raw chest-mounted 6-axis IMU",
        "target_sample_rate_hz": 30.0,
        "detected_turn_counts": {
            "baseline": len(baseline_rows),
            "current": len(current_rows),
        },
        **comparison,
        "feature_medians": {
            "baseline": feature_medians(baseline_rows),
            "current": feature_medians(current_rows),
        },
        "quality": {
            "baseline": baseline_quality,
            "current": current_quality,
        },
        "warning": "Internal engineering score; not a clinical diagnosis or fall-risk probability.",
    }
    args.output_dir.mkdir(parents=True, exist_ok=True)
    write_csv(args.output_dir / "baseline_turn_features.csv", baseline_rows)
    write_csv(args.output_dir / "current_turn_features.csv", current_rows)
    result_path = args.output_dir / "turning_stability_result.json"
    result_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(payload, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
