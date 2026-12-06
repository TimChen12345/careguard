from __future__ import annotations

import argparse
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd


SAMPLING_RATE_HZ = 50.0
SMOOTH_WINDOW_SAMPLES = 5
MIN_PEAK_DISTANCE_SAMPLES = 24

BASE_THRESHOLD_K = 0.50
RECOVERY_THRESHOLD_K = 0.25

LONG_GAP_FACTOR = 1.60
RECOVERY_MIN_SIDE_FACTOR = 0.45

START_MARGIN_S = 3.0
END_MARGIN_S = 1.0

MIN_VALID_STRIDES = 5


@dataclass
class DetectionResult:
    base_peaks: np.ndarray
    final_peaks: np.ndarray
    recovered_peaks: np.ndarray
    smoothed_signal: np.ndarray
    base_threshold: float
    recovery_threshold: float
    median_step_interval_s: float


@dataclass
class StrideMetrics:
    source_file: str
    duration_s: float
    total_detected_peaks: int
    steady_state_peaks: int
    recovered_peaks: int
    valid_stride_count: int
    mean_step_time_s: float
    mean_stride_time_s: float
    stride_time_std_s: float
    stride_time_cv_percent: float
    median_stride_time_s: float
    min_stride_time_s: float
    max_stride_time_s: float
    quality: str


def smooth_signal(values: np.ndarray) -> np.ndarray:
    """Apply a centred moving-average smoother."""
    return (
        pd.Series(values)
        .rolling(
            window=SMOOTH_WINDOW_SAMPLES,
            center=True,
            min_periods=1,
        )
        .mean()
        .to_numpy(dtype=float)
    )


def calculate_thresholds(
    smoothed: np.ndarray,
) -> tuple[float, float]:
    mean = float(np.mean(smoothed))
    std = float(np.std(smoothed))

    base_threshold = mean + BASE_THRESHOLD_K * std
    recovery_threshold = mean + RECOVERY_THRESHOLD_K * std

    return base_threshold, recovery_threshold


def find_local_maxima(
    values: np.ndarray,
    threshold: float,
) -> np.ndarray:
    """Return local maxima above a supplied amplitude threshold."""
    candidates = [
        i
        for i in range(1, len(values) - 1)
        if (
            values[i] > threshold
            and values[i] > values[i - 1]
            and values[i] >= values[i + 1]
        )
    ]

    return np.asarray(candidates, dtype=int)


def select_strongest_peaks(
    candidates: np.ndarray,
    values: np.ndarray,
) -> np.ndarray:
    """
    Enforce a refractory distance between candidate peaks.

    If two candidates occur within the minimum distance, retain the
    candidate with the larger smoothed acceleration magnitude.
    """
    selected: list[int] = []

    for idx_value in candidates:
        idx = int(idx_value)

        if not selected:
            selected.append(idx)
            continue

        previous = selected[-1]

        if idx - previous >= MIN_PEAK_DISTANCE_SAMPLES:
            selected.append(idx)
        elif values[idx] > values[previous]:
            selected[-1] = idx

    return np.asarray(selected, dtype=int)


def recover_long_gap_peaks(
    base_peaks: np.ndarray,
    times_s: np.ndarray,
    smoothed: np.ndarray,
    recovery_threshold: float,
) -> tuple[np.ndarray, np.ndarray, float]:
    """
    Recover at most one plausible missed step inside an unusually long gap.

    The rule is trial-independent:
      1. Estimate normal step timing using the median detected interval.
      2. Flag gaps longer than LONG_GAP_FACTOR times that median.
      3. Search for a weaker local maximum inside the gap.
      4. Require the candidate to satisfy the lower recovery threshold
         and remain sufficiently separated from both neighbouring peaks.
      5. Select the candidate closest to the expected midpoint.
    """
    if len(base_peaks) < 3:
        return (
            base_peaks.copy(),
            np.asarray([], dtype=int),
            float("nan"),
        )

    base_intervals = np.diff(times_s[base_peaks])
    median_step = float(np.median(base_intervals))

    result: list[int] = [int(base_peaks[0])]
    recovered: list[int] = []

    for left_value, right_value in zip(
        base_peaks[:-1],
        base_peaks[1:],
    ):
        left = int(left_value)
        right = int(right_value)

        gap = float(times_s[right] - times_s[left])

        if gap > LONG_GAP_FACTOR * median_step:
            expected_time = float(
                times_s[left] + gap / 2.0
            )

            candidates: list[int] = []

            for idx in range(left + 1, right):
                if not (
                    smoothed[idx] >= recovery_threshold
                    and smoothed[idx] > smoothed[idx - 1]
                    and smoothed[idx] >= smoothed[idx + 1]
                ):
                    continue

                left_distance = float(
                    times_s[idx] - times_s[left]
                )
                right_distance = float(
                    times_s[right] - times_s[idx]
                )

                minimum_side_distance = (
                    RECOVERY_MIN_SIDE_FACTOR * median_step
                )

                if (
                    left_distance >= minimum_side_distance
                    and right_distance >= minimum_side_distance
                ):
                    candidates.append(idx)

            if candidates:
                best = min(
                    candidates,
                    key=lambda idx: (
                        abs(times_s[idx] - expected_time),
                        -smoothed[idx],
                    ),
                )

                result.append(best)
                recovered.append(best)

        result.append(right)

    final_peaks = np.asarray(
        sorted(set(result)),
        dtype=int,
    )

    return (
        final_peaks,
        np.asarray(recovered, dtype=int),
        median_step,
    )


