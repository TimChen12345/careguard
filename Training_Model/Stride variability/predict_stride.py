"""Predict one complete synthetic 20-second stride recording using a trusted model."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import joblib
import numpy as np
import sklearn

from stride_ml_common import BASE, FEATURES, extract_features


def text_digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def predict(recording: Path, model_path: Path) -> dict:
    # joblib is pickle-based: never load an untrusted model file.
    bundle = joblib.load(model_path)
    if bundle["feature_names"] != FEATURES:
        raise ValueError("Model feature order differs from extractor")
    if bundle["environment"]["sklearn"] != sklearn.__version__:
        raise ValueError("Use the saved model's scikit-learn version")
    for name in ("stride_ml_common.py", "stride_variability.py"):
        if text_digest(BASE / name) != bundle["code_sha256"][name]:
            raise ValueError("Extractor changed since model training")
    features = extract_features(recording)
    x = np.array([[features[f] for f in FEATURES]])
    label = int(bundle["model"].predict(x)[0])
    return {"file": recording.name, "model": bundle["model_name"],
            "prediction": bundle["classes"][label],
            "high_variability_score": float(bundle["model"].predict_proba(x)[0, 1]),
            "score_note": "Uncalibrated synthetic-condition score, not fall risk",
            "quality": features["quality"], "features": {k: features[k] for k in FEATURES},
            "analysis": {k: features[k] for k in ("mean_stride_time_s", "stride_time_std_s",
                         "stride_time_cv_percent", "valid_stride_count", "analysis_duration_s", "recording_duration_s")}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--recording", required=True, type=Path)
    parser.add_argument("--model", type=Path)
    parser.add_argument("--experiment-dir", type=Path, default=BASE / "synthetic_30day")
    args = parser.parse_args()
    if args.model is None:
        selection = json.loads((args.experiment_dir / "selection.json").read_text())
        model = args.experiment_dir / selection["selected_model"] / "final_model.joblib"
    else:
        model = args.model
    print(json.dumps(predict(args.recording, model), indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
