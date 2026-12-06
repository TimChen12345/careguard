"""Evaluate Turning Stability with chronological train/validation/test days.

The existing LOOCV evaluation is retained.  This script adds a deterministic
day holdout evaluation for the synthetic 30-day Turning Stability trials:

* days 1-18: training;
* days 19-24: validation;
* days 25-30: final test.

The models are trained only on the Turning Stability directory.  The other
three 30-day indicator directories are intentionally not read.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import random
from pathlib import Path
from typing import Any

import torch

from revised_pipeline import CLASSES, FEATURES, prepare, save_json, train_nn
from train_decision_tree import classification_metrics, fit_tree, predict_tree


BASE = Path(__file__).resolve().parent
ROOT = BASE.parents[1]
DEFAULT_DATA_ROOT = ROOT / "Data/Simulation/imu_data/opensim_moco/30day/turning_stability"
DEFAULT_OUTPUT = BASE / "synthetic_30day_day_split"
DAY_PATTERN = re.compile(r"^synthetic_day_(\d+)_")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-root", type=Path, default=DEFAULT_DATA_ROOT)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--train-end-day", type=int, default=18)
    parser.add_argument("--validation-end-day", type=int, default=24)
    parser.add_argument("--test-end-day", type=int, default=30)
    parser.add_argument("--require-group-isolation", action="store_true",
                        help="Require parameter-family isolation and reject duplicate recordings across splits")
    return parser.parse_args()


def audit_groups(data_root, manifest):
    """Reject shared families or byte-identical source recordings across splits."""
    with (data_root / 'turning_30day_manifest.csv').open(newline='', encoding='utf-8') as handle:
        sources = {int(row['day_number']): row for row in csv.DictReader(handle)}
    owners, hashes, bases = {}, {}, set()
    for row in manifest:
        source = sources[row['day_number']]
        group = source.get('group_id')
        if not group:
            raise ValueError('Missing group_id: group holdout cannot be verified')
        split = row['split']
        if group in owners and owners[group] != split:
            raise ValueError(f'Parameter family crosses splits: {group}')
        owners[group] = split
        digest = hashlib.sha256((data_root / source['file_name']).read_bytes()).hexdigest()
        if digest in hashes and hashes[digest] != split:
            raise ValueError('Duplicate recording across splits')
        hashes[digest] = split
        bases.add(source.get('base_source_sha256', 'unknown'))
        row['group_id'] = group
    return dict(parameter_family_isolation=True, unique_base_sources=len(bases),
                independent_source_validation=False,
                limitation='Family holdout still shares the base cycle; independent real recordings are required.')


def feature_ranges(rows):
    result = {}
    for feature in FEATURES:
        ranges = {c: [min(float(r[feature]) for r in rows if r['label'] == c),
                      max(float(r[feature]) for r in rows if r['label'] == c)] for c in CLASSES}
        a, b = ranges.values()
        result[feature] = dict(ranges=ranges, disjoint=a[1] < b[0] or b[1] < a[0])
    return result


def resolve(path: Path) -> Path:
    return path.expanduser().resolve()


def write_csv(path: Path, fields: list[str], rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def day_number(trial_id: str) -> int:
    match = DAY_PATTERN.match(trial_id)
    if not match:
        raise ValueError(f"Cannot parse day number from trial id: {trial_id}")
    return int(match.group(1))


def assign_split(day: int, train_end: int, validation_end: int, test_end: int) -> str:
    if 1 <= day <= train_end:
        return "train"
    if train_end < day <= validation_end:
        return "validation"
    if validation_end < day <= test_end:
        return "test"
    raise ValueError(f"Day {day} is outside the configured split ranges")


def split_dataset(
    dataset: list[dict[str, Any]],
    train_end: int,
    validation_end: int,
    test_end: int,
) -> tuple[dict[str, list[dict[str, Any]]], list[dict[str, Any]]]:
    groups = {"train": [], "validation": [], "test": []}
    manifest = []
    for row in sorted(dataset, key=lambda item: item["trial_id"]):
        day = day_number(row["trial_id"])
        split = assign_split(day, train_end, validation_end, test_end)
        groups[split].append(row)
        manifest.append(
            {
                "trial_id": row["trial_id"],
                "day_number": day,
                "label": row["label"],
                "split": split,
            }
        )
    for split, rows in groups.items():
        if not rows:
            raise ValueError(f"The {split} split is empty")
        if {row["label"] for row in rows} != set(CLASSES):
            raise ValueError(f"The {split} split must contain both classes")
    return groups, manifest


def feature_matrix(rows: list[dict[str, Any]]) -> list[list[float]]:
    return [[float(row[feature]) for feature in FEATURES] for row in rows]


def labels(rows: list[dict[str, Any]]) -> list[str]:
    return [row["label"] for row in rows]


def evaluate_tree(model: dict[str, Any], rows: list[dict[str, Any]]) -> tuple[dict[str, Any], list[str]]:
    true = labels(rows)
    predicted = [predict_tree(model, values) for values in feature_matrix(rows)]
    return classification_metrics(true, predicted), predicted


def evaluate_nn(model: Any, means: torch.Tensor, scales: torch.Tensor,
                rows: list[dict[str, Any]]) -> tuple[dict[str, Any], list[str], list[float]]:
    true = labels(rows)
    probabilities = []
    predicted = []
    for values in feature_matrix(rows):
        tensor = torch.tensor([values], dtype=torch.float32)
        with torch.no_grad():
            probability = torch.sigmoid(model((tensor - means) / scales)).item()
        probabilities.append(probability)
        predicted.append("unstable" if probability >= 0.5 else "stable")
    return classification_metrics(true, predicted), predicted, probabilities


def prediction_rows(
    rows: list[dict[str, Any]],
    split: str,
    tree_predictions: list[str],
    nn_predictions: list[str],
    nn_probabilities: list[float],
) -> list[dict[str, Any]]:
    return [
        {
            "split": split,
            "day_number": day_number(row["trial_id"]),
            "trial_id": row["trial_id"],
            "true_label": row["label"],
            "decision_tree": tree_predictions[index],
            "neural_network": nn_predictions[index],
            "neural_network_unstable_probability": nn_probabilities[index],
            "decision_tree_correct": row["label"] == tree_predictions[index],
            "neural_network_correct": row["label"] == nn_predictions[index],
        }
        for index, row in enumerate(rows)
    ]


def main() -> None:
    args = parse_args()
    if not (0 < args.train_end_day < args.validation_end_day < args.test_end_day):
        raise ValueError("Split day boundaries must be strictly increasing")

    data_root = resolve(args.data_root)
    output_dir = resolve(args.output_dir)
    dataset, audit = prepare("synthetic_30day", data_root)
    groups, split_manifest = split_dataset(
        dataset, args.train_end_day, args.validation_end_day, args.test_end_day
    )
    group_audit = audit_groups(data_root, split_manifest) if args.require_group_isolation else None
    signature = hashlib.sha256(
        json.dumps(
            {"dataset": dataset, "audit": audit, "split_manifest": split_manifest},
            sort_keys=True,
        ).encode()
    ).hexdigest()
    output_dir.mkdir(parents=True, exist_ok=True)
    write_csv(
        output_dir / "split_manifest.csv",
        ["trial_id", "day_number", "label", "split"] + (["group_id"] if group_audit else []),
        split_manifest,
    )
    write_csv(
        output_dir / "model_dataset.csv",
        ["trial_id", "label", *FEATURES],
        [
            {"trial_id": row["trial_id"], "label": row["label"], **{feature: row[feature] for feature in FEATURES}}
            for row in dataset
        ],
    )
    (output_dir / "data_review.json").write_text(
        json.dumps(audit, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )

    train_rows = groups["train"]
    validation_rows = groups["validation"]
    test_rows = groups["test"]
    train_x = feature_matrix(train_rows)
    train_y = [CLASSES.index(label) for label in labels(train_rows)]
    context = {
        "data_sha256": signature,
        "train_ids": [row["trial_id"] for row in train_rows],
        "test_ids": [row["trial_id"] for row in validation_rows],
        "split_strategy": "chronological_day_holdout",
        "split_role": "train_to_validation",
    }

    tree_train = fit_tree(train_x, train_y, FEATURES, 3, 1)
    tree_validation_metrics, tree_validation_predictions = evaluate_tree(tree_train, validation_rows)
    # Negative control uses validation only; it never selects a model.
    rng = random.Random(20261013)
    permutation_scores = []
    for _ in range(100):
        shuffled = train_y.copy()
        rng.shuffle(shuffled)
        negative_tree = fit_tree(train_x, shuffled, FEATURES, 3, 1)
        metrics, _ = evaluate_tree(negative_tree, validation_rows)
        permutation_scores.append(metrics['accuracy'])
    nn_train, nn_means, nn_scales = train_nn(
        train_x,
        train_y,
        context,
        output_dir / "neural_network" / "train_checkpoint.pth",
        resume=False,
    )
    nn_validation_metrics, nn_validation_predictions, nn_validation_probabilities = evaluate_nn(
        nn_train, nn_means, nn_scales, validation_rows
    )

    combined_rows = train_rows + validation_rows
    combined_x = feature_matrix(combined_rows)
    combined_y = [CLASSES.index(label) for label in labels(combined_rows)]
    final_context = {
        "data_sha256": signature,
        "train_ids": [row["trial_id"] for row in combined_rows],
        "test_ids": [row["trial_id"] for row in test_rows],
        "split_strategy": "chronological_day_holdout",
        "split_role": "train_plus_validation_to_test",
    }
    final_tree = fit_tree(combined_x, combined_y, FEATURES, 3, 1)
    tree_test_metrics, tree_test_predictions = evaluate_tree(final_tree, test_rows)
    final_nn, final_means, final_scales = train_nn(
        combined_x,
        combined_y,
        final_context,
        output_dir / "neural_network" / "final_model.pth",
        resume=False,
    )
    nn_test_metrics, nn_test_predictions, nn_test_probabilities = evaluate_nn(
        final_nn, final_means, final_scales, test_rows
    )

    output_dir.joinpath("decision_tree").mkdir(parents=True, exist_ok=True)
    save_json(
        output_dir / "decision_tree" / "train_model.json",
        {
            "model_type": "cart_decision_tree",
            "purpose": "train_to_validation_checkpoint",
            "tree": tree_train,
            "context": context,
            "feature_names": FEATURES,
            "classes": CLASSES,
            "max_depth": 3,
            "min_samples_leaf": 1,
        },
    )
    save_json(
        output_dir / "decision_tree" / "final_model.json",
        {
            "model_type": "cart_decision_tree",
            "purpose": "train_plus_validation_deployment_candidate",
            "tree": final_tree,
            "context": final_context,
            "feature_names": FEATURES,
            "classes": CLASSES,
            "max_depth": 3,
            "min_samples_leaf": 1,
        },
    )

    predictions = prediction_rows(
        validation_rows,
        "validation",
        tree_validation_predictions,
        nn_validation_predictions,
        nn_validation_probabilities,
    ) + prediction_rows(
        test_rows,
        "test",
        tree_test_predictions,
        nn_test_predictions,
        nn_test_probabilities,
    )
    write_csv(
        output_dir / "predictions.csv",
        [
            "split", "day_number", "trial_id", "true_label", "decision_tree",
            "neural_network", "neural_network_unstable_probability",
            "decision_tree_correct", "neural_network_correct",
        ],
        predictions,
    )
    comparison_rows = []
    for split, tree_metrics, nn_metrics in (
        ("validation", tree_validation_metrics, nn_validation_metrics),
        ("test", tree_test_metrics, nn_test_metrics),
    ):
        comparison_rows.extend([
            {
                "split": split,
                "model": "decision_tree",
                "accuracy": tree_metrics["accuracy"],
                "macro_f1": tree_metrics["macro_f1"],
                "correct": tree_metrics["correct"],
                "sample_count": tree_metrics["sample_count"],
            },
            {
                "split": split,
                "model": "neural_network",
                "accuracy": nn_metrics["accuracy"],
                "macro_f1": nn_metrics["macro_f1"],
                "correct": nn_metrics["correct"],
                "sample_count": nn_metrics["sample_count"],
            },
        ])
    write_csv(
        output_dir / "model_comparison.csv",
        ["split", "model", "accuracy", "macro_f1", "correct", "sample_count"],
        comparison_rows,
    )
    report = {
        "group_audit": group_audit,
        "validation_label_permutation_control": {
            "model": "decision_tree", "repeats": 100,
            "mean_accuracy": sum(permutation_scores) / len(permutation_scores),
            "note": "Diagnostic only; individual runs are noisy with six validation trials.",
        },
        "training_feature_ranges": feature_ranges(train_rows),
        "evaluation_policy": "Fixed hyperparameters; no test-driven tuning. Validation then train+validation refit.",
        "data_root": str(data_root),
        "task": "turning_stability_stable_vs_unstable",
        "data_source": "synthetic_30day/turning_stability",
        "split_strategy": "chronological_day_holdout",
        "day_ranges": {
            "train": f"1-{args.train_end_day}",
            "validation": f"{args.train_end_day + 1}-{args.validation_end_day}",
            "test": f"{args.validation_end_day + 1}-{args.test_end_day}",
        },
        "split_counts": {
            split: {
                "trials": len(rows),
                "stable": sum(row["label"] == "stable" for row in rows),
                "unstable": sum(row["label"] == "unstable" for row in rows),
            }
            for split, rows in groups.items()
        },
        "features": FEATURES,
        "hyperparameters": {
            "decision_tree_max_depth": 3,
            "decision_tree_min_samples_leaf": 1,
            "neural_network_hidden_size": 8,
            "neural_network_epochs": 1200,
            "neural_network_learning_rate": 0.03,
            "neural_network_l2": 0.001,
        },
        "validation_metrics": {
            "decision_tree": tree_validation_metrics,
            "neural_network": nn_validation_metrics,
        },
        "test_metrics": {
            "decision_tree": tree_test_metrics,
            "neural_network": nn_test_metrics,
        },
        "data_sha256": signature,
        "limitations": [
            "This is a synthetic benchmark generated from one OpenSim/Moco base cycle.",
            "The test days come from the same synthetic generator as the training days.",
            "Results should not be interpreted as real-world accuracy on older adults.",
        ],
    }
    (output_dir / "report.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print(json.dumps(report, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    torch.set_num_threads(1)
    main()
