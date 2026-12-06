"""Model-free IMU reading and feature helpers for standing-sway analysis.

Call calculate_features on a valid standing segment/window, not on mixed
activities or minute-level snapshots. Baseline comparison is not implemented
here. Importing or running this module never generates data or trains a model.
"""
from pathlib import Path
import csv
import numpy as np

RAW_COLUMNS = ['counter_ms', 'ax_g', 'ay_g', 'az_g', 'gx_lsb', 'gy_lsb', 'gz_lsb']


def read_data(file):
    rows, invalid = [], 0
    with Path(file).open(encoding='utf-8-sig', newline='') as handle:
        reader = csv.DictReader(handle)
        if not set(RAW_COLUMNS).issubset(reader.fieldnames or []):
            raise ValueError('Missing required raw IMU columns')
        for row in reader:
            try:
                values = [float(row[name]) for name in RAW_COLUMNS]
                if not np.isfinite(values).all():
                    raise ValueError('Non-finite samples')
                rows.append(values)
            except (ValueError, TypeError):
                invalid += 1
    if len(rows) < 2:
        raise ValueError('Not enough valid samples')
    data = np.asarray(rows)
    backwards = int((np.diff(data[:, 0]) < 0).sum())
    data = data[np.argsort(data[:, 0], kind='stable')]
    keep = np.r_[True, np.diff(data[:, 0]) > 0]
    duplicates = int((~keep).sum())
    data = data[keep]
    if len(data) < 2:
        raise ValueError('Not enough unique timestamps')
    time = (data[:, 0] - data[0, 0]) / 1000
    rate = 1 / np.median(np.diff(time))
    return time, data[:, 1:4], data[:, 4:7], rate, invalid, duplicates, backwards


def calculate_features(acc, gyro):
    centered = acc - acc.mean(axis=0)
    gc = gyro - gyro.mean(axis=0)
    rms = np.sqrt(np.mean(centered**2, axis=0))
    ranges = np.ptp(acc, axis=0)
    values = {
        **{f'acc_rms_{axis}_g': float(rms[i]) for i, axis in enumerate('xyz')},
        **{f'acc_range_{axis}_g': float(ranges[i]) for i, axis in enumerate('xyz')},
        'acc_rms_total_g': float(np.sqrt(np.mean(np.sum(centered**2, axis=1)))),
        'gyro_rms_total_lsb': float(np.sqrt(np.mean(np.sum(gc**2, axis=1)))),
    }
    return {key: round(value, 6) for key, value in values.items()}
