"""Create a side-by-side report for the Decision Tree and Neural Network."""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
from typing import Any


MODELS = {
    "decision_tree": Path("stage4_decision_tree"),
    "neural_network": Path("stage5_neural_network"),
}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("stage6_comparison"),
    )
    return parser.parse_args()


def resolve_from_script(path: Path) -> Path:
    if path.is_absolute():
        return path
    return Path(__file__).resolve().parent / path


def read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def write_csv(path: Path, fieldnames: list[str], rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def main() -> None:
    args = parse_args()
    output_dir = resolve_from_script(args.output_dir)
    model_reports: dict[str, dict[str, Any]] = {}
    model_predictions: dict[str, list[dict[str, str]]] = {}
    for model_name, model_dir in MODELS.items():
        model_path = resolve_from_script(model_dir)
        model_reports[model_name] = read_json(model_path / "metrics.json")
        model_predictions[model_name] = read_csv(model_path / "loocv_predictions.csv")

    comparison_rows = []
    for model_name, report in model_reports.items():
        metrics = report["aggregate_loocv_metrics"]
        comparison_rows.append(
            {
                "model": model_name,
                "accuracy": metrics["accuracy"],
                "macro_f1": metrics["macro_f1"],
                "correct": metrics["correct"],
                "test_trials": metrics["sample_count"],
                "stable_recall": metrics["per_class"]["stable"]["recall"],
                "unstable_recall": metrics["per_class"]["unstable"]["recall"],
            }
        )

    tree_by_trial = {
        row["trial_id"]: row for row in model_predictions["decision_tree"]
    }
    nn_by_trial = {row["trial_id"]: row for row in model_predictions["neural_network"]}
    fold_rows = []
    disagreements = []
    for trial_id in sorted(tree_by_trial):
        tree_row = tree_by_trial[trial_id]
        nn_row = nn_by_trial[trial_id]
        same_prediction = tree_row["predicted_label"] == nn_row["predicted_label"]
        fold_row = {
            "fold_id": tree_row["fold_id"],
            "trial_id": trial_id,
            "true_label": tree_row["true_label"],
            "decision_tree_prediction": tree_row["predicted_label"],
            "neural_network_prediction": nn_row["predicted_label"],
            "decision_tree_correct": tree_row["correct"],
            "neural_network_correct": nn_row["correct"],
            "predictions_agree": same_prediction,
        }
        fold_rows.append(fold_row)
        if not same_prediction:
            disagreements.append(fold_row)

    accuracy_values = {row["accuracy"] for row in comparison_rows}
    if len(accuracy_values) == 1:
        conclusion = "Both models have identical pilot LOOCV accuracy; no winner can be selected from this dataset."
    else:
        best = max(comparison_rows, key=lambda row: (row["accuracy"], row["macro_f1"]))
        conclusion = f"{best['model']} has the higher pilot LOOCV score, subject to the small-sample warning."

    report = {
        "stage": 6,
        "task": "turning_stability_stable_vs_unstable",
        "models": comparison_rows,
        "fold_comparison": fold_rows,
        "prediction_agreement": {
            "total_trials": len(fold_rows),
            "same_prediction_count": len(fold_rows) - len(disagreements),
            "disagreement_count": len(disagreements),
            "agreement_rate": (
                (len(fold_rows) - len(disagreements)) / len(fold_rows)
                if fold_rows
                else 0.0
            ),
            "disagreements": disagreements,
        },
        "conclusion": conclusion,
        "caveat": (
            "Only six complete turning trials are available. The reported values "
            "are pilot leave-one-trial-out results, not final generalisation performance."
        ),
        "no_turn_controls": "Excluded from this stable-versus-unstable comparison and reserved for a future turn detector.",
    }
    output_dir.mkdir(parents=True, exist_ok=True)
    write_csv(
        output_dir / "model_comparison.csv",
        [
            "model",
            "accuracy",
            "macro_f1",
            "correct",
            "test_trials",
            "stable_recall",
            "unstable_recall",
        ],
        comparison_rows,
    )
    write_csv(
        output_dir / "fold_comparison.csv",
        [
            "fold_id",
            "trial_id",
            "true_label",
            "decision_tree_prediction",
            "neural_network_prediction",
            "decision_tree_correct",
            "neural_network_correct",
            "predictions_agree",
        ],
        fold_rows,
    )
    (output_dir / "comparison_report.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    markdown = [
        "# Turning Stability Model Comparison",
        "",
        "| Model | Accuracy | Macro-F1 | Correct / Trials | Stable recall | Unstable recall |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for row in comparison_rows:
        markdown.append(
            f"| {row['model']} | {row['accuracy']:.2%} | {row['macro_f1']:.2%} | "
            f"{row['correct']} / {row['test_trials']} | {row['stable_recall']:.2%} | "
            f"{row['unstable_recall']:.2%} |"
        )
    markdown.extend(
        [
            "",
            f"Conclusion: {conclusion}",
            "",
            f"Prediction agreement: {report['prediction_agreement']['agreement_rate']:.2%}.",
            "",
            f"Caveat: {report['caveat']}",
        ]
    )
    (output_dir / "comparison_report.md").write_text(
        "\n".join(markdown) + "\n",
        encoding="utf-8",
    )
    print(json.dumps({
        "models": comparison_rows,
        "agreement_rate": report["prediction_agreement"]["agreement_rate"],
        "conclusion": conclusion,
        "output_dir": str(output_dir),
    }, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
