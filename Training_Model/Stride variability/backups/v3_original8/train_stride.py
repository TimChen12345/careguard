"""Reproducible synthetic stride benchmark: prepare -> select -> evaluate.

Selection reads only training/validation feature rows. Evaluation refits frozen
models on days 1..24 and evaluates days 25..30 once. Existing stages are protected.
"""
from __future__ import annotations

import argparse
import json
import platform
import warnings
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import scipy
import sklearn
from sklearn.exceptions import ConvergenceWarning
from sklearn.model_selection import StratifiedKFold

from stride_ml_common import (
    BASE, DATA_ROOT, CLASSES, FEATURES, GRIDS, MODEL_ORDER, SEED,
    classification_metrics, digest, extract_features, make_model, matrices, save_json, split_for_day,
)

LIMITATIONS = [
    "Synthetic benchmark only; one virtual subject and shared OpenSim/Moco base cycle.",
    "Days identify short 20-second trials, not longitudinal patient observations.",
    "Low/high labels are generator conditions, not independently measured clinical variability.",
    "Low/high construction parameters are label-dependent and shared across splits; this is same-generator classification.",
    "Timing revision V3 was developed using all-record signal QA; held-out days are not untouched external validation.",
    "Detected peaks and construction markers are waveform proxies, not independently measured heel strikes.",
    "Six held-out records give 16.67 percentage-point accuracy increments; CV folds are also small.",
    "Model scores are uncalibrated; rule baseline scores are hard decisions, not probabilities.",
]


def code_hashes():
    return {name: digest(BASE / name) for name in ("stride_variability.py", "stride_ml_common.py", "train_stride.py")}


def prepare(output: Path, data_root: Path):
    if output.exists():
        raise FileExistsError("Output directory exists; choose a new experiment directory")
    manifest_path = data_root / "all_indicators_30day_manifest.csv"
    revision_dir = data_root / "stride_variability/timing_variation_v3"
    revision = {"version": "original_v1"}
    revised_hashes = None
    if (revision_dir / "plan.json").exists():
        plan = json.loads((revision_dir / "plan.json").read_text())
        checks = json.loads((revision_dir / "validation_report.json").read_text())
        if checks["plan_sha256"] != digest(revision_dir / "plan.json"):
            raise ValueError("Timing revision provenance changed")
        revised_hashes = {r["file"]: r["revised_sha256"] for r in checks["recordings"]}
        revision = {"version": plan["version"], "plan_sha256": digest(revision_dir / "plan.json"),
                    "validation_report_sha256": digest(revision_dir / "validation_report.json"),
                    "development_history": plan["development_history"], "physics_limit": plan["physics_limit"]}
    manifest = pd.read_csv(manifest_path)
    sources = manifest[manifest.indicator == "stride_variability"].sort_values("day_number")
    if sources.day_number.tolist() != list(range(1, 31)):
        raise ValueError("Expected exactly one stride recording for each day 1..30")
    rows, audit, failures, owners = [], [], [], {}
    for row in sources.to_dict("records"):
        day = int(row["day_number"])
        label = row["condition"]
        if label not in CLASSES:
            raise ValueError(f"Unexpected condition: {label}")
        source = (data_root / row["file_name"]).resolve()
        if not source.is_relative_to(data_root.resolve() / "stride_variability"):
            raise ValueError("Source is outside stride_variability directory")
        sha = digest(source)
        if revised_hashes is not None and revised_hashes.get(source.name) != sha:
            raise ValueError(f"{source.name}: does not match the declared timing revision")
        if sha in owners:
            raise ValueError(f"Duplicate source recording: {source.name} and {owners[sha]}")
        owners[sha] = source.name
        entry = {"trial_id": f"synthetic_day_{day:02d}", "day_number": day,
                 "file": row["file_name"], "label": label, "split": split_for_day(day), "source_sha256": sha}
        try:
            features = extract_features(source)
            rows.append(entry | features)
            audit.append(entry | {"quality": features["quality"], "detected_peaks": features["detected_peaks"]})
        except ValueError as exc:
            failures.append(entry | {"reason": str(exc)})
    output.mkdir(parents=True)
    save_json(output / "data_review.json", {"source_manifest_sha256": digest(manifest_path),
              "sources": audit, "excluded_recordings": failures, "limitations": LIMITATIONS,
              "policy": "Any invalid recording blocks this fixed 30-record benchmark; no silent exclusion."})
    if failures:
        raise ValueError("Invalid recordings; see data_review.json. Training was not started.")
    frame = pd.DataFrame(rows)
    for split, group in frame.groupby("split"):
        expected = 9 if split == "train" else 3
        if group.label.value_counts().to_dict() != {label: expected for label in CLASSES}:
            raise ValueError(f"Unexpected class balance in {split}")
    frame.to_csv(output / "model_dataset.csv", index=False)
    frame[["trial_id", "day_number", "file", "label", "split", "source_sha256"]].to_csv(output / "split_manifest.csv", index=False)
    # Separate files make train/validation-only model selection explicit.
    for split in ("train", "validation", "test"):
        frame[frame.split == split].to_csv(output / f"{split}_dataset.csv", index=False)
    save_json(output / "protocol.json", {
        "data_revision": revision,
        "task": "stride_variability_low_vs_high", "data_source": "synthetic_30day/stride_variability",
        "split_strategy": "chronological_day_holdout", "day_ranges": {"train": "1-18", "validation": "19-24", "test": "25-30"},
        "features": FEATURES, "classes": CLASSES, "seed": SEED, "candidates": GRIDS,
        "cv": "3-fold StratifiedKFold, shuffled with seed 42, training records only",
        "selection": "CV macro-F1 then balanced accuracy; ties retain grid order. Validation selects learned model; ties prefer logistic, tree, MLP.",
        "evaluation": "Refit all predeclared models on train+validation; test once; never reselect from test.",
        "feature_hashes": {split: digest(output / f"{split}_dataset.csv") for split in ("train", "validation", "test")},
        "code_sha256": code_hashes(), "data_sha256": digest(output / "model_dataset.csv"),
        "environment": {"python": platform.python_version(), "numpy": np.__version__, "pandas": pd.__version__, "scipy": scipy.__version__, "sklearn": sklearn.__version__, "joblib": joblib.__version__},
        "limitations": LIMITATIONS,
    })
    print("Prepared 30 source recordings: 18 training, 6 validation, 6 test.")


