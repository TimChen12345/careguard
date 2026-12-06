"""Analyse the real chest-IMU recordings.

This script intentionally has no dependency on scikit-learn or PyTorch.  It
uses NumPy for a small MLP and a small random-forest implementation so that
the analysis can be reproduced in the bundled Codex Python runtime.

Outputs are written to ``Data/Real/IMU/model/analysis_results`` by default:

* model/analysis_results/split_manifest.csv
* window_dataset.csv
* classification_predictions.csv
* classification_metrics.json
* confusion_matrix_neural_network.csv
* confusion_matrix_random_forest.csv
* movement_metrics.csv
* analysis_summary.json

The model result is a pilot result: there are only 16 recording files.  The
split is therefore performed by complete recording file, never by individual
windows.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable

import numpy as np

from model.neural_network_model import NeuralNetworkClassifier
from model.random_forest_model import RandomForestClassifier as EnglishRandomForestClassifier


CLASS_NAMES = [
    "WALKING",
    "STANDING",
    "SITTING",
    "SIT_TO_STAND",
    "STAND_TO_SIT",
]
CLASS_TO_ID = {name: index for index, name in enumerate(CLASS_NAMES)}

RAW_CHANNELS = [
    "ax_g",
    "ay_g",
    "az_g",
    "a_mag_g",
    "gx_lsb",
    "gy_lsb",
    "gz_lsb",
    "g_mag_lsb",
]

SUPPORTED_RECORDING_PREFIXES = (
    "walking_normal_",
    "Standing10s_StandToSit2s_Sitting10s_SitToStand2s_Standing10s_",
    "Sitting10s_SitToStand2s_Standing10s_StandToSit2s_Sitting10s_",
)

EXPANDED_READY_PROTOCOL_GROUPS = {
    "walking_normal",
    "sitting_first_transition",
    "standing_first_transition",
    "quiet_standing",
    "straight_walk",
    "walk_10m",
}


@dataclass
class Recording:
    name: str
    path: Path
    sequence_type: str
    time_s: np.ndarray
    signal: np.ndarray
    a_mag_g: np.ndarray
    g_mag_lsb: np.ndarray
    sample_rate_hz: float
    duration_s: float


def finite_float(value: str | None, default: float = 0.0) -> float:
    try:
        parsed = float(value) if value is not None else default
        return parsed if math.isfinite(parsed) else default
    except (TypeError, ValueError):
        return default


def infer_sequence_type(filename: str) -> str:
    if filename.startswith(("walking_normal_", "StraightWalk_", "Walk_10m_")):
        return "walking"
    if filename.startswith("QuietStanding_60s_"):
        return "standing"
    if filename.startswith("Standing10s_"):
        return "standing_first"
    if filename.startswith("Sitting10s_"):
        return "sitting_first"
    raise ValueError(f"Unsupported real IMU filename: {filename}")


def is_supported_recording_filename(filename: str, expanded_ready: bool = False) -> bool:
    prefixes = SUPPORTED_RECORDING_PREFIXES
    if expanded_ready:
        prefixes += ("QuietStanding_60s_", "StraightWalk_", "Walk_10m_")
    return filename.startswith(prefixes)


def load_expanded_ready_manifest(manifest_path: Path) -> dict[str, str]:
    """Return approved filename-to-split assignments from the protocol manifest."""

    assignments: dict[str, str] = {}
    with manifest_path.open("r", encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            if row.get("annotation_status") != "READY":
                continue
            if row.get("protocol_group") not in EXPANDED_READY_PROTOCOL_GROUPS:
                continue
            split_name = row.get("proposed_split", "")
            if split_name not in {"train", "validation", "test"}:
                raise ValueError(
                    f"Invalid proposed_split for {row.get('filename')}: {split_name}"
                )
            filename = row.get("filename", "")
            if not filename:
                raise ValueError("Protocol manifest contains an empty filename")
            if filename in assignments:
                raise ValueError(f"Duplicate protocol manifest entry: {filename}")
            assignments[filename] = split_name
    if not assignments:
        raise ValueError(f"No expanded-ready recordings found in {manifest_path}")
    return assignments


def label_at(time_s: float, sequence_type: str) -> str:
    """Return the protocol label at a relative time in seconds.

    The compound filenames describe nominal 10 s stationary periods and 2 s
    transitions.  These boundaries are used as initial labels and are later
    checked against the signal by the analysis report.
    """

    if sequence_type == "walking":
        return "WALKING"

    if sequence_type == "standing":
        return "STANDING"

    if sequence_type == "standing_first":
        if time_s < 10.0:
            return "STANDING"
        if time_s < 12.0:
            return "STAND_TO_SIT"
        if time_s < 22.0:
            return "SITTING"
        if time_s < 24.0:
            return "SIT_TO_STAND"
        return "STANDING"

    if sequence_type == "sitting_first":
        if time_s < 10.0:
            return "SITTING"
        if time_s < 12.0:
            return "SIT_TO_STAND"
        if time_s < 22.0:
            return "STANDING"
        if time_s < 24.0:
            return "STAND_TO_SIT"
        return "SITTING"

    raise ValueError(f"Unsupported sequence type: {sequence_type}")


def transition_events(record: Recording) -> list[tuple[str, float, float]]:
    if record.sequence_type == "standing_first":
        events = [
            ("STAND_TO_SIT", 10.0, 12.0),
            ("SIT_TO_STAND", 22.0, 24.0),
        ]
    elif record.sequence_type == "sitting_first":
        events = [
            ("SIT_TO_STAND", 10.0, 12.0),
            ("STAND_TO_SIT", 22.0, 24.0),
        ]
    else:
        return []

    return [
        (label, start, min(end, record.duration_s + 1e-9))
        for label, start, end in events
        if start < record.duration_s
    ]


def read_recording(path: Path) -> Recording:
    rows: list[dict[str, str]] = []
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            rows.append(row)

    if not rows:
        raise ValueError(f"Empty IMU CSV: {path}")

    # counter_ms is the stable 20 ms clock in the real recordings.  The
    # elapsed_s field contains occasional irregular jumps and is not used for
    # timing metrics.
    counter_ms = np.asarray([finite_float(row.get("counter_ms")) for row in rows])
    order = np.argsort(counter_ms, kind="stable")
    counter_ms = counter_ms[order]

    keep = np.ones(len(counter_ms), dtype=bool)
    if len(counter_ms) > 1:
        keep[1:] = np.diff(counter_ms) > 0
    counter_ms = counter_ms[keep]

    signal_columns: list[np.ndarray] = []
    for column in RAW_CHANNELS:
        values = np.asarray(
            [finite_float(rows[index].get(column)) for index in order[keep]],
            dtype=float,
        )
        signal_columns.append(values)

    signal = np.column_stack(signal_columns)
    time_s = (counter_ms - counter_ms[0]) / 1000.0
    if len(time_s) > 1:
        positive_diffs = np.diff(time_s)
        positive_diffs = positive_diffs[positive_diffs > 0]
        sample_rate_hz = 1.0 / float(np.median(positive_diffs))
    else:
        sample_rate_hz = 50.0

    return Recording(
        name=path.name,
        path=path,
        sequence_type=infer_sequence_type(path.name),
        time_s=time_s,
        signal=signal,
        a_mag_g=signal[:, RAW_CHANNELS.index("a_mag_g")],
        g_mag_lsb=signal[:, RAW_CHANNELS.index("g_mag_lsb")],
        sample_rate_hz=sample_rate_hz,
        duration_s=float(time_s[-1]),
    )


def list_recordings(
    log_dir: Path,
    allowed_filenames: set[str] | None = None,
    expanded_ready: bool = False,
) -> list[Recording]:
    recordings: list[Recording] = []
    csv_paths = [path for path in sorted(log_dir.glob("*.csv")) if not path.name.startswith("._")]
    supported_paths = [
        path
        for path in csv_paths
        if (
            path.name in allowed_filenames
            if allowed_filenames is not None
            else is_supported_recording_filename(path.name, expanded_ready=expanded_ready)
        )
    ]
    ignored_count = len(csv_paths) - len(supported_paths)
    if ignored_count:
        print(
            f"Warning: ignoring {ignored_count} CSV files with unsupported recording protocols."
        )
    for path in supported_paths:
        recordings.append(read_recording(path))
    expected_count = len(allowed_filenames) if allowed_filenames is not None else 16
    if len(recordings) != expected_count:
        print(f"Warning: expected {expected_count} real recordings, found {len(recordings)}")
    return recordings


def feature_names() -> list[str]:
    statistics = [
        "mean",
        "std",
        "min",
        "max",
        "range",
        "rms",
        "mean_abs_diff",
        "diff_std",
        "q25",
        "q75",
    ]
    return [f"{channel}_{stat}" for channel in RAW_CHANNELS for stat in statistics]


def window_features(window: np.ndarray) -> np.ndarray:
    values: list[float] = []
    for column in range(window.shape[1]):
        series = window[:, column]
        diffs = np.diff(series)
        values.extend(
            [
                float(np.mean(series)),
                float(np.std(series)),
                float(np.min(series)),
                float(np.max(series)),
                float(np.ptp(series)),
                float(np.sqrt(np.mean(series * series))),
                float(np.mean(np.abs(diffs))) if len(diffs) else 0.0,
                float(np.std(diffs)) if len(diffs) else 0.0,
                float(np.percentile(series, 25)),
                float(np.percentile(series, 75)),
            ]
        )
    return np.asarray(values, dtype=float)


def make_window_dataset(
    recordings: list[Recording],
    window_seconds: float,
    stride_seconds: float,
) -> tuple[np.ndarray, np.ndarray, list[dict[str, Any]]]:
    all_features: list[np.ndarray] = []
    all_labels: list[int] = []
    metadata: list[dict[str, Any]] = []

    for record_index, record in enumerate(recordings):
        window_size = max(10, int(round(window_seconds * record.sample_rate_hz)))
        step_size = max(1, int(round(stride_seconds * record.sample_rate_hz)))
        sample_period_s = 1.0 / record.sample_rate_hz
        for start in range(0, len(record.time_s) - window_size + 1, step_size):
            end = start + window_size
            midpoint = float((record.time_s[start] + record.time_s[end - 1]) / 2.0)
            row_labels = [label_at(float(t), record.sequence_type) for t in record.time_s[start:end]]
            counts = {label: row_labels.count(label) for label in CLASS_NAMES}
            label = max(CLASS_NAMES, key=lambda name: counts[name])
            purity = counts[label] / len(row_labels)

            all_features.append(window_features(record.signal[start:end]))
            all_labels.append(CLASS_TO_ID[label])
            metadata.append(
                {
                    "recording_index": record_index,
                    "file": record.name,
                    "sequence_type": record.sequence_type,
                    "start_s": float(record.time_s[start]),
                    # Treat windows as half-open intervals.  The last sample is
                    # part of the window, so its coverage ends one sample
                    # period after that sample's timestamp.  This avoids a
                    # systematic 1 / sample_rate duration shortfall.
                    "end_s": float(record.time_s[end - 1] + sample_period_s),
                    "midpoint_s": midpoint,
                    "label": label,
                    "label_purity": float(purity),
                }
            )

    if not all_features:
        raise ValueError("No analysis windows were created")
    return np.vstack(all_features), np.asarray(all_labels, dtype=int), metadata


def split_recordings(
    recordings: list[Recording],
    manifest_assignments: dict[str, str] | None = None,
) -> dict[str, set[str]]:
    """Create a deterministic file-level split with all protocol types present."""

    if manifest_assignments is not None:
        split: dict[str, set[str]] = {"train": set(), "validation": set(), "test": set()}
        recording_names = {record.name for record in recordings}
        missing = recording_names - set(manifest_assignments)
        if missing:
            raise ValueError(f"Recordings missing manifest split assignments: {sorted(missing)}")
        for name in recording_names:
            split[manifest_assignments[name]].add(name)
        if any(not files for files in split.values()):
            raise ValueError("Every expanded-data split must contain at least one file")
        return split

    groups: dict[str, list[str]] = {"walking": [], "standing_first": [], "sitting_first": []}
    for record in recordings:
        groups[record.sequence_type].append(record.name)
    for names in groups.values():
        names.sort()

    split: dict[str, set[str]] = {"train": set(), "validation": set(), "test": set()}
    for sequence_type, names in groups.items():
        if len(names) < 4:
            raise ValueError(f"Need at least four files for {sequence_type}, found {len(names)}")
        if len(names) == 4:
            train_end, validation_end = 2, 3
        else:
            test_count = max(1, round(len(names) * 0.25))
            validation_count = max(1, round(len(names) * 0.25))
            train_end = len(names) - validation_count - test_count
            validation_end = len(names) - test_count
        split["train"].update(names[:train_end])
        split["validation"].update(names[train_end:validation_end])
        split["test"].update(names[validation_end:])

    # With 8 walking files this is 4/2/2.  With four files in each compound
    # protocol this is 2/1/1.  Every split therefore contains every protocol
    # type and no recording contributes windows to more than one split.
    return split


def write_csv(path: Path, rows: Iterable[dict[str, Any]], fieldnames: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def standardise_train(
    train_x: np.ndarray, validation_x: np.ndarray, test_x: np.ndarray
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    mean = np.mean(train_x, axis=0)
    scale = np.std(train_x, axis=0)
    scale[scale < 1e-8] = 1.0
    return (
        (train_x - mean) / scale,
        (validation_x - mean) / scale,
        (test_x - mean) / scale,
        mean,
        scale,
    )


def softmax(logits: np.ndarray) -> np.ndarray:
    shifted = logits - np.max(logits, axis=1, keepdims=True)
    exponent = np.exp(np.clip(shifted, -50.0, 50.0))
    return exponent / np.sum(exponent, axis=1, keepdims=True)


class MLPClassifier:
    def __init__(
        self,
        input_size: int,
        output_size: int,
        hidden_sizes: tuple[int, int] = (64, 32),
        seed: int = 42,
        learning_rate: float = 0.002,
        epochs: int = 450,
        batch_size: int = 32,
        l2: float = 1e-4,
    ) -> None:
        self.rng = np.random.default_rng(seed)
        self.learning_rate = learning_rate
        self.epochs = epochs
        self.batch_size = batch_size
        self.l2 = l2
        h1, h2 = hidden_sizes
        self.weights = [
            self.rng.normal(0, math.sqrt(2.0 / input_size), (input_size, h1)),
            self.rng.normal(0, math.sqrt(2.0 / h1), (h1, h2)),
            self.rng.normal(0, math.sqrt(2.0 / h2), (h2, output_size)),
        ]
        self.biases = [np.zeros(h1), np.zeros(h2), np.zeros(output_size)]

    def forward(self, x: np.ndarray) -> tuple[np.ndarray, dict[str, np.ndarray]]:
        z1 = x @ self.weights[0] + self.biases[0]
        a1 = np.maximum(z1, 0.0)
        z2 = a1 @ self.weights[1] + self.biases[1]
        a2 = np.maximum(z2, 0.0)
        logits = a2 @ self.weights[2] + self.biases[2]
        return logits, {"x": x, "z1": z1, "a1": a1, "z2": z2, "a2": a2}

    def loss(self, x: np.ndarray, y: np.ndarray) -> float:
        probabilities = softmax(self.forward(x)[0])
        data_loss = -float(np.mean(np.log(np.clip(probabilities[np.arange(len(y)), y], 1e-12, 1.0))))
        regularisation = self.l2 * sum(float(np.sum(weight * weight)) for weight in self.weights) / 2.0
        return data_loss + regularisation

    def predict_proba(self, x: np.ndarray) -> np.ndarray:
        return softmax(self.forward(x)[0])

    def fit(
        self,
        x: np.ndarray,
        y: np.ndarray,
        validation_x: np.ndarray,
        validation_y: np.ndarray,
    ) -> dict[str, Any]:
        best_validation_loss = float("inf")
        best_weights: list[np.ndarray] | None = None
        best_biases: list[np.ndarray] | None = None
        history: list[dict[str, float]] = []
        patience = 80
        stale_epochs = 0

        for epoch in range(self.epochs):
            order = self.rng.permutation(len(x))
            for start in range(0, len(x), self.batch_size):
                indices = order[start : start + self.batch_size]
                batch_x = x[indices]
                batch_y = y[indices]
                logits, cache = self.forward(batch_x)
                probabilities = softmax(logits)
                probabilities[np.arange(len(batch_y)), batch_y] -= 1.0
                probabilities /= len(batch_y)

                grad_w3 = cache["a2"].T @ probabilities + self.l2 * self.weights[2]
                grad_b3 = np.sum(probabilities, axis=0)
                grad_a2 = probabilities @ self.weights[2].T
                grad_z2 = grad_a2 * (cache["z2"] > 0)
                grad_w2 = cache["a1"].T @ grad_z2 + self.l2 * self.weights[1]
                grad_b2 = np.sum(grad_z2, axis=0)
                grad_a1 = grad_z2 @ self.weights[1].T
                grad_z1 = grad_a1 * (cache["z1"] > 0)
                grad_w1 = cache["x"].T @ grad_z1 + self.l2 * self.weights[0]
                grad_b1 = np.sum(grad_z1, axis=0)

                gradients_w = [grad_w1, grad_w2, grad_w3]
                gradients_b = [grad_b1, grad_b2, grad_b3]
                for index in range(3):
                    self.weights[index] -= self.learning_rate * gradients_w[index]
                    self.biases[index] -= self.learning_rate * gradients_b[index]

            train_loss = self.loss(x, y)
            validation_loss = self.loss(validation_x, validation_y)
            history.append({"epoch": float(epoch + 1), "train_loss": train_loss, "validation_loss": validation_loss})

            if validation_loss < best_validation_loss - 1e-6:
                best_validation_loss = validation_loss
                best_weights = [weight.copy() for weight in self.weights]
                best_biases = [bias.copy() for bias in self.biases]
                stale_epochs = 0
            else:
                stale_epochs += 1
                if stale_epochs >= patience:
                    break

        if best_weights is not None and best_biases is not None:
            self.weights = best_weights
            self.biases = best_biases
        return {"epochs_trained": len(history), "history_tail": history[-10:]}


class DecisionTree:
    def __init__(
        self,
        max_depth: int,
        min_samples_split: int,
        min_samples_leaf: int,
        max_features: int,
        seed: int,
    ) -> None:
        self.max_depth = max_depth
        self.min_samples_split = min_samples_split
        self.min_samples_leaf = min_samples_leaf
        self.max_features = max_features
        self.rng = np.random.default_rng(seed)
        self.root: dict[str, Any] | None = None
        self.class_count = len(CLASS_NAMES)

    @staticmethod
    def gini(labels: np.ndarray) -> float:
        if len(labels) == 0:
            return 0.0
        counts = np.bincount(labels, minlength=len(CLASS_NAMES)).astype(float)
        probabilities = counts / len(labels)
        return float(1.0 - np.sum(probabilities * probabilities))

    def leaf(self, labels: np.ndarray) -> dict[str, Any]:
        counts = np.bincount(labels, minlength=self.class_count).astype(float)
        probabilities = counts / max(1.0, float(np.sum(counts)))
        return {"leaf": True, "probabilities": probabilities}

    def best_split(self, x: np.ndarray, y: np.ndarray) -> tuple[int, float] | None:
        feature_count = x.shape[1]
        candidate_features = self.rng.choice(
            feature_count,
            size=min(self.max_features, feature_count),
            replace=False,
        )
        best_score = float("inf")
        best: tuple[int, float] | None = None

        for feature in candidate_features:
            values = x[:, feature]
            if np.allclose(values, values[0]):
                continue
            quantiles = np.linspace(0.1, 0.9, 9)
            thresholds = np.unique(np.quantile(values, quantiles))
            for threshold in thresholds:
                left = values <= threshold
                right = ~left
                if np.sum(left) < self.min_samples_leaf or np.sum(right) < self.min_samples_leaf:
                    continue
                score = (
                    len(y[left]) * self.gini(y[left])
                    + len(y[right]) * self.gini(y[right])
                ) / len(y)
                if score < best_score:
                    best_score = score
                    best = (int(feature), float(threshold))
        return best

    def build(self, x: np.ndarray, y: np.ndarray, depth: int) -> dict[str, Any]:
        if (
            depth >= self.max_depth
            or len(y) < self.min_samples_split
            or len(np.unique(y)) == 1
        ):
            return self.leaf(y)

        split = self.best_split(x, y)
        if split is None:
            return self.leaf(y)
        feature, threshold = split
        left_mask = x[:, feature] <= threshold
        right_mask = ~left_mask
        if np.sum(left_mask) < self.min_samples_leaf or np.sum(right_mask) < self.min_samples_leaf:
            return self.leaf(y)
        return {
            "leaf": False,
            "feature": feature,
            "threshold": threshold,
            "left": self.build(x[left_mask], y[left_mask], depth + 1),
            "right": self.build(x[right_mask], y[right_mask], depth + 1),
        }

    def fit(self, x: np.ndarray, y: np.ndarray) -> None:
        self.root = self.build(x, y, 0)

    def predict_one(self, row: np.ndarray, node: dict[str, Any] | None = None) -> np.ndarray:
        current = self.root if node is None else node
        if current is None:
            raise RuntimeError("Decision tree was not fitted")
        if current["leaf"]:
            return current["probabilities"]
        if row[current["feature"]] <= current["threshold"]:
            return self.predict_one(row, current["left"])
        return self.predict_one(row, current["right"])

    def predict_proba(self, x: np.ndarray) -> np.ndarray:
        return np.vstack([self.predict_one(row) for row in x])


class RandomForestClassifier:
    def __init__(
        self,
        n_trees: int = 60,
        max_depth: int = 10,
        min_samples_split: int = 4,
        min_samples_leaf: int = 2,
        seed: int = 42,
    ) -> None:
        self.n_trees = n_trees
        self.max_depth = max_depth
        self.min_samples_split = min_samples_split
        self.min_samples_leaf = min_samples_leaf
        self.seed = seed
        self.trees: list[DecisionTree] = []

    def fit(self, x: np.ndarray, y: np.ndarray) -> None:
        rng = np.random.default_rng(self.seed)
        self.trees = []
        max_features = max(1, int(math.sqrt(x.shape[1])))
        for tree_index in range(self.n_trees):
            sample_indices = rng.integers(0, len(x), size=len(x))
            tree = DecisionTree(
                max_depth=self.max_depth,
                min_samples_split=self.min_samples_split,
                min_samples_leaf=self.min_samples_leaf,
                max_features=max_features,
                seed=self.seed + tree_index + 1,
            )
            tree.fit(x[sample_indices], y[sample_indices])
            self.trees.append(tree)

    def predict_proba(self, x: np.ndarray) -> np.ndarray:
        if not self.trees:
            raise RuntimeError("Random forest was not fitted")
        probabilities = np.zeros((len(x), len(CLASS_NAMES)), dtype=float)
        for tree in self.trees:
            probabilities += tree.predict_proba(x)
        return probabilities / len(self.trees)


def model_predictions(probabilities: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    labels = np.argmax(probabilities, axis=1)
    confidence = np.max(probabilities, axis=1)
    return labels, confidence


def classification_metrics(y_true: np.ndarray, y_pred: np.ndarray) -> dict[str, Any]:
    matrix = np.zeros((len(CLASS_NAMES), len(CLASS_NAMES)), dtype=int)
    for actual, predicted in zip(y_true, y_pred):
        matrix[int(actual), int(predicted)] += 1

    per_class: dict[str, dict[str, float]] = {}
    precisions: list[float] = []
    recalls: list[float] = []
    f1s: list[float] = []
    for index, name in enumerate(CLASS_NAMES):
        true_positive = float(matrix[index, index])
        false_positive = float(np.sum(matrix[:, index]) - matrix[index, index])
        false_negative = float(np.sum(matrix[index, :]) - matrix[index, index])
        precision = true_positive / (true_positive + false_positive) if true_positive + false_positive else 0.0
        recall = true_positive / (true_positive + false_negative) if true_positive + false_negative else 0.0
        f1 = 2.0 * precision * recall / (precision + recall) if precision + recall else 0.0
        per_class[name] = {
            "support": int(np.sum(matrix[index, :])),
            "precision": precision,
            "recall": recall,
            "f1": f1,
        }
        precisions.append(precision)
        recalls.append(recall)
        f1s.append(f1)

    return {
        "n_samples": int(len(y_true)),
        "accuracy": float(np.mean(y_true == y_pred)) if len(y_true) else 0.0,
        "macro_precision": float(np.mean(precisions)),
        "macro_recall": float(np.mean(recalls)),
        "macro_f1": float(np.mean(f1s)),
        "per_class": per_class,
        "confusion_matrix": matrix.tolist(),
    }


def moving_average(values: np.ndarray, window: int) -> np.ndarray:
    if window <= 1 or len(values) <= 2:
        return values.copy()
    window = min(window, len(values))
    padding_left = window // 2
    padding_right = window - 1 - padding_left
    padded = np.pad(values, (padding_left, padding_right), mode="edge")
    cumulative = np.cumsum(np.insert(padded, 0, 0.0))
    return (cumulative[window:] - cumulative[:-window]) / window


def detect_gait_events(record: Recording) -> np.ndarray:
    """Detect a repeatable chest acceleration event for a stride-time proxy.

    A chest sensor does not directly observe heel strikes.  We therefore
    report this as an estimated stride-time proxy and keep the detector simple
    and auditable: detrend acceleration magnitude, find local maxima, and
    enforce a minimum event separation.
    """

    signal = record.a_mag_g.astype(float)
    baseline = moving_average(signal, max(5, int(round(record.sample_rate_hz))))
    dynamic = signal - baseline
    dynamic = moving_average(dynamic, 3)
    threshold = float(np.mean(dynamic) + 0.35 * np.std(dynamic))
    candidates = [
        index
        for index in range(1, len(dynamic) - 1)
        if dynamic[index] >= dynamic[index - 1]
        and dynamic[index] > dynamic[index + 1]
        and dynamic[index] > threshold
    ]

    minimum_gap = max(1, int(round(record.sample_rate_hz * 0.35)))
    selected: list[int] = []
    for index in sorted(candidates, key=lambda item: dynamic[item], reverse=True):
        if all(abs(index - existing) >= minimum_gap for existing in selected):
            selected.append(index)
    selected.sort()

    if len(selected) < 4:
        # A lower threshold is a fallback for very low-amplitude walking.
        threshold = float(np.percentile(dynamic, 65))
        selected = []
        for index in range(1, len(dynamic) - 1):
            if (
                dynamic[index] >= dynamic[index - 1]
                and dynamic[index] > dynamic[index + 1]
                and dynamic[index] > threshold
                and all(abs(index - existing) >= minimum_gap for existing in selected)
            ):
                selected.append(index)
    return np.asarray(selected, dtype=int)


def stride_metric(record: Recording) -> dict[str, Any]:
    events = detect_gait_events(record)
    event_times = record.time_s[events]
    # One detected event is treated as one step-like event; every second event
    # provides a stride-time proxy.  This avoids reporting step time as stride
    # time while remaining explicit about the chest-only limitation.
    stride_times = np.diff(event_times[::2]) if len(event_times) >= 4 else np.asarray([])
    if len(stride_times):
        mean = float(np.mean(stride_times))
        standard_deviation = float(np.std(stride_times, ddof=1)) if len(stride_times) > 1 else 0.0
        cv = 100.0 * standard_deviation / mean if mean > 0 else float("nan")
    else:
        mean = standard_deviation = cv = float("nan")
    return {
        "metric": "stride_variability",
        "source": "ground_truth_walking_file",
        "file": record.name,
        "sequence_type": record.sequence_type,
        "detected_events": int(len(events)),
        "stride_intervals": int(len(stride_times)),
        "stride_time_mean_s": mean,
        "stride_time_sd_s": standard_deviation,
        "stride_time_cv_pct": cv,
        "notes": "Chest-IMU stride-time proxy from acceleration-magnitude events; not validated heel-strike timing.",
    }


def transition_metric(record: Recording, label: str, start_s: float, end_s: float) -> dict[str, Any]:
    mask = (record.time_s >= start_s) & (record.time_s < end_s)
    if not np.any(mask):
        return {
            "metric": "transition_behavior",
            "source": "ground_truth_protocol_interval",
            "file": record.name,
            "direction": label,
            "start_s": start_s,
            "end_s": end_s,
            "sample_count": 0,
            "status": "missing_interval",
        }

    acceleration = record.a_mag_g[mask]
    gyroscope = record.g_mag_lsb[mask]
    dt = 1.0 / record.sample_rate_hz
    acceleration_dynamic = acceleration - np.median(acceleration)
    jerk = np.diff(acceleration) / dt if len(acceleration) > 1 else np.asarray([])
    return {
        "metric": "transition_behavior",
        "source": "ground_truth_protocol_interval",
        "file": record.name,
        "direction": label,
        "start_s": start_s,
        "end_s": end_s,
        "sample_count": int(np.sum(mask)),
        "duration_s": float(record.time_s[mask][-1] - record.time_s[mask][0]) if np.sum(mask) > 1 else 0.0,
        "acceleration_dynamic_rms_g": float(np.sqrt(np.mean(acceleration_dynamic**2))),
        "acceleration_dynamic_peak_g": float(np.max(np.abs(acceleration_dynamic))),
        "gyroscope_peak_lsb": float(np.max(np.abs(gyroscope))),
        "jerk_rms_g_per_s": float(np.sqrt(np.mean(jerk**2))) if len(jerk) else 0.0,
        "jerk_peak_g_per_s": float(np.max(np.abs(jerk))) if len(jerk) else 0.0,
        "status": "ok",
        "notes": "Gyroscope remains in raw LSB because sensor sensitivity metadata was not present in the CSV.",
    }


def window_row_votes(
    record: Recording,
    metadata: list[dict[str, Any]],
    predicted_labels: np.ndarray,
) -> np.ndarray:
    # A row may belong to several overlapping windows.  Assign each row to
    # the closest window midpoint instead of using an arbitrary tie-breaker
    # between overlapping windows.  This makes downstream coverage reflect
    # the model's actual window decisions at protocol boundaries.
    centers: list[float] = []
    labels: list[int] = []
    for item, predicted in zip(metadata, predicted_labels):
        if item["file"] != record.name:
            continue
        centers.append(float(item["midpoint_s"]))
        labels.append(int(predicted))
    row_predictions = np.full(len(record.time_s), -1, dtype=int)
    if not centers:
        return row_predictions

    order = np.argsort(np.asarray(centers))
    sorted_centers = np.asarray(centers)[order]
    sorted_labels = np.asarray(labels, dtype=int)[order]
    row_times = record.time_s
    nearest = np.searchsorted(sorted_centers, row_times, side="left")
    valid = (nearest > 0) & (nearest < len(sorted_centers))
    left = np.clip(nearest - 1, 0, len(sorted_centers) - 1)
    right = np.clip(nearest, 0, len(sorted_centers) - 1)
    choose_right = np.abs(row_times - sorted_centers[right]) < np.abs(row_times - sorted_centers[left])
    chosen = np.where(choose_right, right, left)
    row_predictions[valid] = sorted_labels[chosen[valid]]
    return row_predictions


def coverage(row_predictions: np.ndarray, record: Recording, label: str, start: float | None = None, end: float | None = None) -> float:
    mask = np.ones(len(record.time_s), dtype=bool)
    if start is not None:
        mask &= record.time_s >= start
    if end is not None:
        mask &= record.time_s < end
    mask &= row_predictions >= 0
    if not np.any(mask):
        return float("nan")
    return float(np.mean(row_predictions[mask] == CLASS_TO_ID[label]))


def save_model_metrics(
    output_dir: Path,
    validation_metrics: dict[str, Any],
    test_metrics: dict[str, Any],
    nn_training: dict[str, Any],
) -> None:
    payload = {
        "validation": validation_metrics,
        "test": test_metrics,
        "neural_network_training": nn_training,
    }
    (output_dir / "classification_metrics.json").write_text(
        json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8"
    )


def write_confusion_matrix(path: Path, matrix: list[list[int]]) -> None:
    rows = []
    for actual_index, name in enumerate(CLASS_NAMES):
        row: dict[str, Any] = {"actual_label": name}
        for predicted_index, predicted_name in enumerate(CLASS_NAMES):
            row[predicted_name] = matrix[actual_index][predicted_index]
        rows.append(row)
    write_csv(path, rows, ["actual_label", *CLASS_NAMES])


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--log-dir", type=Path, default=Path(__file__).resolve().parent / "imu_logs")
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path(__file__).resolve().parent / "model" / "analysis_results",
    )
    parser.add_argument(
        "--dataset-scope",
        choices=("original", "expanded_ready"),
        default="original",
        help="Use the original 16 files or manifest-approved expanded recordings",
    )
    parser.add_argument(
        "--protocol-manifest",
        type=Path,
        default=Path(__file__).resolve().parent / "protocol_manifest.csv",
    )
    parser.add_argument("--window-seconds", type=float, default=2.0)
    parser.add_argument("--stride-seconds", type=float, default=1.0)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--trees", type=int, default=60)
    parser.add_argument("--epochs", type=int, default=450)
    args = parser.parse_args()

    args.output_dir.mkdir(parents=True, exist_ok=True)
    manifest_assignments: dict[str, str] | None = None
    if args.dataset_scope == "expanded_ready":
        manifest_assignments = load_expanded_ready_manifest(args.protocol_manifest)
        recordings = list_recordings(
            args.log_dir,
            allowed_filenames=set(manifest_assignments),
            expanded_ready=True,
        )
    else:
        recordings = list_recordings(args.log_dir)
    split = split_recordings(recordings, manifest_assignments=manifest_assignments)
    split_by_file = {file: split_name for split_name, files in split.items() for file in files}

    recording_rows = [
        {
            "file": record.name,
            "sequence_type": record.sequence_type,
            "split": split_by_file[record.name],
            "sample_rate_hz": round(record.sample_rate_hz, 4),
            "duration_s": round(record.duration_s, 4),
            "samples": len(record.time_s),
        }
        for record in recordings
    ]
    write_csv(
        args.output_dir / "split_manifest.csv",
        recording_rows,
        ["file", "sequence_type", "split", "sample_rate_hz", "duration_s", "samples"],
    )

    x, y, metadata = make_window_dataset(recordings, args.window_seconds, args.stride_seconds)
    dataset_rows = []
    for row, item in zip(x, metadata):
        output = dict(item)
        output.update({name: float(value) for name, value in zip(feature_names(), row)})
        output["split"] = split_by_file[item["file"]]
        dataset_rows.append(output)
    write_csv(
        args.output_dir / "window_dataset.csv",
        dataset_rows,
        [
            "recording_index",
            "file",
            "sequence_type",
            "split",
            "start_s",
            "end_s",
            "midpoint_s",
            "label",
            "label_purity",
            *feature_names(),
        ],
    )

    train_indices = np.asarray([index for index, item in enumerate(metadata) if split_by_file[item["file"]] == "train"])
    validation_indices = np.asarray([index for index, item in enumerate(metadata) if split_by_file[item["file"]] == "validation"])
    test_indices = np.asarray([index for index, item in enumerate(metadata) if split_by_file[item["file"]] == "test"])
    x_train, x_validation, x_test, feature_mean, feature_scale = standardise_train(
        x[train_indices], x[validation_indices], x[test_indices]
    )
    y_train, y_validation, y_test = y[train_indices], y[validation_indices], y[test_indices]

    neural_network = NeuralNetworkClassifier(
        input_size=x_train.shape[1],
        output_size=len(CLASS_NAMES),
        seed=args.seed,
        epochs=args.epochs,
    )
    nn_training = neural_network.fit(x_train, y_train, x_validation, y_validation)
    nn_validation_probabilities = neural_network.predict_proba(x_validation)
    nn_test_probabilities = neural_network.predict_proba(x_test)

    random_forest = EnglishRandomForestClassifier(
        class_count=len(CLASS_NAMES),
        n_trees=args.trees,
        seed=args.seed,
    )
    random_forest.fit(x_train, y_train)
    rf_validation_probabilities = random_forest.predict_proba(x_validation)
    rf_test_probabilities = random_forest.predict_proba(x_test)

    nn_validation_labels, nn_validation_confidence = model_predictions(nn_validation_probabilities)
    nn_test_labels, nn_test_confidence = model_predictions(nn_test_probabilities)
    rf_validation_labels, rf_validation_confidence = model_predictions(rf_validation_probabilities)
    rf_test_labels, rf_test_confidence = model_predictions(rf_test_probabilities)

    validation_metrics = {
        "neural_network": classification_metrics(y_validation, nn_validation_labels),
        "random_forest": classification_metrics(y_validation, rf_validation_labels),
    }
    test_metrics = {
        "neural_network": classification_metrics(y_test, nn_test_labels),
        "random_forest": classification_metrics(y_test, rf_test_labels),
    }
    save_model_metrics(args.output_dir, validation_metrics, test_metrics, nn_training)
    write_confusion_matrix(
        args.output_dir / "confusion_matrix_neural_network.csv",
        test_metrics["neural_network"]["confusion_matrix"],
    )
    write_confusion_matrix(
        args.output_dir / "confusion_matrix_random_forest.csv",
        test_metrics["random_forest"]["confusion_matrix"],
    )

    prediction_by_index: dict[int, dict[str, Any]] = {}
    for local_index, global_index in enumerate(validation_indices):
        prediction_by_index[int(global_index)] = {
            "nn_label": int(nn_validation_labels[local_index]),
            "nn_confidence": float(nn_validation_confidence[local_index]),
            "rf_label": int(rf_validation_labels[local_index]),
            "rf_confidence": float(rf_validation_confidence[local_index]),
        }
    for local_index, global_index in enumerate(test_indices):
        prediction_by_index[int(global_index)] = {
            "nn_label": int(nn_test_labels[local_index]),
            "nn_confidence": float(nn_test_confidence[local_index]),
            "rf_label": int(rf_test_labels[local_index]),
            "rf_confidence": float(rf_test_confidence[local_index]),
        }

    prediction_rows = []
    for index, item in enumerate(metadata):
        if index not in prediction_by_index:
            continue
        prediction = prediction_by_index[index]
        prediction_rows.append(
            {
                "recording_index": item["recording_index"],
                "file": item["file"],
                "sequence_type": item["sequence_type"],
                "split": split_by_file[item["file"]],
                "start_s": item["start_s"],
                "end_s": item["end_s"],
                "midpoint_s": item["midpoint_s"],
                "true_label": item["label"],
                "label_purity": item["label_purity"],
                "neural_network_label": CLASS_NAMES[prediction["nn_label"]],
                "neural_network_confidence": prediction["nn_confidence"],
                "random_forest_label": CLASS_NAMES[prediction["rf_label"]],
                "random_forest_confidence": prediction["rf_confidence"],
            }
        )
    write_csv(
        args.output_dir / "classification_predictions.csv",
        prediction_rows,
        [
            "recording_index",
            "file",
            "sequence_type",
            "split",
            "start_s",
            "end_s",
            "midpoint_s",
            "true_label",
            "label_purity",
            "neural_network_label",
            "neural_network_confidence",
            "random_forest_label",
            "random_forest_confidence",
        ],
    )

    # Downstream movement metrics are intentionally calculated only on test
    # recordings.  The protocol intervals are the reference labels; model
    # coverage is reported beside them so a poor classifier cannot silently be
    # mistaken for a poor movement metric.
    test_recordings = [record for record in recordings if split_by_file[record.name] == "test"]
    test_metadata = [metadata[index] for index in test_indices]
    test_nn_labels = nn_test_labels
    test_rf_labels = rf_test_labels
    movement_rows: list[dict[str, Any]] = []

    for record in test_recordings:
        if record.sequence_type == "walking":
            metric = stride_metric(record)
            nn_row_predictions = window_row_votes(record, test_metadata, test_nn_labels)
            rf_row_predictions = window_row_votes(record, test_metadata, test_rf_labels)
            metric["neural_network_walking_coverage"] = coverage(nn_row_predictions, record, "WALKING")
            metric["random_forest_walking_coverage"] = coverage(rf_row_predictions, record, "WALKING")
            movement_rows.append(metric)
        else:
            nn_row_predictions = window_row_votes(record, test_metadata, test_nn_labels)
            rf_row_predictions = window_row_votes(record, test_metadata, test_rf_labels)
            for label, start, end in transition_events(record):
                metric = transition_metric(record, label, start, end)
                metric["neural_network_transition_coverage"] = coverage(nn_row_predictions, record, label, start, end)
                metric["random_forest_transition_coverage"] = coverage(rf_row_predictions, record, label, start, end)
                movement_rows.append(metric)

    movement_fields = sorted({key for row in movement_rows for key in row})
    write_csv(args.output_dir / "movement_metrics.csv", movement_rows, movement_fields)

    summary = {
        "dataset_scope": args.dataset_scope,
        "protocol_manifest": str(args.protocol_manifest) if args.dataset_scope == "expanded_ready" else None,
        "recordings": len(recordings),
        "windows": len(metadata),
        "window_seconds": args.window_seconds,
        "window_stride_seconds": args.stride_seconds,
        "class_names": CLASS_NAMES,
        "feature_count": int(x.shape[1]),
        "sample_rate_hz_by_file": {
            record.name: round(record.sample_rate_hz, 4) for record in recordings
        },
        "split_counts": {name: len(files) for name, files in split.items()},
        "validation_metrics": validation_metrics,
        "test_metrics": test_metrics,
        "movement_metrics_file": "movement_metrics.csv",
        "limitations": [
            "Results are exploratory and splits are recording-level because participant identities are unavailable.",
            "Stride variability is a chest-IMU stride-time proxy, not validated heel-strike timing.",
            "Gyroscope values remain raw LSB because sensor sensitivity metadata was not in the CSV.",
            "Protocol boundaries are nominal filename-derived labels and should be visually checked before publication.",
        ],
    }
    (args.output_dir / "analysis_summary.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    print(json.dumps({"output_dir": str(args.output_dir), "summary": summary}, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
