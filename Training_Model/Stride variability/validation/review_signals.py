"""Review walking signals; save summary tables beside validation/ and plots under outputs/."""

from pathlib import Path
import sys

import numpy as np
import pandas as pd
import matplotlib.pyplot as plt


# Resolve paths from this script so it can run from any working directory.
ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "Training_Model/Stride variability"))

from stride_variability import (
    detect_steps,
    walking_files,
    analyse_file,
    metrics_to_dict,
)


# Keep summary tables separate from generated plots and per-peak exports.
RESULTS = Path(__file__).resolve().parent.parent / "validation_results"
OUT = ROOT / "outputs/stride_validation/review"
RESULTS.mkdir(parents=True, exist_ok=True)
OUT.mkdir(parents=True, exist_ok=True)

rows = []

# Summarise every walking trial, but plot only these representative files.
selected = {
    "StraightWalk_60s.csv",
    "StraightWalk_45s_1.csv",
    "Walk_10m_1.csv",
    "walking_normal_1.csv",
    "walking_normal_3.csv",
    "walking_normal_4.csv",
    "walking_normal_6.csv",
}

for path in walking_files(ROOT / "Data/Real/IMU/imu_logs"):
    df = pd.read_csv(path)

    # Use recorded timestamps rather than assuming perfectly uniform sampling.
    t = (df.counter_ms.to_numpy(float) - df.counter_ms.iloc[0]) / 1000
    a = df.a_mag_g.to_numpy(float)

    # Detect on the full recording before applying the current 3 s / 1 s trim.
    # Trimming here selects peaks for analysis; it does not rerun detection.
    d = detect_steps(a, t)
    p = d.final_peaks[
        (t[d.final_peaks] >= 3) & (t[d.final_peaks] <= t[-1] - 1)
    ]

    # Adjacent peaks define step intervals, not the two-step stride intervals.
    # The current dataset has enough retained peaks for these summary statistics.
    intervals = np.diff(t[p])
    dt = np.diff(t)
    row = metrics_to_dict(analyse_file(path))

    # These relative cutoffs flag unusual detector output for review.
    # They are exploratory checks, not clinical thresholds or ground-truth tests.
    row.update(
        sample_dt_min_s=dt.min(),
        sample_dt_median_s=np.median(dt),
        sample_dt_max_s=dt.max(),
        step_min_s=intervals.min(),
        step_median_s=np.median(intervals),
        step_max_s=intervals.max(),
        short_intervals=int((intervals < 0.7 * np.median(intervals)).sum()),
        long_intervals=int((intervals > 1.6 * np.median(intervals)).sum()),
    )
    rows.append(row)

    if path.name not in selected:
        continue

    # The first retained peak has no preceding retained step interval.
    pd.DataFrame(
        {
            "peak_s": t[p],
            "preceding_step_s": np.r_[np.nan, intervals],
            "recovered": np.isin(p, d.recovered_peaks),
        }
    ).to_csv(OUT / (path.stem + "_peaks.csv"), index=False)

    # Align acceleration, raw gyro channels (LSB), and step timing for comparison.
    # Gyro changes need not coincide exactly with acceleration peaks.
    fig, axs = plt.subplots(6, 1, figsize=(14, 12), sharex=True)

    axs[0].plot(t, a, color="gray", alpha=0.45, lw=0.7, label="raw")
    axs[0].plot(t, d.smoothed_signal, lw=0.9, label="smoothed")
    axs[0].scatter(
        t[d.final_peaks],
        d.smoothed_signal[d.final_peaks],
        s=10,
    )
    axs[0].scatter(
        t[d.recovered_peaks],
        d.smoothed_signal[d.recovered_peaks],
        s=65,
        marker="x",
        color="orange",
    )
    axs[0].set_ylabel("accel (g)")
    axs[0].legend(loc="upper right")

    for ax, c in zip(axs[1:5], ["gx_lsb", "gy_lsb", "gz_lsb", "g_mag_lsb"]):
        ax.plot(t, df[c], lw=0.7)
        ax.set_ylabel(c)

    axs[5].plot(t[p][1:], intervals, "o-", ms=3)
    axs[5].set_ylabel("step interval (s)")

    # Shading shows excluded margins; signal traces still cover the full file.
    for ax in axs:
        ax.axvspan(0, 3, color="gray", alpha=0.15)
        ax.axvspan(t[-1] - 1, t[-1], color="gray", alpha=0.15)
        ax.grid(alpha=0.2)

    axs[-1].set_xlabel("Seconds from recording start")
    fig.suptitle(path.name)
    fig.tight_layout()
    fig.savefig(OUT / (path.stem + "_full.png"), dpi=110)

    # Interior six-second window supports review at readable scale.
    mid = t[-1] / 2
    for ax in axs:
        ax.set_xlim(mid - 3, mid + 3)

    fig.savefig(OUT / (path.stem + "_middle.png"), dpi=110)
    plt.close(fig)


# Export one row per trial, including sampling jitter and detected-step ranges.
pd.DataFrame(rows).to_csv(RESULTS / "validation_summary.csv", index=False)
print(
    pd.DataFrame(rows)[
        [
            "source_file",
            "stride_time_cv_percent",
            "sample_dt_min_s",
            "sample_dt_median_s",
            "sample_dt_max_s",
            "step_min_s",
            "step_median_s",
            "step_max_s",
            "short_intervals",
            "long_intervals",
        ]
    ].to_string(index=False)
)


# Exploratory minimum-distance sensitivity; restore module setting afterwards.
import stride_variability as module

sensitivity = []
original_distance = module.MIN_PEAK_DISTANCE_SAMPLES

try:
    for path in walking_files(ROOT / "Data/Real/IMU/imu_logs"):
        df = pd.read_csv(path)
        t = (df.counter_ms.to_numpy(float) - df.counter_ms.iloc[0]) / 1000
        a = df.a_mag_g.to_numpy(float)

        # Reset the reference detector before each trial's parameter sweep.
        module.MIN_PEAK_DISTANCE_SAMPLES = original_distance
        base = detect_steps(a, t).final_peaks

        # At exactly 50 Hz these correspond to 0.40, 0.44, 0.48, and 0.52 s.
        # Actual durations depend on timestamps; recovery has its own gap rules.
        for distance in [20, 22, 24, 26]:
            module.MIN_PEAK_DISTANCE_SAMPLES = distance
            d = detect_steps(a, t)
            m = module.calculate_stride_metrics(path.name, t, d)

            # Symmetric difference counts added and removed peak indices.
            # A shifted peak counts twice; zero means identical final peak sets.
            sensitivity.append(
                dict(
                    file=path.name,
                    min_distance_samples=distance,
                    changed_peak_indices=len(set(base) ^ set(d.final_peaks)),
                    cv=m.stride_time_cv_percent,
                )
            )
finally:
    # Restore the imported module's setting even if a trial fails.
    module.MIN_PEAK_DISTANCE_SAMPLES = original_distance

pd.DataFrame(sensitivity).to_csv(
    RESULTS / "distance_sensitivity.csv",
    index=False,
)
