"""Train and evaluate a small dependency-free neural network.

The model is a one-hidden-layer MLP trained with batch gradient descent. It
uses the exact Stage 3 trial-level dataset and LOOCV manifest used by the
Decision Tree, while fitting feature scaling separately inside every fold.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import random
from pathlib import Path
from typing import Any


LABELS = ["stable", "unstable"]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--dataset",
        type=Path,
        default=Path("stage3_dataset/model_dataset.csv"),
    )
    parser.add_argument(
        "--splits",
        type=Path,
        default=Path("stage3_dataset/split_manifest.csv"),
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("stage5_neural_network"),
    )
    parser.add_argument("--hidden-size", type=int, default=8)
    parser.add_argument("--epochs", type=int, default=1200)
    parser.add_argument("--learning-rate", type=float, default=0.03)
    parser.add_argument("--l2", type=float, default=0.001)
    parser.add_argument("--seed", type=int, default=42)
    return parser.parse_args()


def resolve_from_script(path: Path) -> Path:
    if path.is_absolute():
        return path
    return Path(__file__).resolve().parent / path


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def write_csv(path: Path, fieldnames: list[str], rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def sigmoid(value: float) -> float:
    if value >= 0:
        exponent = math.exp(-value)
        return 1.0 / (1.0 + exponent)
    exponent = math.exp(value)
    return exponent / (1.0 + exponent)


def fit_scaler(rows: list[list[float]]) -> tuple[list[float], list[float]]:
    feature_count = len(rows[0])
    means = [sum(row[index] for row in rows) / len(rows) for index in range(feature_count)]
    scales = []
    for index, mean in enumerate(means):
        variance = sum((row[index] - mean) ** 2 for row in rows) / len(rows)
        scales.append(math.sqrt(variance) or 1.0)
    return means, scales


def transform(rows: list[list[float]], means: list[float], scales: list[float]) -> list[list[float]]:
    return [
        [(value - mean) / scale for value, mean, scale in zip(row, means, scales)]
        for row in rows
    ]


def initialise(input_size: int, hidden_size: int, rng: random.Random) -> dict[str, Any]:
    limit_in = math.sqrt(6.0 / (input_size + hidden_size))
    limit_out = math.sqrt(6.0 / (hidden_size + 1))
    return {
        "w1": [
            [rng.uniform(-limit_in, limit_in) for _ in range(input_size)]
            for _ in range(hidden_size)
        ],
        "b1": [0.0 for _ in range(hidden_size)],
        "w2": [rng.uniform(-limit_out, limit_out) for _ in range(hidden_size)],
        "b2": 0.0,
    }


def forward(model: dict[str, Any], row: list[float]) -> tuple[list[float], float]:
    hidden = [
        math.tanh(
            sum(weight * value for weight, value in zip(weights, row)) + bias
        )
        for weights, bias in zip(model["w1"], model["b1"])
    ]
    output_logit = sum(weight * value for weight, value in zip(model["w2"], hidden)) + model["b2"]
    return hidden, sigmoid(output_logit)


def train(
    rows: list[list[float]],
    labels: list[int],
    hidden_size: int,
    epochs: int,
    learning_rate: float,
    l2: float,
    seed: int,
) -> tuple[dict[str, Any], list[dict[str, float]]]:
    model = initialise(len(rows[0]), hidden_size, random.Random(seed))
    history: list[dict[str, float]] = []
    sample_count = len(rows)
    for epoch in range(1, epochs + 1):
        gradients = {
            "w1": [[0.0 for _ in row] for row in model["w1"]],
            "b1": [0.0 for _ in model["b1"]],
            "w2": [0.0 for _ in model["w2"]],
            "b2": 0.0,
        }
        loss = 0.0
        for row, target in zip(rows, labels):
            hidden, probability = forward(model, row)
            clipped = min(max(probability, 1e-12), 1.0 - 1e-12)
            loss -= target * math.log(clipped) + (1 - target) * math.log(1 - clipped)
            output_error = probability - target
            gradients["b2"] += output_error
            for hidden_index, hidden_value in enumerate(hidden):
                gradients["w2"][hidden_index] += output_error * hidden_value
                hidden_error = (
                    output_error
                    * model["w2"][hidden_index]
                    * (1.0 - hidden_value * hidden_value)
                )
                gradients["b1"][hidden_index] += hidden_error
                for feature_index, feature_value in enumerate(row):
                    gradients["w1"][hidden_index][feature_index] += (
                        hidden_error * feature_value
                    )

        for hidden_index, weights in enumerate(model["w1"]):
            for feature_index, weight in enumerate(weights):
                gradients["w1"][hidden_index][feature_index] = (
                    gradients["w1"][hidden_index][feature_index] / sample_count
                    + l2 * weight
                )
                model["w1"][hidden_index][feature_index] -= (
                    learning_rate * gradients["w1"][hidden_index][feature_index]
                )
            gradients["b1"][hidden_index] /= sample_count
            model["b1"][hidden_index] -= learning_rate * gradients["b1"][hidden_index]
        for hidden_index, weight in enumerate(model["w2"]):
            gradients["w2"][hidden_index] = (
                gradients["w2"][hidden_index] / sample_count + l2 * weight
            )
            model["w2"][hidden_index] -= learning_rate * gradients["w2"][hidden_index]
        gradients["b2"] /= sample_count
        model["b2"] -= learning_rate * gradients["b2"]

        if epoch == 1 or epoch % 100 == 0 or epoch == epochs:
            regularisation = 0.5 * l2 * (
                sum(weight * weight for row_weights in model["w1"] for weight in row_weights)
                + sum(weight * weight for weight in model["w2"])
            )
            history.append({
                "epoch": epoch,
                "loss": loss / sample_count + regularisation,
            })
    return model, history


def predict(model: dict[str, Any], row: list[float]) -> tuple[str, float]:
    _, probability = forward(model, row)
    return ("unstable" if probability >= 0.5 else "stable"), probability


def classification_metrics(
    true_labels: list[str], predicted_labels: list[str]
) -> dict[str, Any]:
    pairs = list(zip(true_labels, predicted_labels))
    correct = sum(true == predicted for true, predicted in pairs)
    accuracy = correct / len(pairs) if pairs else 0.0
    confusion = {
        true_label: {
            predicted_label: sum(
                true == true_label and predicted == predicted_label
                for true, predicted in pairs
            )
            for predicted_label in LABELS
        }
        for true_label in LABELS
    }
    per_class: dict[str, dict[str, float]] = {}
    for label in LABELS:
        tp = confusion[label][label]
        fp = sum(confusion[other][label] for other in LABELS if other != label)
        fn = sum(confusion[label][other] for other in LABELS if other != label)
        precision = tp / (tp + fp) if tp + fp else 0.0
        recall = tp / (tp + fn) if tp + fn else 0.0
        f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
        per_class[label] = {
            "precision": precision,
            "recall": recall,
            "f1": f1,
            "support": sum(confusion[label].values()),
        }
    macro_f1 = sum(values["f1"] for values in per_class.values()) / len(LABELS)
    return {
        "sample_count": len(pairs),
        "correct": correct,
        "accuracy": accuracy,
        "macro_f1": macro_f1,
        "per_class": per_class,
        "confusion_matrix": confusion,
    }


def main() -> None:
    args = parse_args()
    dataset_path = resolve_from_script(args.dataset)
    splits_path = resolve_from_script(args.splits)
    output_dir = resolve_from_script(args.output_dir)
    dataset_rows = read_csv(dataset_path)
    split_rows = read_csv(splits_path)
    if not dataset_rows:
        raise ValueError("The model dataset is empty")

    feature_names = [name for name in dataset_rows[0] if name not in {"trial_id", "label"}]
    dataset_by_id = {
        row["trial_id"]: {
            "label": row["label"],
            "features": [float(row[name]) for name in feature_names],
        }
        for row in dataset_rows
    }
    fold_ids = sorted({row["fold_id"] for row in split_rows})
    output_dir.mkdir(parents=True, exist_ok=True)
    fold_dir = output_dir / "fold_models"
    fold_dir.mkdir(parents=True, exist_ok=True)

    prediction_rows: list[dict[str, Any]] = []
    fold_reports: list[dict[str, Any]] = []
    for fold_number, fold_id in enumerate(fold_ids, start=1):
        fold_entries = [row for row in split_rows if row["fold_id"] == fold_id]
        train_ids = [row["trial_id"] for row in fold_entries if row["split"] == "train"]
        test_ids = [row["trial_id"] for row in fold_entries if row["split"] == "test"]
        train_x_raw = [dataset_by_id[trial_id]["features"] for trial_id in train_ids]
        train_y = [LABELS.index(dataset_by_id[trial_id]["label"]) for trial_id in train_ids]
        means, scales = fit_scaler(train_x_raw)
        train_x = transform(train_x_raw, means, scales)
        model, history = train(
            train_x,
            train_y,
            args.hidden_size,
            args.epochs,
            args.learning_rate,
            args.l2,
            args.seed + fold_number,
        )
        fold_model = {
            "model_type": "one_hidden_layer_mlp",
            "fold_id": fold_id,
            "feature_names": feature_names,
            "classes": LABELS,
            "hidden_size": args.hidden_size,
            "epochs": args.epochs,
            "learning_rate": args.learning_rate,
            "l2": args.l2,
            "seed": args.seed + fold_number,
            "scaler": {"means": means, "scales": scales},
            "trained_on_trial_ids": train_ids,
            "test_trial_ids": test_ids,
            "network": model,
            "training_history": history,
        }
        (fold_dir / f"{fold_id}.json").write_text(
            json.dumps(fold_model, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )

        fold_true: list[str] = []
        fold_predicted: list[str] = []
        for trial_id in test_ids:
            raw_features = dataset_by_id[trial_id]["features"]
            scaled_features = transform([raw_features], means, scales)[0]
            true_label = dataset_by_id[trial_id]["label"]
            predicted_label, probability = predict(model, scaled_features)
            fold_true.append(true_label)
            fold_predicted.append(predicted_label)
            prediction_rows.append(
                {
                    "fold_id": fold_id,
                    "trial_id": trial_id,
                    "true_label": true_label,
                    "predicted_label": predicted_label,
                    "unstable_probability": probability,
                    "correct": true_label == predicted_label,
                }
            )
        fold_reports.append(
            {
                "fold_id": fold_id,
                "test_trial_ids": test_ids,
                "metrics": classification_metrics(fold_true, fold_predicted),
            }
        )

    true_labels = [row["true_label"] for row in prediction_rows]
    predicted_labels = [row["predicted_label"] for row in prediction_rows]
    aggregate_metrics = classification_metrics(true_labels, predicted_labels)

    all_x_raw = [row["features"] for row in dataset_by_id.values()]
    all_y = [LABELS.index(row["label"]) for row in dataset_by_id.values()]
    final_means, final_scales = fit_scaler(all_x_raw)
    final_model_network, final_history = train(
        transform(all_x_raw, final_means, final_scales),
        all_y,
        args.hidden_size,
        args.epochs,
        args.learning_rate,
        args.l2,
        args.seed,
    )
    final_model = {
        "model_type": "one_hidden_layer_mlp",
        "purpose": "deployment_candidate_after_LOOCV",
        "feature_names": feature_names,
        "classes": LABELS,
        "hidden_size": args.hidden_size,
        "epochs": args.epochs,
        "learning_rate": args.learning_rate,
        "l2": args.l2,
        "seed": args.seed,
        "scaler": {"means": final_means, "scales": final_scales},
        "trained_on_trial_ids": list(dataset_by_id),
        "network": final_model_network,
        "training_history": final_history,
    }
    (output_dir / "final_model.json").write_text(
        json.dumps(final_model, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    write_csv(
        output_dir / "loocv_predictions.csv",
        [
            "fold_id",
            "trial_id",
            "true_label",
            "predicted_label",
            "unstable_probability",
            "correct",
        ],
        prediction_rows,
    )
    report = {
        "stage": 5,
        "model_type": "one_hidden_layer_mlp",
        "dataset": str(dataset_path),
        "split_manifest": str(splits_path),
        "training_started": True,
        "training_dependency": "python_standard_library",
        "hyperparameters": {
            "hidden_size": args.hidden_size,
            "epochs": args.epochs,
            "learning_rate": args.learning_rate,
            "l2": args.l2,
            "seed": args.seed,
        },
        "feature_names": feature_names,
        "scaling": "per-fold training mean and standard deviation",
        "fold_count": len(fold_ids),
        "fold_reports": fold_reports,
        "aggregate_loocv_metrics": aggregate_metrics,
        "warning": (
            "Only six complete turning trials are available. Metrics are pilot "
            "LOOCV results and should not be treated as final generalisation "
            "performance."
        ),
        "artifacts": {
            "final_model": str(output_dir / "final_model.json"),
            "fold_models": str(fold_dir),
            "predictions": str(output_dir / "loocv_predictions.csv"),
        },
    }
    (output_dir / "metrics.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    print(json.dumps({
        "folds": len(fold_ids),
        "test_trials": len(prediction_rows),
        "accuracy": aggregate_metrics["accuracy"],
        "macro_f1": aggregate_metrics["macro_f1"],
        "output_dir": str(output_dir),
    }, indent=2))


if __name__ == "__main__":
    main()