def load_stage(output: Path, splits):
    protocol = json.loads((output / "protocol.json").read_text())
    if protocol["code_sha256"] != code_hashes():
        raise ValueError("Code changed after prepare; use a new output directory")
    frames = {}
    for split in splits:
        path = output / f"{split}_dataset.csv"
        if digest(path) != protocol["feature_hashes"][split]:
            raise ValueError(f"Frozen {split} data changed")
        frames[split] = pd.read_csv(path)
    return protocol, frames


def fit_model(name, params, x, y):
    with warnings.catch_warnings():
        # An unconverged fit must not silently become a reported candidate.
        warnings.simplefilter("error", ConvergenceWarning)
        return make_model(name, params).fit(x, y)


def save_bundle(path, estimator, name, params, frame, protocol):
    joblib.dump({"model": estimator, "model_name": name, "parameters": params,
                 "feature_names": FEATURES, "classes": CLASSES, "fit_trial_ids": frame.trial_id.tolist(),
                 "code_sha256": protocol["code_sha256"], "environment": protocol["environment"]}, path)


def select(output: Path):
    if (output / "selection_started.json").exists():
        raise FileExistsError("Selection already started; preserve it and use a new experiment directory")
    protocol, frames = load_stage(output, ["train", "validation"])
    train, validation = frames["train"], frames["validation"]
    x, y = matrices(train)
    vx, vy = matrices(validation)
    folds = list(StratifiedKFold(3, shuffle=True, random_state=SEED).split(x, y))
    save_json(output / "selection_started.json", {"train_sha256": protocol["feature_hashes"]["train"],
                                                "validation_sha256": protocol["feature_hashes"]["validation"]})
    fold_manifest = []
    for fold, (fit, held) in enumerate(folds, 1):
        for role, indices in (("train", fit), ("validation", held)):
            fold_manifest.extend({"fold": fold, "role": role, "trial_id": train.iloc[i].trial_id,
                                  "label": train.iloc[i].label} for i in indices)
    pd.DataFrame(fold_manifest).to_csv(output / "cv_split_manifest.csv", index=False)
    cv_rows, summary, chosen, validation_metrics = [], [], {}, {}
    predictions = validation[["day_number", "trial_id", "label"]].rename(columns={"label": "true_label"}).copy()
    predictions.insert(0, "split", "validation")
    for name in MODEL_ORDER:
        candidates = []
        for index, params in enumerate(GRIDS[name]):
            scores = []
            for fold, (fit, held) in enumerate(folds, 1):
                model = fit_model(name, params, x[fit], y[fit])
                metrics = classification_metrics(y[held], model.predict(x[held]))
                scores.append(metrics)
                cv_rows.append({"model": name, "candidate": index, "parameters": json.dumps(params), "fold": fold,
                                **{k: v for k, v in metrics.items() if k not in ("per_class", "confusion_matrix")}})
            record = {"model": name, "candidate": index, "parameters": json.dumps(params)}
            for metric in ("accuracy", "macro_f1", "balanced_accuracy"):
                record[f"mean_{metric}"] = float(np.mean([s[metric] for s in scores]))
                record[f"std_{metric}"] = float(np.std([s[metric] for s in scores]))
            candidates.append(record)
        best = max(candidates, key=lambda c: (c["mean_macro_f1"], c["mean_balanced_accuracy"]))
        summary.extend(c | {"selected": c["candidate"] == best["candidate"]} for c in candidates)
        params = GRIDS[name][best["candidate"]]
        model = fit_model(name, params, x, y)
        predicted = model.predict(vx)
        validation_metrics[name] = classification_metrics(vy, predicted)
        chosen[name] = {"parameters": params, "cv_mean_macro_f1": best["mean_macro_f1"], "cv_std_macro_f1": best["std_macro_f1"]}
        model_dir = output / name
        model_dir.mkdir()
        save_bundle(model_dir / "train_model.joblib", model, name, params, train, protocol)
        predictions[name] = [CLASSES[int(p)] for p in predicted]
        predictions[f"{name}_high_score"] = model.predict_proba(vx)[:, 1]
        predictions[f"{name}_correct"] = predicted == vy
    learned = MODEL_ORDER[2:]
    selected = max(learned, key=lambda name: (validation_metrics[name]["macro_f1"], validation_metrics[name]["balanced_accuracy"]))
    pd.DataFrame(cv_rows).to_csv(output / "cv_results.csv", index=False)
    pd.DataFrame(summary).to_csv(output / "cv_summary.csv", index=False)
    predictions.to_csv(output / "validation_predictions.csv", index=False)
    save_json(output / "selection.json", {"selected_model": selected, "models": chosen,
              "validation_metrics": validation_metrics, "protocol_sha256": digest(output / "protocol.json"),
              "selection_policy": protocol["selection"], "test_used": False})
    save_json(output / "selection_lock.json", {"selection_sha256": digest(output / "selection.json")})
    print(f"Selection frozen: {selected}. No test feature rows were read during selection.")


