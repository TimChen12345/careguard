# Stride variability: synthetic 30-day classification

This experiment predicts `low_variability` / `high_variability` from the
**condition** field in the shared 30-day manifest. The common
`label=stride_variability` field is not the classification target.
The existing real-recording stride detector and its outputs are unchanged.

## Data and frozen protocol

- 30 original CSV recordings under
  `Data/Simulation/imu_data/opensim_moco/30day/stride_variability/`.
- Each is 20 seconds at 50 Hz (1,001 samples including both endpoints).
- One recording is one feature row; no augmentation or overlapping windows.
- Train: days 1–18 (9 low / 9 high).
- Validation: days 19–24 (3 low / 3 high).
- Test: days 25–30 (3 low / 3 high).
- Only training records enter 3-fold stratified CV (seed 42): 12 fit / 6 held out
  per fold. Fold results are parameter-selection diagnostics, not final scores.
- Hyperparameters maximize mean CV macro-F1, then balanced accuracy; exact ties
  retain the listed parameter order. Standardization is fitted inside each fold.
- Fit each CV-selected candidate on 18 training records, then compare on the
  fixed validation set. Select a learned model by macro-F1 then balanced accuracy;
  ties prefer logistic regression, decision tree, then MLP.
- Freeze selection before test. Refit all five predeclared models on days 1–24,
  and report their test scores without selecting a new winner from those scores.

The day ordering preserves the existing turning/inactivity experiment format;
it is not a future-patient forecasting evaluation. If windows or synthetic copies
are later introduced, group every descendant by its original recording in every
split and CV fold. Shared generator templates still prevent independent-person
validation even when recording groups do not overlap.

## Features and models

Eight features, in saved order: step-time mean, standard deviation, CV;
stride-time mean, standard deviation, CV; acceleration-magnitude autocorrelation
peak (lags 0.34–2.0 s); dominant-band energy fraction (peak within 0.5–3 Hz,
±0.15 Hz numerator, 0.1–10 Hz denominator, Hann window).

The existing peak detector is reused unchanged with its 3 s start / 1 s end
trim. Spectral and autocorrelation features use the fixed 3–19 s interval.
Timestamps are used for timing validation, never as predictor columns.
Filenames, date, subject, day number, label and condition are not predictors.
Invalid timestamps, gaps, non-finite signals, inconsistent magnitudes or
insufficient peaks block the run with a data-review entry rather than silently
removing records. The CV rule uses the generator's independent condition labels,
not labels obtained by thresholding its own input feature.

| Model | Fixed setup / CV candidates |
|---|---|
| Dummy | Most frequent training class |
| Stride CV threshold | Fit threshold on training CV values; high iff above threshold |
| Logistic regression | StandardScaler; C = 0.1, 1, 10 |
| Decision tree | Depth = 1, 2, 3; minimum leaf size 2 |
| Neural network | StandardScaler; one 8-unit tanh layer; L-BFGS; alpha = 0.01, 0.1, 1 |

The neural architecture matches the small hidden-layer scale of turning, but
uses scikit-learn and L-BFGS, not that experiment's PyTorch SGD implementation.
Nonconvergence raises an error; it is never silently reported as a valid fit.

## Run step by step

From the repository root, use a Python environment with `requirements-ml.txt`.
On this Mac the installed environment is `.venv/bin/python`:

```bash
.venv/bin/python -m pip install -r "Training_Model/Stride variability/requirements-ml.txt"
.venv/bin/python -m unittest discover -s "Training_Model/Stride variability" -p 'test_stride*.py' -v
.venv/bin/python "Training_Model/Stride variability/train_stride.py" prepare
.venv/bin/python "Training_Model/Stride variability/train_stride.py" select
.venv/bin/python "Training_Model/Stride variability/train_stride.py" evaluate
```

Windows equivalents can use `.venv\Scripts\python.exe`.
Each stage refuses to overwrite a previously started stage. For an explicitly
new experiment use the same `--output-dir PATH` on all three commands; preserve
the original test result. Do not repeatedly change parameters after viewing test
scores. Feature files, code and selection carry SHA-256 fingerprints checked
between stages. `select` never reads test feature rows; `prepare` performs only
fixed extraction/quality checks on them.

## Outputs (same core layout as the other indicator experiments)

Default directory: `synthetic_30day/`.

- `split_manifest.csv`: original recordings, labels, splits and source hashes.
- `model_dataset.csv`: features and provenance; separate train/validation/test CSVs.
- `data_review.json`: data quality, rejected records and interpretation limits.
- `protocol.json`: frozen features, candidates, environment and fingerprints.
- `cv_split_manifest.csv`, `cv_results.csv`, `cv_summary.csv`: fold membership,
  candidate scores, means and population standard deviations across three folds.
- `selection.json`: parameters and validation metrics, saved before final test.
- `model_comparison.csv`: validation/test accuracy, balanced accuracy,
  macro precision/recall/F1 and correct/sample counts.
- `predictions.csv`: validation/test trial predictions, high scores, correctness.
- `report.json`, `comparison_report.md`: final results and limitations.
- `dummy/`, `stride_cv_threshold/`, `logistic_regression/`, `decision_tree/`,
  `neural_network/`: train and final `.joblib` bundles plus confusion matrices
  (true labels in rows, predicted labels in columns).

Inference automatically uses the model selected on validation:

```bash
.venv/bin/python "Training_Model/Stride variability/predict_stride.py" --recording "Data/Simulation/imu_data/opensim_moco/30day/stride_variability/day_01_stride_low_variability.csv"
```

This example is a training-record smoke check, not an independent evaluation.
Load only trusted joblib artifacts, with the recorded scikit-learn version.
Prediction scores are uncalibrated and the threshold baseline has hard scores.

## Interpretation

The initial training-data review found **effectively zero stride CV for both classes** with
the existing magnitude peak detector. Its peaks recur every second and may track
the shared base cycle, rather than the smaller gait modulation. Keeping this
baseline exposes that limitation instead of changing the detector to improve
test scores. The model may distinguish other signal properties, but this does
not validate stride-event timing or numeric stride CV.

All recordings share a virtual subject, a base cycle and two fixed generator
period-modulation templates. Six test recordings mean one error changes accuracy
by 16.67 percentage points. Report per-class precision/recall/F1 and confusion
matrices alongside accuracy. These are synthetic-condition classifications, not
fall-risk predictions, real-world older-adult accuracy or clinical measurements.
No dashboard data, other indicator models, or source recordings are modified.

## Recorded original-data result

The frozen experiment in `synthetic_30day/` selected **logistic regression
(C=0.1)** on validation, following the predeclared tie preference. All three
learned models achieved mean training-CV macro-F1 1.0 (standard deviation 0.0),
validation accuracy 6/6 and test accuracy 6/6. The selected tree has depth 1;
the MLP uses alpha 0.01. Both baselines achieved test accuracy 3/6 and macro-F1
0.3333. Do not treat this as evidence that a neural network improves on a tree.

All six timing features were constant across training records. The apparent
nonzero stride CV (~3.8e-14%) is floating-point noise. In the training data,
dominant-band energy fractions were 0.453980–0.455400 for high variability and
0.468625–0.469861 for low variability. The final tree used only this feature.
This supports synthetic-template discrimination, not successful stride-timing
measurement. No features or hyperparameters were changed after final test.

Validation: 22 unit/regression tests passed; all five saved final models reproduce
the stored test predictions; a raw-recording inference smoke check passed; SHA-256
checks confirmed all 30 source files remained unchanged.
