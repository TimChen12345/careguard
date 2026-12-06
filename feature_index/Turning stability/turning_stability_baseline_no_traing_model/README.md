# Chest-Mounted 6-Axis IMU Turning Stability Analysis

This package implements a personal-baseline turning stability pipeline without a neural network.

The pipeline accepts two monthly archives:

- `baseline_month.zip`: continuous 6-axis IMU recordings collected during the person's normal period.
- `current_month.zip`: continuous recordings from the month being evaluated.

It automatically:

1. reads tri-axial acceleration and angular velocity;
2. resamples mildly irregular timestamps to 30 Hz;
3. detects the start and end of each turn;
4. extracts efficiency, smoothness, and body-control features;
5. matches current turns with the same direction and angle range in the personal baseline;
6. produces a 0–100 stability score relative to that baseline.

## Package contents

See `docs/ADDED_METRICS_AND_BASELINE.md` for the new pause metrics, grouped duration
CV, descriptive baseline comparisons, and the generated September 2026 synthetic
normal-activity baseline. Its raw data and extracted numerical results are under
`data/normal_baseline_2026_09/`. Current-month comparison still requires current data.

- `docs/METRICS_AND_ALGORITHM.md`: feature definitions, equations, and scoring logic.
- `docs/DATA_FORMAT_AND_WORKFLOW.md`: input requirements and operating steps.
- `docs/EXAMPLE_RESULT.md`: result from the current simulated dataset.
- `code/compare_month_zips.py`: end-to-end comparison of two raw monthly ZIP archives.
- `code/turning_stability/`: signal preparation, turn detection, and feature extraction.
- `code/monthly_score.py`: robust personal-baseline scoring.

## Quick start

Install the dependency:

```bash
python3 -m pip install -r requirements.txt
```

Run the comparison:

```bash
python3 code/compare_month_zips.py \
  --baseline-zip baseline_month.zip \
  --current-zip current_month.zip \
  --output-dir results
```

The output directory contains:

- `baseline_turn_features.csv`: one feature row per detected baseline turn.
- `current_turn_features.csv`: one feature row per detected current turn.
- `turning_stability_result.json`: overall score, group scores, dimension deviations, and data-quality information.

## Important limitation

The score measures deviation from the individual's own normal state. It is not a diagnosis, a clinically validated fall-risk probability, or a replacement for clinical assessment. Thresholds and weights must be validated using longitudinal data from real older adults.

Database import and setup: see the root README and database/README.md.
