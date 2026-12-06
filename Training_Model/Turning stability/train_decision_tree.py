"""Train and evaluate a small, dependency-free CART-style decision tree.

The script uses the Stage 3 trial-level dataset and its leave-one-trial-out
manifest. It saves one model checkpoint per fold, aggregate predictions and
metrics, and a final model trained on all six turning trials.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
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
        default=Path("stage4_decision_tree"),
    )
    parser.add_argument("--max-depth", type=int, default=3)
    parser.add_argument("--min-samples-leaf", type=int, default=1)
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


def gini(labels: list[int]) -> float:
    if not labels:
        return 0.0
    counts = [labels.count(label) for label in (0, 1)]
    total = len(labels)
    return 1.0 - sum((count / total) ** 2 for count in counts)


def majority_label(labels: list[int]) -> int:
    # Stable wins deterministic ties.
    return 1 if labels.count(1) > labels.count(0) else 0


def candidate_thresholds(values: list[float]) -> list[float]:
    unique = sorted(set(values))
    return [
        (left + right) / 2.0
        for left, right in zip(unique, unique[1:])
        if not math.isclose(left, right)
    ]


def split_indices(
    rows: list[list[float]],
    feature_index: int,
    threshold: float,
) -> tuple[list[int], list[int]]:
    left = [index for index, row in enumerate(rows) if row[feature_index] <= threshold]
    right = [index for index, row in enumerate(rows) if row[feature_index] > threshold]
    return left, right


def best_split(
    rows: list[list[float]],
    labels: list[int],
    min_samples_leaf: int,
) -> tuple[int, float, list[int], list[int]] | None:
    best: tuple[float, int, float, list[int], list[int]] | None = None
    parent_size = len(labels)
    for feature_index in range(len(rows[0])):
        for threshold in candidate_thresholds(
            [row[feature_index] for row in rows]
        ):
            left, right = split_indices(rows, feature_index, threshold)
            if len(left) < min_samples_leaf or len(right) < min_samples_leaf:
                continue
            left_gini = gini([labels[index] for index in left])
            right_gini = gini([labels[index] for index in right])
            score = (
                len(left) * left_gini + len(right) * right_gini
            ) / parent_size
            candidate = (score, feature_index, threshold, left, right)
            # Tuple ordering makes ties deterministic by feature then threshold.
            if best is None or candidate[:3] < best[:3]:
                best = candidate
    if best is None:
        return None
    _, feature_index, threshold, left, right = best
    if best[0] >= gini(labels):
        return None
    return feature_index, threshold, left, right


def fit_tree(
    rows: list[list[float]],
    labels: list[int],
    feature_names: list[str],
    max_depth: int,
    min_samples_leaf: int,
    depth: int = 0,
) -> dict[str, Any]:
    prediction = majority_label(labels)
    node: dict[str, Any] = {
        "sample_count": len(labels),
        "class_counts": {"stable": labels.count(0), "unstable": labels.count(1)},
        "prediction": LABELS[prediction],
    }
    if len(set(labels)) == 1 or depth >= max_depth or len(labels) < 2:
        node["leaf"] = True
        return node

    split = best_split(rows, labels, min_samples_leaf)
    if split is None:
        node["leaf"] = True
        return node

    feature_index, threshold, left_indices, right_indices = split
    node.update(
        {
            "leaf": False,
            "feature_index": feature_index,
            "feature": feature_names[feature_index],
            "threshold": threshold,
            "left": fit_tree(
                [rows[index] for index in left_indices],
                [labels[index] for index in left_indices],
                feature_names,
                max_depth,
                min_samples_leaf,
                depth + 1,
            ),
            "right": fit_tree(
                [rows[index] for index in right_indices],
                [labels[index] for index in right_indices],
                feature_names,
                max_depth,
                min_samples_leaf,
                depth + 1,
            ),
        }
    )
    return node


def predict_tree(node: dict[str, Any], row: list[float]) -> str:
    current = node
    while not current["leaf"]:
        if row[current["feature_index"]] <= current["threshold"]:
            current = current["left"]
        else:
            current = current["right"]
    return current["prediction"]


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
        f1 = (
            2 * precision * recall / (precision + recall)
            if precision + recall
            else 0.0
        )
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
    feature_names = [
        name for name in dataset_rows[0] if name not in {"trial_id", "label"}
    ]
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
    for fold_id in fold_ids:
        fold_entries = [row for row in split_rows if row["fold_id"] == fold_id]
        train_ids = [row["trial_id"] for row in fold_entries if row["split"] == "train"]
        test_ids = [row["trial_id"] for row in fold_entries if row["split"] == "test"]
        train_x = [dataset_by_id[trial_id]["features"] for trial_id in train_ids]
        train_y = [LABELS.index(dataset_by_id[trial_id]["label"]) for trial_id in train_ids]
        tree = fit_tree(
            train_x,
            train_y,
            feature_names,
            args.max_depth,
            args.min_samples_leaf,
        )
        fold_model = {
            "model_type": "cart_decision_tree",
            "fold_id": fold_id,
            "feature_names": feature_names,
            "classes": LABELS,
            "max_depth": args.max_depth,
            "min_samples_leaf": args.min_samples_leaf,
            "trained_on_trial_ids": train_ids,
            "test_trial_ids": test_ids,
            "tree": tree,
        }
        (fold_dir / f"{fold_id}.json").write_text(
            json.dumps(fold_model, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )

        fold_true: list[str] = []
        fold_predicted: list[str] = []
        for trial_id in test_ids:
            true_label = dataset_by_id[trial_id]["label"]
            predicted_label = predict_tree(tree, dataset_by_id[trial_id]["features"])
            fold_true.append(true_label)
            fold_predicted.append(predicted_label)
            prediction_rows.append(
                {
                    "fold_id": fold_id,
                    "trial_id": trial_id,
                    "true_label": true_label,
                    "predicted_label": predicted_label,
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

    all_x = [row["features"] for row in dataset_by_id.values()]
    all_y = [LABELS.index(row["label"]) for row in dataset_by_id.values()]
    final_tree = fit_tree(
        all_x,
        all_y,
        feature_names,
        args.max_depth,
        args.min_samples_leaf,
    )
    final_model = {
        "model_type": "cart_decision_tree",
        "purpose": "deployment_candidate_after_LOOCV",
        "feature_names": feature_names,
        "classes": LABELS,
        "max_depth": args.max_depth,
        "min_samples_leaf": args.min_samples_leaf,
        "trained_on_trial_ids": list(dataset_by_id),
        "tree": final_tree,
    }
    (output_dir / "final_model.json").write_text(
        json.dumps(final_model, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    write_csv(
        output_dir / "loocv_predictions.csv",
        ["fold_id", "trial_id", "true_label", "predicted_label", "correct"],
        prediction_rows,
    )
    report = {
        "stage": 4,
        "model_type": "cart_decision_tree",
        "dataset": str(dataset_path),
        "split_manifest": str(splits_path),
        "training_started": True,
        "training_dependency": "python_standard_library",
        "hyperparameters": {
            "max_depth": args.max_depth,
            "min_samples_leaf": args.min_samples_leaf,
        },
        "feature_names": feature_names,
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
