# Real IMU classification analysis

The recording inventory, protocol timelines, annotation readiness, and
provisional expanded-data splits are documented in
[`protocol_manifest.csv`](protocol_manifest.csv) and
[`PROTOCOL_MANIFEST.md`](PROTOCOL_MANIFEST.md).

`analyze_real_imu.py` processes the recordings in `imu_logs/`, calls the
English model implementations in `model/`, and writes reproducible outputs
to `model/analysis_results/`.

The analysis performs the following steps:

1. Reads the 16-file baseline, or 25 annotation-ready recordings when
   `--dataset-scope expanded_ready` is selected, and uses `counter_ms` as the
   time base. Ambiguous protocols are skipped with a warning.
2. Creates five protocol labels: `WALKING`, `STANDING`, `SITTING`,
   `SIT_TO_STAND`, and `STAND_TO_SIT`.
3. Creates 2-second windows with a 1-second step and extracts 80 fixed
   features from the accelerometer and gyroscope channels.
4. Splits complete files into train, validation, and test sets. Windows from
   the same file never cross a split boundary.
5. Trains a NumPy MLP neural network and a NumPy random forest using the same
   split and reports accuracy, precision, recall, F1, and confusion matrices.
6. Calculates test-set stride-time variability and transition-behaviour
   features. Model transition coverage is reported next to the reference
   protocol measurements.
The model source files are grouped in `model/`:

- `model/neural_network_model.py`
- `model/random_forest_model.py`
- `model/analysis_results/`

## Run

From the project root, run this with a Python environment that has NumPy:

```powershell
python Data\Real\IMU\analyze_real_imu.py
```

In the Codex desktop environment the bundled runtime can be used directly:

```powershell
& 'C:/home/USER' `
  'Data\Real\IMU\analyze_real_imu.py'
```

Useful options are `--epochs`, `--trees`, `--window-seconds`, and
`--stride-seconds`.

The default `--dataset-scope original` preserves the reproducible 16-file
baseline. Use `--dataset-scope expanded_ready` to add the nine reliably
labelled quiet-standing and walking recordings selected by
`protocol_manifest.csv`. Repeated sit-to-stand and turning files remain
excluded until their event boundaries are confirmed.

Inactivity duration is now maintained separately as a rule-based feature in
[`feature_index/Inactivity duration`](../../../feature_index/Inactivity%20duration/README.md).

## Important interpretation limits

The stride metric is a chest-IMU stride-time proxy based on acceleration-
magnitude events. It is not a validated heel-strike detector. Gyroscope
values remain in raw LSB because the CSV files do not include the sensor's
gyro sensitivity or full-scale-range metadata. The protocol boundaries are
initial filename-derived labels and should be visually checked before being
used in a report or publication. The expanded-ready scope has 25 recordings,
but the recording suffixes are not confirmed participant identifiers. All
results remain pilot recording-level results rather than population-level
performance estimates.
