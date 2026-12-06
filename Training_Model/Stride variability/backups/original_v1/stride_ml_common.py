"""Frozen, recording-level features and estimators for the synthetic stride pilot."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.base import BaseEstimator, ClassifierMixin
from sklearn.dummy import DummyClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, balanced_accuracy_score, confusion_matrix, precision_recall_fscore_support
from sklearn.neural_network import MLPClassifier
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.tree import DecisionTreeClassifier

from stride_variability import detect_steps, calculate_stride_metrics

BASE = Path(__file__).resolve().parent
ROOT = BASE.parents[1]
DATA_ROOT = ROOT / "Data/Simulation/imu_data/opensim_moco/30day"
CLASSES = ["low_variability", "high_variability"]
FEATURES = [
    "mean_step_time_s", "step_time_std_s", "step_time_cv_percent",
    "mean_stride_time_s", "stride_time_std_s", "stride_time_cv_percent",
    "acc_autocorrelation_peak", "acc_dominant_band_fraction",
]
SEED = 42
MODEL_ORDER = ["dummy", "stride_cv_threshold", "logistic_regression", "decision_tree", "neural_network"]
GRIDS = {
    "dummy": [{}], "stride_cv_threshold": [{}],
    "logistic_regression": [{"C": c} for c in (0.1, 1.0, 10.0)],
    "decision_tree": [{"max_depth": d} for d in (1, 2, 3)],
    "neural_network": [{"alpha": a} for a in (0.01, 0.1, 1.0)],
}


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def save_json(path: Path, value) -> None:
    path.write_text(json.dumps(value, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def split_for_day(day: int) -> str:
    if not 1 <= day <= 30:
        raise ValueError("Expected a day in 1..30")
    return "train" if day <= 18 else "validation" if day <= 24 else "test"


def extract_features(path: Path) -> dict:
    """One row per complete 20 s recording; no labels or metadata are inputs.

    Peak timing uses the existing detector, unchanged. Spectral/autocorrelation
    features use the same 3..19 s steady interval and acceleration magnitude.
    These are signal proxies, not verified foot-contact timings.
    """
    frame = pd.read_csv(path)
    required = ["counter_ms", "ax_g", "ay_g", "az_g", "a_mag_g", "gx_lsb", "gy_lsb", "gz_lsb"]
    if not set(required).issubset(frame.columns):
        raise ValueError(f"{path.name}: missing sensor columns")
    if len(frame) != 1001:
        raise ValueError(f"{path.name}: expected complete 20 s, 50 Hz recording without gaps")
    values = frame[required].to_numpy(dtype=float)
    if not np.isfinite(values).all():
        raise ValueError(f"{path.name}: non-finite sensor values")
    times = (values[:, 0] - values[0, 0]) / 1000
    if len(times) != 1001 or not np.allclose(np.diff(times), .02, atol=1e-6, rtol=0):
        raise ValueError(f"{path.name}: expected complete 20 s, 50 Hz recording without gaps")
    signal = frame.a_mag_g.to_numpy(dtype=float)
    if not np.allclose(signal, np.linalg.norm(values[:, 1:4], axis=1), atol=2e-7, rtol=0):
        raise ValueError(f"{path.name}: acceleration magnitude disagrees with axes")
    detection = detect_steps(signal, times)
    metrics = calculate_stride_metrics(path.name, times, detection)
    if metrics.quality != "OK":
        raise ValueError(f"{path.name}: insufficient detected strides")
    peaks = detection.final_peaks
    peaks = peaks[(times[peaks] >= 3) & (times[peaks] <= 19)]
    intervals = np.diff(times[peaks])
    centred = signal[(times >= 3) & (times < 19)].copy()
    centred -= centred.mean()
    energy = float(centred @ centred)
    if energy <= 1e-12:
        raise ValueError(f"{path.name}: constant acceleration signal")
    autocorrelation = np.correlate(centred, centred, mode="full")[len(centred) - 1:] / energy
    # Fixed plausible rhythm band; never selected from validation/test scores.
    spectrum = np.abs(np.fft.rfft(centred * np.hanning(len(centred)))) ** 2
    frequencies = np.fft.rfftfreq(len(centred), d=.02)
    band = (frequencies >= .5) & (frequencies <= 3)
    dominant = frequencies[np.flatnonzero(band)[np.argmax(spectrum[band])]]
    denominator = float(spectrum[(frequencies >= .1) & (frequencies <= 10)].sum())
    if denominator <= 1e-12:
        raise ValueError(f"{path.name}: no usable spectral energy")
    feature_values = [
        metrics.mean_step_time_s, float(intervals.std()),
        float(100 * intervals.std() / intervals.mean()),
        metrics.mean_stride_time_s, metrics.stride_time_std_s, metrics.stride_time_cv_percent,
        float(autocorrelation[17:101].max()),
        float(spectrum[np.abs(frequencies - dominant) <= .15].sum() / denominator),
    ]
    if not np.isfinite(feature_values).all():
        raise ValueError(f"{path.name}: invalid features")
    return dict(zip(FEATURES, feature_values)) | {
        "quality": metrics.quality, "valid_stride_count": metrics.valid_stride_count,
        "detected_peaks": metrics.total_detected_peaks,
    }


class StrideCVThreshold(ClassifierMixin, BaseEstimator):
    """Choose high iff CV > threshold; fit threshold on training rows only."""
    def fit(self, X, y):
        self.classes_ = np.array([0, 1])
        self.n_features_in_ = X.shape[1]
        values = np.unique(X[:, FEATURES.index("stride_time_cv_percent")])
        candidates = [np.nextafter(values[0], -np.inf), *list((values[:-1] + values[1:]) / 2), values[-1]]
        scores = [balanced_accuracy_score(y, X[:, 5] > t) for t in candidates]
        self.threshold_ = float(candidates[int(np.argmax(scores))])
        return self

    def predict(self, X):
        return (X[:, 5] > self.threshold_).astype(int)

    def predict_proba(self, X):
        high = self.predict(X)
        return np.column_stack([1 - high, high]).astype(float)


def make_model(name: str, parameters: dict):
    if name == "dummy":
        return DummyClassifier(strategy="most_frequent")
    if name == "stride_cv_threshold":
        return StrideCVThreshold()
    if name == "decision_tree":
        return DecisionTreeClassifier(random_state=SEED, min_samples_leaf=2, **parameters)
    if name == "logistic_regression":
        estimator = LogisticRegression(random_state=SEED, max_iter=2000, **parameters)
    elif name == "neural_network":
        estimator = MLPClassifier(hidden_layer_sizes=(8,), activation="tanh", solver="lbfgs",
                                  max_iter=2000, max_fun=25000, random_state=SEED, **parameters)
    else:
        raise ValueError(name)
    return make_pipeline(StandardScaler(), estimator)


def matrices(frame):
    return frame[FEATURES].to_numpy(dtype=float), np.array([CLASSES.index(v) for v in frame.label])


def classification_metrics(y, predicted):
    precision, recall, f1, support = precision_recall_fscore_support(y, predicted, labels=[0, 1], zero_division=0)
    matrix = confusion_matrix(y, predicted, labels=[0, 1])
    return {
        "sample_count": len(y), "correct": int(np.sum(y == predicted)),
        "accuracy": float(accuracy_score(y, predicted)),
        "balanced_accuracy": float(balanced_accuracy_score(y, predicted)),
        "macro_precision": float(precision.mean()), "macro_recall": float(recall.mean()),
        "macro_f1": float(f1.mean()),
        "per_class": {label: {"precision": float(precision[i]), "recall": float(recall[i]),
                              "f1": float(f1[i]), "support": int(support[i])} for i, label in enumerate(CLASSES)},
        "confusion_matrix": {label: dict(zip(CLASSES, map(int, matrix[i]))) for i, label in enumerate(CLASSES)},
    }
