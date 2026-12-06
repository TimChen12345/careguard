"""Local, reproducible timing-only observation transformation of 30 stride CSVs.

Run prepare, then apply, then verify. Only this stride directory is written.
Parameters are fixed before signal validation; no classifier is trained here.
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import platform
import sys
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd
import scipy
from scipy.interpolate import PchipInterpolator

HERE = Path(__file__).resolve().parent
DATA = HERE.parent
REPO = next(p for p in HERE.parents if (p / "Training_Model").is_dir())
sys.path.insert(0, str(REPO / "Training_Model/Stride variability"))
from stride_variability import detect_steps, calculate_stride_metrics

SEED = 20261012
RANGES = {"low_variability": (.02, .04), "high_variability": (.06, .10)}
AXES = ["ax_g", "ay_g", "az_g", "gx_lsb", "gy_lsb", "gz_lsb"]
REFERENCES = [
    {"url": "https://pmc.ncbi.nlm.nih.gov/articles/PMC7287584/",
     "use": "Definition of stride-duration CV and sensor/reference limitations. Table 1 reports force-plate CV about 1.8% in this cohort; not a universal threshold or chest-sensor calibration."},
    {"url": "https://physionet.org/content/umwdb/1.0.0/",
     "use": "Stride intervals fluctuate and exhibit temporal dependence. Our short AR(1) sequence is only a heuristic, not a reproduction of long-range fractal gait dynamics."},
    {"url": "https://docs.scipy.org/doc/scipy/reference/generated/scipy.interpolate.PchipInterpolator.html",
     "use": "Shape-preserving monotone interpolation for the observation time map."},
]


def sha(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def text_sha(path: Path) -> str:
    """Hash tracked text consistently across LF and CRLF checkouts."""
    return sha(path.read_bytes().replace(b"\r\n", b"\n"))


def save(path, obj):
    path.write_text(json.dumps(obj, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def csv_bytes(frame):
    return frame.to_csv(index=False, lineterminator="\n").encode()


def timing_plan(day: int, condition: str) -> dict:
    rng = np.random.default_rng(SEED + day * 109)
    amplitude = float(rng.uniform(*RANGES[condition]))
    noise = rng.normal(size=27)
    correlated = np.empty(27)
    correlated[0] = noise[0]
    for i in range(1, len(noise)):
        correlated[i] = .35 * correlated[i - 1] + np.sqrt(1 - .35 ** 2) * noise[i]
    correlated -= correlated.mean()
    correlated /= correlated.std()
    correlated = np.clip(correlated, -2, 2)
    correlated -= correlated.mean()
    intervals = .7 * (1 + amplitude * correlated)
    if np.any(intervals <= .52):
        raise ValueError("Predeclared timing draw is not monotone/plausible; do not silently resample")
    # Fixed phase landmarks of the existing dominant one-second waveform.
    # These are NOT measured foot contacts or independent gait ground truth.
    source_markers = np.array([k + offset for k in range(14) for offset in (.26, .72)])
    target_markers = np.r_[.4, .4 + np.cumsum(intervals)]
    return {"day": day, "condition": condition, "seed": SEED + day * 109,
            "nominal_step_interval_cv_percent": amplitude * 100,
            "actual_construction_step_cv_percent": float(100 * intervals.std() / intervals.mean()),
            "source_knots_s": np.r_[0, source_markers, 14].tolist(),
            "target_knots_s": np.r_[0, target_markers, 20].tolist(),
            "reference_waveform_markers_s": target_markers.tolist()}


def prepare():
    if (HERE / "original_csvs.zip").exists() or (HERE / "plan.json").exists():
        raise FileExistsError("Original backup/plan exists; preserve it")
    manifest = pd.read_csv(DATA.parent / "all_indicators_30day_manifest.csv")
    rows = manifest[manifest.indicator == "stride_variability"].sort_values("day_number")
    if rows.day_number.tolist() != list(range(1, 31)):
        raise ValueError("Expected exactly 30 original stride recordings")
    records = []
    contents = {}
    for row in rows.to_dict("records"):
        filename = Path(row["file_name"]).name
        path = DATA / filename
        previous_attempt_sha256 = sha(path.read_bytes())
        with zipfile.ZipFile(DATA / "timing_variation_v2/original_csvs.zip") as originals:
            raw = originals.read(filename)
        original = pd.read_csv(io.BytesIO(raw))
        if len(original) != 1001 or not np.allclose(np.diff(original.counter_ms), 20):
            raise ValueError(f"{filename}: unexpected original time axis")
        contents[filename] = raw
        records.append(timing_plan(int(row["day_number"]), row["condition"]) |
                       {"file": filename, "original_sha256": sha(raw), "previous_attempt_sha256": previous_attempt_sha256})
    with zipfile.ZipFile(HERE / "original_csvs.zip", "x", zipfile.ZIP_DEFLATED) as archive:
        for name, raw in contents.items():
            archive.writestr(name, raw)
    plan = {
        "version": "stride_observation_timing_v3", "seed": SEED,
        "method": "Shared monotone PCHIP time map for six axes; linear signal interpolation; recompute both magnitudes.",
        "parameters": {"AR1_rho": .35, "step_interval_cv_ranges": RANGES,
                       "duration_s": 20, "sample_rate_hz": 50, "rows": 1001},
        "interpretation": "Heuristic low/high timing stress conditions, not clinical cutoffs. The two waveform maxima per original cycle are mapped to mean 0.7 s step spacing (~86 steps/min, 1.4 s stride proxy) with bounded interval fluctuations. This slow synthetic cadence resolves the 0.46 s secondary-peak/refractory ambiguity; it is not calibrated to a population.",
        "physics_limit": "Observation-space time warp only. Gyro amplitude is interpolated, not rescaled by time-map derivative; no new dynamically consistent OpenSim solution is claimed.",
        "labels": "Existing low/high condition labels retained by design. Timing amplitude is intentionally label-dependent; no model-accuracy tuning.",
        "reference_events": "0.26+k and 0.72+k are the two original waveform phase landmarks per base cycle; transformed markers are internal construction references, not independently verified heel strikes.",
        "previous_results": "Training_Model/Stride variability/synthetic_30day remains frozen v1; its scores and source hashes do not describe these revised raw CSVs.",
        "development_history": "V2 fixed one-second dominant landmarks; QA found inconsistent secondary-peak detection. V3 retains both original maxima and slower cadence so all intended peaks remain above the unchanged detector refractory spacing. All-record signal QA informed this revision; it is not an untouched external validation dataset. No classification scores were used.",
        "shared_manifest": "The parent manifest is left unchanged by scope. Its shape/labels/splits remain valid; this local sidecar supersedes its source_method for these 30 files.",
        "shared_manifest_sha256": sha((DATA.parent / "all_indicators_30day_manifest.csv").read_bytes()),
        "original_archive_sha256": sha((HERE / "original_csvs.zip").read_bytes()),
        "transform_script_sha256": text_sha(Path(__file__)),
        "environment": {"python": platform.python_version(), "numpy": np.__version__, "pandas": pd.__version__, "scipy": scipy.__version__},
        "references": REFERENCES, "recordings": records,
    }
    save(HERE / "plan.json", plan)
    print("Original 30 CSVs backed up; all timing draws frozen before transformation/evaluation.")


def transform(original, record):
    times = original.elapsed_s.to_numpy(dtype=float)
    mapping = PchipInterpolator(record["target_knots_s"], record["source_knots_s"], extrapolate=False)
    source_times = mapping(times)
    if not np.isfinite(source_times).all() or not (np.diff(source_times) > 0).all():
        raise ValueError("Invalid observation time map")
    output = original.copy()
    for axis in AXES:
        values = np.interp(source_times, times, original[axis].to_numpy(dtype=float))
        output[axis] = np.round(values, 8) if axis.endswith("_g") else np.rint(values).astype(int)
    output["a_mag_g"] = np.round(np.linalg.norm(output[AXES[:3]].to_numpy(), axis=1), 8)
    output["g_mag_lsb"] = np.rint(np.linalg.norm(output[AXES[3:]].to_numpy(), axis=1)).astype(int)
    return output


def measurement(frame, filename):
    t = frame.counter_ms.to_numpy(dtype=float) / 1000
    detection = detect_steps(frame.a_mag_g.to_numpy(), t)
    metrics = calculate_stride_metrics(filename, t, detection)
    return metrics, t[detection.final_peaks]


def validate(original, revised, record):
    assert original.columns.tolist() == revised.columns.tolist()
    assert len(revised) == 1001
    np.testing.assert_array_equal(original[["elapsed_s", "counter_ms"]], revised[["elapsed_s", "counter_ms"]])
    assert np.isfinite(revised.to_numpy()).all()
    np.testing.assert_allclose(revised.a_mag_g, np.linalg.norm(revised[AXES[:3]], axis=1), atol=2e-8, rtol=0)
    np.testing.assert_allclose(revised.g_mag_lsb, np.linalg.norm(revised[AXES[3:]], axis=1), atol=.500001, rtol=0)
    before, _ = measurement(original, record["file"])
    after, peaks = measurement(revised, record["file"])
    expected = np.asarray(record["reference_waveform_markers_s"])
    # Compare constructed phase landmarks; do not interpret as gait detector validation.
    timing_error = float(np.mean(np.abs(peaks - expected))) if len(peaks) == len(expected) else None
    steady = expected[(expected >= 3) & (expected <= 19)]
    intervals = steady[2:] - steady[:-2]
    return {"file": record["file"], "day": record["day"], "condition": record["condition"],
            "split": "train" if record["day"] <= 18 else "validation" if record["day"] <= 24 else "test",
            "before_stride_cv_percent": before.stride_time_cv_percent,
            "after_stride_cv_percent": after.stride_time_cv_percent,
            "construction_marker_stride_cv_percent": float(100 * intervals.std() / intervals.mean()),
            "mean_step_time_s": after.mean_step_time_s, "mean_stride_time_s": after.mean_stride_time_s,
            "detected_peaks": len(peaks), "reference_waveform_markers": len(expected),
            "waveform_marker_timing_mae_s": timing_error, "quality": after.quality}


def run(verify=False):
    plan = json.loads((HERE / "plan.json").read_text())
    if text_sha(Path(__file__)) != plan["transform_script_sha256"]:
        raise ValueError("Transform changed after plan freeze")
    if sha((HERE / "original_csvs.zip").read_bytes()) != plan["original_archive_sha256"]:
        raise ValueError("Backup archive changed")
    if not verify and (HERE / "validation_report.json").exists():
        raise FileExistsError("Revision already applied; use verify")
    reports, rendered = [], {}
    with zipfile.ZipFile(HERE / "original_csvs.zip") as archive:
        for record in plan["recordings"]:
            raw = archive.read(record["file"])
            if sha(raw) != record["original_sha256"]:
                raise ValueError("Backup source hash mismatch")
            original = pd.read_csv(io.BytesIO(raw))
            output = csv_bytes(transform(original, record))
            revised = pd.read_csv(io.BytesIO(output))
            reports.append(validate(original, revised, record) |
                           {"original_sha256": record["original_sha256"], "revised_sha256": sha(output)})
            rendered[record["file"]] = output
            current = (DATA / record["file"]).read_bytes()
            if verify:
                if current.replace(b"\r\n", b"\n") != output:
                    raise ValueError(f"Reproducibility failed: {record['file']}")
            elif sha(current) != record["previous_attempt_sha256"]:
                raise ValueError("Source changed since V3 plan; refuse to overwrite")
    if not verify:
        # All transforms and structural checks finish before any CSV is replaced.
        for name, contents in rendered.items():
            temp = DATA / (name + ".tmp")
            temp.write_bytes(contents)
            temp.replace(DATA / name)
        save(HERE / "validation_report.json", {"plan_sha256": text_sha(HERE / "plan.json"),
             "note": "Signal checks only; no training or test classification scores. All splits use the same predeclared mechanism.",
             "recordings": reports})
        pd.DataFrame(reports).to_csv(HERE / "before_after_metrics.csv", index=False)
    summary = pd.DataFrame(reports).groupby("condition").after_stride_cv_percent.agg(["min", "mean", "max"])
    print(summary.to_string())
    print("Verified all 30 revisions against their archived originals." if verify else "Revised only the 30 stride CSVs; original archive retained.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=["prepare", "apply", "verify"])
    args = parser.parse_args()
    if args.stage == "prepare":
        prepare()
    else:
        run(verify=args.stage == "verify")
