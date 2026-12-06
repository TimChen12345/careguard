from __future__ import annotations

import argparse
import sys
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd


SCRIPT_DIR = Path(__file__).resolve().parent

if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from stride_variability import (
    START_MARGIN_S,
    END_MARGIN_S,
    analyse_file,
    detect_steps,
    walking_files,
)


def load_detection(path: Path):
    df = pd.read_csv(path)

    signal = df["a_mag_g"].to_numpy(dtype=float)
    counter_ms = df["counter_ms"].to_numpy(dtype=float)

    times_s = (counter_ms - counter_ms[0]) / 1000.0

    detection = detect_steps(
        signal=signal,
        times_s=times_s,
    )

    return df, times_s, signal, detection


def save_peak_validation(
    path: Path,
    output_path: Path,
) -> None:
    _, times_s, _, detection = load_detection(path)

    plt.figure(figsize=(14, 6))

    plt.plot(
        times_s,
        detection.smoothed_signal,
        linewidth=1.0,
        label="Smoothed acceleration magnitude",
    )

    plt.axhline(
        detection.base_threshold,
        linestyle="--",
        linewidth=1.0,
        label="Base threshold",
    )

    plt.scatter(
        times_s[detection.final_peaks],
        detection.smoothed_signal[
            detection.final_peaks
        ],
        s=24,
        label="Detected step peaks",
        zorder=3,
    )

    if len(detection.recovered_peaks):
        plt.scatter(
            times_s[detection.recovered_peaks],
            detection.smoothed_signal[
                detection.recovered_peaks
            ],
            s=90,
            marker="x",
            linewidths=2.5,
            label="Recovered peaks",
            zorder=4,
        )

    plt.xlabel("Time (s)")
    plt.ylabel("Acceleration magnitude (g)")
    plt.title(
        f"Stride peak detection - {path.name}"
    )
    plt.legend()
    plt.tight_layout()
    plt.savefig(output_path, dpi=180)
    plt.close()


def save_recovery_zoom(
    path: Path,
    output_path: Path,
    start_s: float = 20.0,
    end_s: float = 24.0,
) -> None:
    _, times_s, _, detection = load_detection(path)

    mask = (
        (times_s >= start_s)
        & (times_s <= end_s)
    )

    plt.figure(figsize=(14, 6))

    plt.plot(
        times_s[mask],
        detection.smoothed_signal[mask],
        linewidth=1.4,
        label="Smoothed acceleration magnitude",
    )

    plt.axhline(
        detection.base_threshold,
        linestyle="--",
        linewidth=1.0,
        label="Base threshold",
    )

    plt.axhline(
        detection.recovery_threshold,
        linestyle=":",
        linewidth=1.0,
        label="Recovery threshold",
    )

    base_in_range = np.asarray(
        [
            idx
            for idx in detection.base_peaks
            if start_s <= times_s[idx] <= end_s
        ],
        dtype=int,
    )

    if len(base_in_range):
        plt.scatter(
            times_s[base_in_range],
            detection.smoothed_signal[
                base_in_range
            ],
            s=40,
            label="Base detector peaks",
            zorder=3,
        )

    recovered_in_range = np.asarray(
        [
            idx
            for idx in detection.recovered_peaks
            if start_s <= times_s[idx] <= end_s
        ],
        dtype=int,
    )

    if len(recovered_in_range):
        plt.scatter(
            times_s[recovered_in_range],
            detection.smoothed_signal[
                recovered_in_range
            ],
            s=110,
            marker="x",
            linewidths=3,
            label="Recovered peak",
            zorder=5,
        )

        for idx in recovered_in_range:
            plt.annotate(
                f"Recovered\n{times_s[idx]:.2f}s",
                xy=(
                    times_s[idx],
                    detection.smoothed_signal[idx],
                ),
                xytext=(
                    times_s[idx] - 0.55,
                    detection.smoothed_signal[idx] + 0.08,
                ),
                arrowprops={
                    "arrowstyle": "->"
                },
            )

    plt.xlabel("Time (s)")
    plt.ylabel("Acceleration magnitude (g)")
    plt.title(
        "Long-gap recovery validation - "
        f"{path.name}"
    )
    plt.legend()
    plt.tight_layout()
    plt.savefig(output_path, dpi=180)
    plt.close()


