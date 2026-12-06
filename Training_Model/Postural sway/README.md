# Postural Sway Intensity and Baseline Comparison

Model-free analysis of acceleration variation during confirmed standing.

The implementation provides two separate results:

- Low, Medium or High intensity for an individual standing window.
- A daily representative RMS value compared with a historical reference.

No trained model, PyTorch or GPU is required.

## Standing Window Calculation

Input acceleration must contain XYZ values in g. Timestamps must use seconds
on a consistent clock.

For each axis, subtract the window mean, then calculate:

```text
RMS = sqrt(mean(centred_x² + centred_y² + centred_z²))
```

The default window is 10 seconds at 50 Hz. Historical extraction advances
five seconds between windows.

Example intensity thresholds are:

| Acceleration RMS | Intensity |
|------------------|-----------|
| Below 0.03 g | Low |
| At least 0.03 g and below 0.06 g | Medium |
| At least 0.06 g | High |

Thresholds are configurable engineering settings, not validated clinical
cut-offs. RMS measures acceleration variation, not displacement or fall risk.

```python
from sway_intensity import calculate_window

result = calculate_window(
    time_s,
    acceleration_g,
    start_s=0.0,
    known_standing=True,
    low_threshold_g=0.03,
    high_threshold_g=0.06,
    sample_hz=50.0,
    window_s=10.0,
)
```

The caller must confirm standing throughout the requested window. The
algorithm does not detect standing or recover missing high-frequency data
from minute-level records.

## Quality Handling

A window requires finite values, strictly increasing timestamps, adequate
boundary coverage, at least 95% of expected samples, no gap exceeding 2.5
sampling intervals, and a median rate within ±5% of the configured rate.

Results contain:

- `window_start_s`, `window_end_s` and `samples`
- `status` and `reason`
- `rms_g` and `level`

An unassessable window has no intensity or RMS result. Missing data must not
be represented as zero or Low.

## Daily and Historical Reference

The daily representative value is the median RMS across valid windows.
The historical reference is the median of eligible daily representative
values within the preceding configured calendar window.

```text
difference_g = current daily RMS − historical reference RMS

relative_change_percent =
    difference_g / historical reference RMS × 100
```

Each eligible historical date contributes one daily value. The current date
and future dates are excluded from the reference. Reports must share the
same subject, source type, protocol and processing metadata.

A valid day currently means a date with at least one valid window; it does
not imply full-day monitoring. Minimum valid-day requirements are configurable.

The comparison returns `insufficient_baseline` when history is inadequate,
or `current_data_unavailable` when the current date lacks valid results.
A zero reference produces no percentage change.

Intensity and relative change are different outputs. Medium intensity does
not necessarily mean an increase over the individual's reference.

## Packaged Simulation

The demonstration is stored under:

```text
results/baseline/
```

It contains 30 reference recordings dated September 1–30, 2026, and three
separate current scenarios dated October 1, 2026.

Reference conditions are deliberately balanced: ten Low, ten Medium and ten
High construction conditions. Each recording is 20 seconds at 50 Hz, with
1,001 samples including both endpoints.

The signals reuse the existing OpenSim/Moco base cycle and sway observation
formula. The Medium extension uses a three-degree roll amplitude between the
existing 1.5-degree and five-degree construction settings.

The reference represents a balanced engineering demonstration, not a
clinically normal person or a natural distribution of everyday activity.

```text
results/baseline/
├── raw/
│   ├── baseline/
│   └── current/
├── baseline_inputs/
├── scenarios/
│   ├── low_sway/
│   │   ├── inputs/
│   │   └── comparison_20261001.json
│   ├── medium_sway/
│   │   ├── inputs/
│   │   └── comparison_20261001.json
│   └── high_sway/
│       ├── inputs/
│       └── comparison_20261001.json
├── manifest.csv
├── generation_manifest.json
└── summary.json
```

Each scenario contains its own current report and copies of the same 30
reference reports. Do not combine the three scenario input directories:
their reference reports would be duplicated.

Seeds, parameters, source hashes and the one-off generation script source
are retained in `generation_manifest.json`. Analysis does not execute that
embedded source.

## Recalculate a Scenario

Run from the repository root:

```powershell
.\.venv\Scripts\python.exe -B "Training_Model/Postural sway/sway_baseline.py" `
  --reports-dir "Training_Model/Postural sway/results/baseline/scenarios/medium_sway/inputs" `
  --current-date "2026-10-01" `
  --lookback-days 30 `
  --minimum-days 30 `
  --output "Training_Model/Postural sway/results/medium_baseline_check.json"
```

Existing output files are not overwritten.

The packaged reference median is approximately 0.046462 g. Demonstration
current medians are approximately 0.023294 g, 0.046458 g and 0.077373 g for
Low, Medium and High respectively. These are constructed examples, not
independent accuracy estimates.

## Interpretation

- Higher intensity is not automatically clinical instability.
- A percentage increase is not a percentage increase in fall risk.
- Thirty reference dates represent thirty short tests, not 30 days of
  continuous monitoring.
- Overlapping window support is merged within each recording. Support summed
  across recordings is not necessarily deduplicated wall-clock coverage.
- Signals share generator templates despite different noise seeds.
- Synthetic fixture consistency does not establish real-person validity.
- Sensor location, units and assessment protocol must remain comparable.

Database import and setup: see the root README and database/README.md.