def detect_steps(
    signal: np.ndarray,
    times_s: np.ndarray,
) -> DetectionResult:
    smoothed = smooth_signal(signal)

    (
        base_threshold,
        recovery_threshold,
    ) = calculate_thresholds(smoothed)

    candidates = find_local_maxima(
        smoothed,
        base_threshold,
    )

    base_peaks = select_strongest_peaks(
        candidates,
        smoothed,
    )

    (
        final_peaks,
        recovered_peaks,
        median_step,
    ) = recover_long_gap_peaks(
        base_peaks,
        times_s,
        smoothed,
        recovery_threshold,
    )

    return DetectionResult(
        base_peaks=base_peaks,
        final_peaks=final_peaks,
        recovered_peaks=recovered_peaks,
        smoothed_signal=smoothed,
        base_threshold=base_threshold,
        recovery_threshold=recovery_threshold,
        median_step_interval_s=median_step,
    )


def calculate_stride_metrics(
    source_file: str,
    times_s: np.ndarray,
    detection: DetectionResult,
) -> StrideMetrics:
    duration_s = float(times_s[-1])

    steady_peaks = np.asarray(
        [
            int(idx)
            for idx in detection.final_peaks
            if (
                times_s[idx] >= START_MARGIN_S
                and times_s[idx]
                <= duration_s - END_MARGIN_S
            )
        ],
        dtype=int,
    )

    step_intervals = (
        np.diff(times_s[steady_peaks])
        if len(steady_peaks) >= 2
        else np.asarray([], dtype=float)
    )

    stride_intervals = (
        times_s[steady_peaks[2:]]
        - times_s[steady_peaks[:-2]]
        if len(steady_peaks) >= 3
        else np.asarray([], dtype=float)
    )

    valid_stride_count = int(len(stride_intervals))

    if valid_stride_count == 0:
        mean_stride = float("nan")
        std_stride = float("nan")
        cv_stride = float("nan")
        median_stride = float("nan")
        min_stride = float("nan")
        max_stride = float("nan")
    else:
        mean_stride = float(np.mean(stride_intervals))
        std_stride = float(np.std(stride_intervals))

        cv_stride = (
            std_stride / mean_stride * 100.0
            if mean_stride > 0
            else float("nan")
        )

        median_stride = float(
            np.median(stride_intervals)
        )
        min_stride = float(
            np.min(stride_intervals)
        )
        max_stride = float(
            np.max(stride_intervals)
        )

    mean_step = (
        float(np.mean(step_intervals))
        if len(step_intervals)
        else float("nan")
    )

    quality = (
        "OK"
        if valid_stride_count >= MIN_VALID_STRIDES
        else "INSUFFICIENT_STRIDES"
    )

    return StrideMetrics(
        source_file=source_file,
        duration_s=duration_s,
        total_detected_peaks=int(
            len(detection.final_peaks)
        ),
        steady_state_peaks=int(
            len(steady_peaks)
        ),
        recovered_peaks=int(
            len(detection.recovered_peaks)
        ),
        valid_stride_count=valid_stride_count,
        mean_step_time_s=mean_step,
        mean_stride_time_s=mean_stride,
        stride_time_std_s=std_stride,
        stride_time_cv_percent=cv_stride,
        median_stride_time_s=median_stride,
        min_stride_time_s=min_stride,
        max_stride_time_s=max_stride,
        quality=quality,
    )