def evaluate(output: Path):
    if (output / "evaluation_started.json").exists():
        raise FileExistsError("Test evaluation already started; preserve the existing experiment")
    selection = json.loads((output / "selection.json").read_text())
    lock = json.loads((output / "selection_lock.json").read_text())
    if digest(output / "selection.json") != lock["selection_sha256"]:
        raise ValueError("Frozen selection changed")
    if digest(output / "protocol.json") != selection["protocol_sha256"]:
        raise ValueError("Frozen protocol changed")
    protocol, frames = load_stage(output, ["train", "validation", "test"])
    combined = pd.concat([frames["train"], frames["validation"]], ignore_index=True)
    x, y = matrices(combined)
    tx, ty = matrices(frames["test"])
    save_json(output / "evaluation_started.json", {"selection_sha256": lock["selection_sha256"], "policy": "No test-driven tuning or model reselection"})
    predictions = frames["test"][["day_number", "trial_id", "label"]].rename(columns={"label": "true_label"}).copy()
    predictions.insert(0, "split", "test")
    test_metrics = {}
    for name in MODEL_ORDER:
        params = selection["models"][name]["parameters"]
        model = fit_model(name, params, x, y)
        predicted = model.predict(tx)
        test_metrics[name] = classification_metrics(ty, predicted)
        save_bundle(output / name / "final_model.joblib", model, name, params, combined, protocol)
        predictions[name] = [CLASSES[int(p)] for p in predicted]
        predictions[f"{name}_high_score"] = model.predict_proba(tx)[:, 1]
        predictions[f"{name}_correct"] = predicted == ty
    pd.concat([pd.read_csv(output / "validation_predictions.csv"), predictions]).to_csv(output / "predictions.csv", index=False)
    comparison = []
    for split, results in (("validation", selection["validation_metrics"]), ("test", test_metrics)):
        for name, metrics in results.items():
            comparison.append({"split": split, "model": name,
                               **{k: v for k, v in metrics.items() if k not in ("per_class", "confusion_matrix")}})
            pd.DataFrame(metrics["confusion_matrix"]).T.to_csv(output / name / f"{split}_confusion_matrix.csv", index_label="true_label")
    pd.DataFrame(comparison).to_csv(output / "model_comparison.csv", index=False)
    train = frames["train"]
    review = {"training_stride_cv_min": float(train.stride_time_cv_percent.min()),
              "training_stride_cv_max": float(train.stride_time_cv_percent.max()),
              "constant_training_features": [f for f in FEATURES if train[f].nunique() == 1],
              "interpretation": "Timing proxies must not be assumed to recover the generator's stride modulation."}
    report = protocol | {"split_counts": {s: {"trials": len(f), **f.label.value_counts().to_dict()} for s, f in frames.items()},
                        "selected_model": selection["selected_model"], "selected_parameters": selection["models"],
                        "validation_metrics": selection["validation_metrics"], "test_metrics": test_metrics,
                        "signal_review": review, "selection_sha256": lock["selection_sha256"]}
    save_json(output / "report.json", report)
    lines = ["# Synthetic 30-day stride variability benchmark", "", "30 source records; 18 train / 6 validation / 6 test. One feature row per recording.",
             f"Data revision: {protocol.get('data_revision', {}).get('version', 'unspecified')}. No additional augmentation in training.",
             "3-fold stratified CV is restricted to training. Final models refit days 1–24.",
             f"Selected before test: **{selection['selected_model']}**. Scores are uncalibrated.", "",
             "| Split | Model | Correct | Accuracy | Balanced accuracy | Macro-F1 |", "|---|---|---:|---:|---:|---:|"]
    for row in comparison:
        lines.append(f"| {row['split']} | {row['model']} | {row['correct']}/{row['sample_count']} | {row['accuracy']:.4f} | {row['balanced_accuracy']:.4f} | {row['macro_f1']:.4f} |")
    lines += ["", "## Signal review", "", f"Training stride CV range: {review['training_stride_cv_min']:.6g}–{review['training_stride_cv_max']:.6g}%.",
              "Constant training features: " + ", ".join(review["constant_training_features"]) + ".",
              "The threshold baseline tests whether existing peak timing alone separates the labels.", "", "## Limits", ""]
    lines += [f"- {item}" for item in LIMITATIONS]
    (output / "comparison_report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    for name, metrics in test_metrics.items():
        print(f"{name}: {metrics['correct']}/6, accuracy={metrics['accuracy']:.4f}, macro-F1={metrics['macro_f1']:.4f}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=["prepare", "select", "evaluate"])
    parser.add_argument("--data-root", type=Path, default=DATA_ROOT)
    parser.add_argument("--output-dir", type=Path, default=BASE / "synthetic_30day")
    args = parser.parse_args()
    output = args.output_dir.resolve()
    if args.stage == "prepare":
        prepare(output, args.data_root.resolve())
    elif args.stage == "select":
        select(output)
    else:
        evaluate(output)


if __name__ == "__main__":
    main()