def build_summary(
    input_dir: Path,
) -> pd.DataFrame:
    rows = []

    for path in walking_files(input_dir):
        metrics = analyse_file(path)

        rows.append(
            {
                "source_file":
                    metrics.source_file,
                "duration_s":
                    round(metrics.duration_s, 4),
                "valid_stride_count":
                    metrics.valid_stride_count,
                "mean_stride_time_s":
                    round(
                        metrics.mean_stride_time_s,
                        4,
                    ),
                "stride_time_std_s":
                    round(
                        metrics.stride_time_std_s,
                        4,
                    ),
                "stride_time_cv_percent":
                    round(
                        metrics.stride_time_cv_percent,
                        4,
                    ),
                "median_stride_time_s":
                    round(
                        metrics.median_stride_time_s,
                        4,
                    ),
                "min_stride_time_s":
                    round(
                        metrics.min_stride_time_s,
                        4,
                    ),
                "max_stride_time_s":
                    round(
                        metrics.max_stride_time_s,
                        4,
                    ),
                "recovered_peaks":
                    metrics.recovered_peaks,
                "quality":
                    metrics.quality,
            }
        )

    return pd.DataFrame(rows)


def save_cv_comparison(
    summary: pd.DataFrame,
    output_path: Path,
) -> None:
    x = np.arange(len(summary))

    plt.figure(figsize=(15, 7))

    plt.plot(
        x,
        summary["stride_time_cv_percent"],
        marker="o",
        linewidth=1.5,
    )

    plt.xticks(
        x,
        summary["source_file"],
        rotation=45,
        ha="right",
    )

    plt.xlabel("Walking trial")
    plt.ylabel("Stride time CV (%)")
    plt.title(
        "Stride variability across walking trials"
    )

    plt.tight_layout()
    plt.savefig(output_path, dpi=180)
    plt.close()


def save_stride_time_comparison(
    summary: pd.DataFrame,
    output_path: Path,
) -> None:
    x = np.arange(len(summary))

    plt.figure(figsize=(15, 7))

    plt.plot(
        x,
        summary["mean_stride_time_s"],
        marker="o",
        linewidth=1.5,
        label="Mean stride time",
    )

    plt.xticks(
        x,
        summary["source_file"],
        rotation=45,
        ha="right",
    )

    plt.xlabel("Walking trial")
    plt.ylabel("Mean stride time (s)")
    plt.title(
        "Mean stride time across walking trials"
    )

    plt.tight_layout()
    plt.savefig(output_path, dpi=180)
    plt.close()


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--input-dir",
        type=Path,
        required=True,
    )

    parser.add_argument(
        "--output-dir",
        type=Path,
        required=True,
    )

    return parser.parse_args()


def main() -> None:
    args = parse_args()

    args.output_dir.mkdir(
        parents=True,
        exist_ok=True,
    )

    summary = build_summary(
        args.input_dir
    )

    summary_csv = (
        args.output_dir
        / "stride_variability_summary.csv"
    )

    summary.to_csv(
        summary_csv,
        index=False,
    )

    normal_file = (
        args.input_dir
        / "StraightWalk_60s.csv"
    )

    recovery_file = (
        args.input_dir
        / "walking_normal_4.csv"
    )

    normal_plot = (
        args.output_dir
        / "stride_peak_validation.png"
    )

    recovery_plot = (
        args.output_dir
        / "stride_recovery_validation.png"
    )

    cv_plot = (
        args.output_dir
        / "stride_cv_across_trials.png"
    )

    stride_time_plot = (
        args.output_dir
        / "mean_stride_time_across_trials.png"
    )

    save_peak_validation(
        normal_file,
        normal_plot,
    )

    save_recovery_zoom(
        recovery_file,
        recovery_plot,
    )

    save_cv_comparison(
        summary,
        cv_plot,
    )

    save_stride_time_comparison(
        summary,
        stride_time_plot,
    )

    print(
        "===== STRIDE VARIABILITY "
        "VISUALISATION ====="
    )
    print(
        f"files_processed={len(summary)}"
    )
    print(
        "mean_cv_percent="
        f"{summary['stride_time_cv_percent'].mean():.3f}"
    )
    print(
        "min_cv_percent="
        f"{summary['stride_time_cv_percent'].min():.3f}"
    )
    print(
        "max_cv_percent="
        f"{summary['stride_time_cv_percent'].max():.3f}"
    )
    print(
        "files_with_recovery="
        f"{int((summary['recovered_peaks'] > 0).sum())}"
    )
    print()
    print(f"summary_csv={summary_csv}")
    print(f"normal_plot={normal_plot}")
    print(f"recovery_plot={recovery_plot}")
    print(f"cv_plot={cv_plot}")
    print(
        f"stride_time_plot={stride_time_plot}"
    )


if __name__ == "__main__":
    main()