def analyse_file(path: Path) -> StrideMetrics:
    df = pd.read_csv(path)

    required_columns = {
        "a_mag_g",
        "counter_ms",
    }

    missing = required_columns - set(df.columns)

    if missing:
        raise ValueError(
            f"{path.name}: missing required columns "
            f"{sorted(missing)}"
        )

    if len(df) < 3:
        raise ValueError(
            f"{path.name}: insufficient samples"
        )

    signal = df["a_mag_g"].to_numpy(dtype=float)

    counter_ms = df["counter_ms"].to_numpy(
        dtype=float
    )

    if (
        not np.all(np.isfinite(signal))
        or not np.all(np.isfinite(counter_ms))
    ):
        raise ValueError(
            f"{path.name}: non-finite sensor data"
        )

    counter_diffs = np.diff(counter_ms)

    if np.any(counter_diffs <= 0):
        raise ValueError(
            f"{path.name}: counter_ms must be "
            "strictly increasing"
        )

    times_s = (
        counter_ms - counter_ms[0]
    ) / 1000.0

    detection = detect_steps(
        signal,
        times_s,
    )

    return calculate_stride_metrics(
        source_file=path.name,
        times_s=times_s,
        detection=detection,
    )


def walking_files(input_dir: Path) -> list[Path]:
    files = []

    for path in input_dir.glob("*.csv"):
        name = path.name

        if (
            name.startswith("StraightWalk_")
            or name.startswith("Walk_10m_")
            or name.startswith("walking_normal_")
        ):
            files.append(path)

    return sorted(
        files,
        key=lambda path: path.name.lower(),
    )


def metrics_to_dict(
    metrics: StrideMetrics,
) -> dict[str, object]:
    def rounded(value: float) -> float:
        return (
            round(value, 4)
            if np.isfinite(value)
            else float("nan")
        )

    return {
        "source_file": metrics.source_file,
        "duration_s": rounded(metrics.duration_s),
        "total_detected_peaks":
            metrics.total_detected_peaks,
        "steady_state_peaks":
            metrics.steady_state_peaks,
        "recovered_peaks":
            metrics.recovered_peaks,
        "valid_stride_count":
            metrics.valid_stride_count,
        "mean_step_time_s":
            rounded(metrics.mean_step_time_s),
        "mean_stride_time_s":
            rounded(metrics.mean_stride_time_s),
        "stride_time_std_s":
            rounded(metrics.stride_time_std_s),
        "stride_time_cv_percent":
            rounded(
                metrics.stride_time_cv_percent
            ),
        "median_stride_time_s":
            rounded(metrics.median_stride_time_s),
        "min_stride_time_s":
            rounded(metrics.min_stride_time_s),
        "max_stride_time_s":
            rounded(metrics.max_stride_time_s),
        "quality": metrics.quality,
    }


def run_batch(
    input_dir: Path,
    output_csv: Path,
) -> pd.DataFrame:
    files = walking_files(input_dir)

    if not files:
        raise FileNotFoundError(
            f"No supported walking CSV files found "
            f"in {input_dir}"
        )

    rows = []

    for path in files:
        metrics = analyse_file(path)
        rows.append(metrics_to_dict(metrics))

    result = pd.DataFrame(rows)

    output_csv.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    result.to_csv(
        output_csv,
        index=False,
    )

    return result


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Calculate stride-time variability "
            "from walking IMU CSV files."
        )
    )

    parser.add_argument(
        "--input-dir",
        type=Path,
        required=True,
        help=(
            "Directory containing walking IMU "
            "CSV files."
        ),
    )

    parser.add_argument(
        "--output-csv",
        type=Path,
        required=True,
        help="Destination summary CSV file.",
    )

    return parser.parse_args()


def main() -> None:
    args = parse_args()

    result = run_batch(
        input_dir=args.input_dir,
        output_csv=args.output_csv,
    )

    print(
        "===== STRIDE VARIABILITY "
        "PYTHON BATCH ANALYSIS ====="
    )

    for _, row in result.iterrows():
        print(
            f"{row['source_file']} | "
            f"strides={row['valid_stride_count']} | "
            f"mean_stride="
            f"{row['mean_stride_time_s']:.3f}s | "
            f"std="
            f"{row['stride_time_std_s']:.3f}s | "
            f"CV="
            f"{row['stride_time_cv_percent']:.2f}% | "
            f"recovered="
            f"{row['recovered_peaks']} | "
            f"quality={row['quality']}"
        )

    print()
    print(f"files_processed={len(result)}")
    print(
        "files_with_recovery="
        f"{int((result['recovered_peaks'] > 0).sum())}"
    )
    print(
        "total_recovered_peaks="
        f"{int(result['recovered_peaks'].sum())}"
    )
    print(
        f"output_csv={args.output_csv.resolve()}"
    )


if __name__ == "__main__":
    main()
