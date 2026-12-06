# Stride synthetic data: current revision V3

The 30 `day_*_stride_*.csv` files in this directory now contain the **V3 timing
observation revision**, not the original constant-peak-timing signals. This is
synthetic data development, not alteration of real measurements.

During the raw-data revision, only this directory was changed. The other three
indicator datasets, shared manifest and existing peak detector remain unchanged.
The subsequent user-authorized retraining replaced the active stride experiment
with V3 results after archiving the V1 experiment. The parent manifest's filenames, dates, condition labels, row counts
and 50 Hz rate still apply. Its original `source_method` is incomplete for these
revised files: use `timing_variation_v3/plan.json` as the additional provenance.
Running the shared original generator again would replace these changes with V1.

## Why the original CV was effectively zero

The original magnitude waveform had two recurring smoothed maxima per one-second
base cycle, near 0.26 and 0.72 seconds. Their 0.46-second separation was below the
existing detector's 24-sample (0.48-second) minimum peak distance. It consistently
kept the stronger maximum near 0.72+k seconds. Therefore step intervals became
exactly 1 second, and stride intervals exactly 2 seconds, regardless of the small
label-dependent gait observation modulation added by the original generator.

The first local attempt (V2) warped only the dominant one-second landmarks. It
sometimes moved secondary peaks across the refractory limit, producing inconsistent
extra detections and inflated CV. Its script, plan, report and original inputs are
retained locally under the Git-ignored `timing_variation_v2/` directory. The
redundant transformed CSV ZIP was removed. This attempt is **not** the current
dataset and should not be used for model training; it is not required to verify V3.

## Current change

V3 starts from the archived original data, retains both original waveform maxima
per base cycle, and uses a smooth monotone time map to move them to 28 intended
waveform events across a 20-second recording. Mean interior event spacing is
0.7 seconds (~86 events/minute; ~1.4-second stride proxy), with bounded variation.
The first 14 seconds of the source waveform are stretched to cover the new
20-second signal. No extrapolated source samples are used.

The 27 interval perturbations have AR(1) coefficient 0.35 and a fixed per-file seed.
Low/high nominal step-interval CV ranges are 2–4% and 6–10%, respectively.
Draws are centred, scaled and clipped before making intervals; the resulting
construction-marker stride CV is reported separately from nominal step CV.
These ranges are **heuristic synthetic stress levels**, not clinical thresholds,
and are deliberately conditional on the existing low/high labels. There was no
classifier training, accuracy targeting or label adjustment in this change.

The same observation-time map is applied to all six sensor axes, then acceleration
and gyroscope magnitudes are recalculated from their axes. Original units are
retained (acceleration g; gyro LSB, 0.06103515625 degrees/s per LSB). Gyro is rounded
to integer LSB. Timestamps, row counts, file names and class labels are unchanged.
This is signal-space augmentation: it does **not** solve new OpenSim dynamics or
rescale angular velocity by the time-map derivative. Do not interpret it as a
new physically validated gait simulation.

## Research basis and boundaries

- [Rantalainen et al., 2020](https://pmc.ncbi.nlm.nih.gov/articles/PMC7287584/)
  defines variability through stride-duration SD and CV. Its Table 1 reports
  force-plate CV around 1.8% and IMU-dependent estimates; the values are contextual
  evidence for nonzero variation, not cutoffs adopted by this generator.
- [PhysioNet long-term gait dynamics](https://physionet.org/content/umwdb/1.0.0/)
  documents temporal dependence in stride intervals. Our short AR(1) sequence
  does not reproduce the reported long-range/fractal dynamics. No subject data
  were downloaded, copied or represented as this dataset.
- [SciPy PCHIP](https://docs.scipy.org/doc/scipy/reference/generated/scipy.interpolate.PchipInterpolator.html)
  supplies monotonic shape-preserving interpolation for the observation-time map.

The stored construction markers are waveform phase landmarks, **not independently
measured foot contacts**. Matching them checks that the intended time variation
survives sampling and peak detection. It does not establish real gait validity.
Signal QA across the 30 records informed this dataset revision. A future 18/6/6
classifier split remains a same-generator benchmark, not untouched external
validation. No data were selected or regenerated according to classifier scores.

## Recorded result with the unchanged detector

| Condition | Before stride CV | Revised range | Revised mean |
|---|---:|---:|---:|
| Low variability (15 trials) | effectively 0% | 1.76–3.23% | 2.45% |
| High variability (15 trials) | effectively 0% | 4.75–8.76% | 7.04% |

Detailed per-file measurements are in
`timing_variation_v3/before_after_metrics.csv`; construction parameters and source
hashes are in `timing_variation_v3/plan.json`. The fixed 3–19 s steady-state trim
and original peak detection parameters were used unchanged.

Days 24 and 30 each contain one additional detected peak at 19.76 seconds.
Both lie outside the existing 3–19 s metric interval and do not affect the
reported stride CV. They are retained and disclosed, not removed by tuning.
All construction events in that fixed analysis interval are recovered within
0.04 seconds. This timing tolerance is a signal QA check, not clinical accuracy.

## Reproduction and existing model results

From the repository root:

```bash
.venv/bin/python Data/Simulation/imu_data/opensim_moco/30day/stride_variability/timing_variation_v3/revise_timing.py verify
.venv/bin/python -m unittest discover -s Data/Simulation/imu_data/opensim_moco/30day/stride_variability/timing_variation_v3 -p 'test_*.py' -v
```

`verify` reproduces every current CSV byte-for-byte from the archived originals
and frozen time map. `prepare` and `apply` refuse to overwrite completed artifacts.
The V1 CSVs required to verify current data are retained byte-for-byte in
`timing_variation_v3/original_csvs.zip`; hashes are checked before use. Include this
archive in Git with the V3 script, plan, checks, chart and README. V2 history stays
local; its removed transformed ZIP can be regenerated from its original archive
and recorded transformation if needed.

**Current `Training_Model/Stride variability/synthetic_30day/` results now describe
V3**, following user-authorized replacement and retraining. Feature extraction,
training-only 3-fold CV, validation selection and final test were rerun using the
same 18/6/6 day split and model grids. The active experiment now uses six compact features and compares them with the
previous eight-feature V3 run. The selected model is the depth-1 decision tree.
Test days have been used before; current scores are reused-test comparisons. V1 features, models, reports and source-code snapshots remain under
`Training_Model/Stride variability/backups/original_v1/` (local, Git-ignored;
not required to train or run the current V3 models).

The immutable revision plans contain historical statements about preserving the
old active results. Those statements describe the state at data-revision time;
this section records the subsequent replacement. Consult each experiment's
protocol and raw-source hashes to identify its dataset version.
