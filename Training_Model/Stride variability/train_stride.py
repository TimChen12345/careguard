"""Reproducible synthetic stride benchmark: prepare -> select -> evaluate.

Selection reads only training/validation feature rows. Evaluation refits frozen
models on days 1..24 and evaluates days 25..30 once. Existing stages are protected.
"""
from __future__ import annotations

import argparse
import hashlib
import io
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
    classification_metrics, construction_consistency, digest, extract_features, make_model, matrices, save_json, split_for_day,
)

LIMITATIONS = [
    "The same test days were previously inspected in the eight-feature run; these are reused-test comparison scores, not a fresh independent confirmation.",
    "Synthetic benchmark only; one virtual subject and shared OpenSim/Moco base cycle.",
    "Days identify short 20-second trials, not longitudinal patient observations.",
    "Low/high labels are generator conditions, not independently measured clinical variability.",
    "Low/high construction parameters are label-dependent and shared across splits; this is same-generator classification.",
    "Timing revision V3 was developed using all-record signal QA; held-out days are not untouched external validation.",
    "Detected peaks and construction markers are waveform proxies, not independently measured heel strikes.",
    "Six held-out records give 16.67 percentage-point accuracy increments; CV folds are also small.",
    "Model scores are uncalibrated; rule baseline scores are hard decisions, not probabilities.",
]


def text_digest(path: Path) -> str:
    """Hash tracked text consistently across LF and CRLF checkouts."""
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def code_hashes():
    return {name: text_digest(BASE / name) for name in ("stride_variability.py", "stride_ml_common.py", "train_stride.py")}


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
        if checks["plan_sha256"] != text_digest(revision_dir / "plan.json"):
            raise ValueError("Timing revision provenance changed")
        revised_hashes = {r["file"]: r["revised_sha256"] for r in checks["recordings"]}
        revision = {"version": plan["version"], "plan_sha256": text_digest(revision_dir / "plan.json"),
                    "validation_report_sha256": text_digest(revision_dir / "validation_report.json"),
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
        sha = text_digest(source) if revised_hashes is not None else digest(source)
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
    if revised_hashes is not None:
        records = {r["file"]: r for r in plan["recordings"]}
        consistency = [{"file": row["file"], "split": row["split"],
                        **construction_consistency(data_root / row["file"], records[Path(row["file"]).name]["reference_waveform_markers_s"])} for row in rows]
        pd.DataFrame(consistency).to_csv(output / "construction_consistency.csv", index=False)
        save_json(output / "construction_consistency.json", {
            "purpose": "Internal synthetic waveform construction consistency; not independent foot-contact accuracy",
            "analysis_interval_s": [3, 19], "match_tolerance_s": .04, "recordings": consistency})
    frame[["trial_id", "day_number", "label", "split", "mean_stride_time_s", "stride_time_std_s",
           "stride_time_cv_percent", "mean_step_time_s", "step_time_std_s", "step_time_cv_percent",
           "valid_stride_count", "detected_peaks", "analysis_duration_s", "recording_duration_s", "quality"]].to_csv(output / "recording_metrics.csv", index=False)
    frame[["trial_id", "day_number", "file", "label", "split", "source_sha256"]].to_csv(output / "split_manifest.csv", index=False)
    # Separate files make train/validation-only model selection explicit.
    for split in ("train", "validation", "test"):
        frame[frame.split == split].to_csv(output / f"{split}_dataset.csv", index=False)
    save_json(output / "protocol.json", {
        "data_revision": revision,
        "feature_set": "compact6", "test_status": "reused_same_generator_comparison",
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
             "Input: compact six features. Test days have been used previously; results are a reused-test comparison.",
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


def compare_features(output: Path, reference_path: Path):
    """Reuse the completed original-eight run only if raw data and split match."""
    reference = json.loads(reference_path.read_text())
    old = reference["report"]
    new = json.loads((output / "report.json").read_text())
    old_manifest = pd.read_csv(io.StringIO(reference["split_manifest_csv"]))
    new_manifest = pd.read_csv(output / "split_manifest.csv")
    pd.testing.assert_frame_equal(old_manifest, new_manifest)
    if old["seed"] != new["seed"] or old["candidates"] != new["candidates"] or old["cv"] != new["cv"]:
        raise ValueError("Original-eight reference has a different training protocol")
    rows = []
    for label, report, selection in (("original8", old, reference["selection"]),
                                      ("compact6", new, json.loads((output / "selection.json").read_text()))):
        for split in ("validation", "test"):
            for model in MODEL_ORDER:
                metric = report[f"{split}_metrics"][model]
                rows.append({"feature_set": label, "model": model, "split": split,
                             "effective_feature_count": 0 if model == "dummy" else 1 if model == "stride_cv_threshold" else 8 if label == "original8" else 6,
                             "cv_mean_macro_f1": selection["models"][model]["cv_mean_macro_f1"],
                             "cv_std_macro_f1": selection["models"][model]["cv_std_macro_f1"],
                             **{k: v for k, v in metric.items() if k not in ("per_class", "confusion_matrix")}})
    save_json(output / "original8_reference.json", reference)
    pd.DataFrame(rows).to_csv(output / "feature_set_comparison.csv", index=False)
    lines = ["", "## Original eight vs compact six", "",
             "Original-eight scores reuse the completed V3 experiment; raw hashes, splits, seed, CV and grids match.",
             "Test results are descriptive comparisons on previously used days, not independent confirmation.", "",
             "| Features | Model | CV macro-F1 mean ± SD | Validation correct | Test correct |", "|---|---|---:|---:|---:|"]
    for label in ("original8", "compact6"):
        for model in MODEL_ORDER:
            val = next(r for r in rows if r["feature_set"] == label and r["model"] == model and r["split"] == "validation")
            test = next(r for r in rows if r["feature_set"] == label and r["model"] == model and r["split"] == "test")
            lines.append(f"| {label} | {model} | {val['cv_mean_macro_f1']:.4f} ± {val['cv_std_macro_f1']:.4f} | {val['correct']}/6 | {test['correct']}/6 |")
    path = output / "comparison_report.md"
    path.write_text(path.read_text().split("\n## Original eight vs compact six")[0] + "\n".join(lines) + "\n")
    print("Original-eight vs compact-six comparison written; no reselection using test scores.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=["prepare", "select", "evaluate", "compare"])
    parser.add_argument("--reference", type=Path, help="Archived original-eight reference JSON for compare")
    parser.add_argument("--data-root", type=Path, default=DATA_ROOT)
    parser.add_argument("--output-dir", type=Path, default=BASE / "synthetic_30day")
    args = parser.parse_args()
    output = args.output_dir.resolve()
    if args.stage == "prepare":
        prepare(output, args.data_root.resolve())
    elif args.stage == "select":
        select(output)
    elif args.stage == "evaluate":
        evaluate(output)
    else:
        if args.reference is None:
            parser.error("compare requires --reference")
        compare_features(output, args.reference)


if __name__ == "__main__":
    main()
