# Stride variability: synthetic 30-day classification

> The previous-calendar-month personal comparison for step time and optional
> trusted-source step length is documented separately in
> [`STRIDE_BASELINE.md`](STRIDE_BASELINE.md). It is intentionally independent
> from the low/high synthetic-condition classifier below.

This experiment predicts `low_variability` / `high_variability` from the
**condition** field in the shared 30-day manifest. The common
`label=stride_variability` field is not the classification target.
The existing real-recording stride detector and its outputs are unchanged.

## Data and frozen protocol

- 30 timing-revised V3 source CSV recordings under
  `Data/Simulation/imu_data/opensim_moco/30day/stride_variability/`.
- Each is 20 seconds at 50 Hz (1,001 samples including both endpoints).
- One recording is one feature row; no additional augmentation or overlapping windows during training. Raw files already contain the V3 observation-time revision.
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

Six model inputs, in saved order:

1. `mean_stride_time_s`: mean two-event stride interval, seconds.
2. `stride_time_cv_percent`: population SD / mean × 100, percent.
3. `stride_time_iqr_over_median`: (75th − 25th percentile) / median, unitless.
4. `stride_time_rmssd_over_mean`: RMS successive-stride difference / mean, unitless.
   Successive differences are computed within each presumed foot's parity sequence,
   then pooled; overlapping left/right intervals are not differenced directly.
   Foot assignment is an alternating-peak assumption, not verified laterality.
5. `acc_autocorrelation_peak`: normalized peak at lags 0.34–2.0 seconds.
6. `acc_dominant_band_fraction`: energy within ±0.15 Hz of the dominant 0.5–3 Hz
   peak, divided by 0.1–10 Hz energy (Hann window).

The original eight features remain in the exported dataset for analysis and
comparison. They are not all passed to the compact model. The two new normalized
features are ratios, not percentages. `recording_metrics.csv` reports mean and SD
of step/stride times, stride CV, valid interval count, full/analysis duration and
quality. The 20-second recording uses a fixed 16-second analysis interval.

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
- `model_dataset.csv`: all extracted features and provenance; separate train/validation/test CSVs.
- `recording_metrics.csv`: per-recording timing indicators and quality.
- `construction_consistency.csv` / `.json`: constructed-event timing MAE, extra/missed
  counts and absolute CV differences in percentage points, for full and steady intervals.
- `feature_set_comparison.csv`, `original8_reference.json`: same-data eight-feature
  reference and six-feature comparison, including CV/validation/reused-test scores.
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

## Interpretation and current data revision

The active `synthetic_30day/` experiment uses V3 signals and **compact6** model
inputs. The V3 original-eight run and code are archived locally (Git-ignored) at
`backups/v3_original8/`. Its report, selection, split/source hashes and CV summary
are preserved in the committed `original8_reference.json` for comparison.
Earlier constant-timing V1 history is in `backups/original_v1/`.

Both feature sets use identical V3 raw files, 18/6/6 splits, CV seed and candidate
parameter grids. The original-eight scores are reused from that completed run,
not retrained after inspecting the six-feature test results. The comparison
command verifies matching source hashes, splits and training protocol:

```bash
.venv/bin/python "Training_Model/Stride variability/train_stride.py" compare --reference "Training_Model/Stride variability/synthetic_30day/original8_reference.json"
```

**Days 25–30 have been used in prior experiments.** The reported test scores are
same-generator, reused-test comparisons, not independent final confirmation.
Neither feature selection nor the current winner is selected using these scores.
Future claims of improvement require independent data fixed before further tuning.
V3 construction itself used all-record signal QA and deliberately label-dependent
timing parameters. This is synthetic-condition classification, not fall risk or
clinical stride measurement validation.

Construction checks use waveform phase markers, not independently measured foot
contacts. The 0.04-second matching tolerance accounts for 50 Hz sampling and peak
smoothing. Both full-recording and fixed 3–19 second results are reported, exposing
rather than hiding endpoint extras. Numeric CV error is in percentage points.


Database import and setup: see the root README and database/README.md.
