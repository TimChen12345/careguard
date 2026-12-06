import numpy as np


def calculate_window(time_s, acceleration_g, *, start_s, known_standing, low_threshold_g, high_threshold_g, sample_hz=50.0, window_s=10.0):
    thresholds = [low_threshold_g, high_threshold_g]

    if (not np.isfinite(thresholds).all() or not 0 < low_threshold_g < high_threshold_g):

        raise ValueError("Thresholds must satisfy 0 < low < high")

    if not np.isfinite([sample_hz, window_s, start_s]).all():
        raise ValueError("Timing parameters must be finite")
    
    if sample_hz <= 0 or window_s <= 0:
        raise ValueError("Sampling rate and window length must be positive")

    result = {
        "window_start_s": float(start_s),
        "window_end_s": float(start_s + window_s),
        "status": "unavailable",
        "reason": None,
        "rms_g": None,
        "level": None,
        "samples": 0,
    }

    if known_standing is not True:
        result["status"] = "not_assessed"
        result["reason"] = "standing_not_confirmed"
        return result

    time = np.asarray(time_s, dtype=float)
    acc = np.asarray(acceleration_g, dtype=float)

    if time.ndim != 1 or acc.shape != (len(time), 3):
        raise ValueError("Expected timestamps (N,) and acceleration (N, 3)")

    if not np.isfinite(time).all() or not np.isfinite(acc).all():
        result["reason"] = "non_finite_data"
        return result

    if np.any(np.diff(time) <= 0):
        result["reason"] = "invalid_timestamp_order"
        return result

    end_s = start_s + window_s
    selected = (time >= start_s) & (time < end_s)
    time = time[selected]
    acc = acc[selected]
    result["samples"] = len(time)

    interval = 1.0 / sample_hz

    if len(time) < 2:
        
        result["reason"] = "insufficient_samples"
        return result

    if (time[0] > start_s + 1.5 * interval or time[-1] < end_s - 1.5 * interval):

        result["reason"] = "incomplete_window"
        return result

    if len(time) < int(np.ceil(window_s * sample_hz * 0.95)):
        result["reason"] = "insufficient_samples"
        return result

    gaps = np.diff(time)
    if np.max(gaps) > 2.5 * interval:
        result["reason"] = "timestamp_gap"
        return result

    measured_hz = 1.0 / np.median(gaps)
    if not 0.95 * sample_hz <= measured_hz <= 1.05 * sample_hz:
        result["reason"] = "unexpected_sampling_rate"
        return result

    centered = acc - acc.mean(axis=0)
    rms = float(np.sqrt(np.mean(np.sum(centered ** 2, axis=1))))

    if rms < low_threshold_g:
        level = "LOW"
    elif rms < high_threshold_g:
        level = "MEDIUM"
    else:
        level = "HIGH"

    result.update(status="valid", reason=None, rms_g=rms, level=level)
    
    return result