"""Back up and perturb the original 30 turning trials in place, once.

Label-independent sensor noise and bounded transient observation disturbances.
These exploratory parameters are not measured device calibration values.
"""
import csv
import hashlib
import json
import math
import random
import shutil
from pathlib import Path

from generate_turning_30day_imu import OUTPUT_FIELDS, write_csv

BASE = Path(__file__).resolve().parent
DATA = BASE / '30day' / 'turning_stability'
BACKUP = BASE / 'backups' / 'turning_stability_before_noise'
SEED = 20261014


def augment(rows, gyro_scale, seed, disturbance_gain=1.0):
    rng = random.Random(seed)
    acc_sigma = rng.uniform(0.001, 0.004)  # g
    gyro_sigma = rng.uniform(0.15, 0.60)  # degrees/s
    center, width = rng.uniform(3.8, 5.7), rng.uniform(0.3, 0.7)
    acc_bias = [rng.uniform(-0.002, 0.002) for _ in range(3)]
    gyro_bias = [rng.uniform(-0.2, 0.2) for _ in range(3)]
    phases = [rng.uniform(0, 2 * math.pi) for _ in range(3)]
    result = []
    for raw in rows:
        row = dict(raw)
        t = float(row['elapsed_s'])
        envelope = math.exp(-0.5 * ((t - center) / width) ** 2)
        for axis, (acc, gyro) in enumerate(zip(('ax_g', 'ay_g', 'az_g'), ('gx_lsb', 'gy_lsb', 'gz_lsb'))):
            wave = math.sin(2 * math.pi * 1.5 * (t - center) + phases[axis])
            row[acc] = round(float(raw[acc]) + acc_bias[axis] + rng.gauss(0, acc_sigma)
                             + 0.003 * disturbance_gain * envelope * wave, 8)
            dps = float(raw[gyro]) * gyro_scale + gyro_bias[axis] + rng.gauss(0, gyro_sigma)
            dps += 0.5 * disturbance_gain * envelope * wave
            row[gyro] = round(dps / gyro_scale)
        row['a_mag_g'] = round(math.sqrt(sum(row[k] ** 2 for k in ('ax_g', 'ay_g', 'az_g'))), 8)
        row['g_mag_lsb'] = round(math.sqrt(sum(row[k] ** 2 for k in ('gx_lsb', 'gy_lsb', 'gz_lsb'))))
        result.append(row)
    return result, dict(seed=seed, acceleration_noise_std_g=acc_sigma,
                        gyro_noise_std_dps=gyro_sigma, acceleration_bias_g=acc_bias,
                        gyro_bias_dps=gyro_bias, disturbance_center_s=center,
                        disturbance_width_s=width, disturbance_frequency_hz=1.5,
                        disturbance_acc_amplitude_g=0.003 * disturbance_gain,
                        disturbance_gyro_amplitude_dps=0.5 * disturbance_gain)


def main():
    if BACKUP.exists() or (DATA / 'noise_augmentation.json').exists():
        raise ValueError('Backup or augmentation already exists; refusing repeated augmentation')
    with (DATA / 'turning_30day_manifest.csv').open(newline='', encoding='utf-8') as f:
        manifest = list(csv.DictReader(f))
    if len(manifest) != 30:
        raise ValueError('Expected 30 trials')
    pending, audit = [], []
    for item in manifest:
        path = DATA / item['file_name']
        with path.open(newline='', encoding='utf-8') as f:
            reader = csv.DictReader(f)
            if reader.fieldnames != OUTPUT_FIELDS:
                raise ValueError(f'Unexpected schema: {path}')
            rows = list(reader)
        transformed, parameters = augment(rows, float(item['gyro_dps_per_lsb']), SEED + int(item['day_number']))
        pending.append((path, transformed))
        audit.append(dict(file_name=path.name, original_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                          parameters=parameters))
    # Finish and verify a byte-for-byte backup before any source overwrite.
    shutil.copytree(DATA, BACKUP)
    for path in DATA.iterdir():
        if path.is_file() and path.read_bytes() != (BACKUP / path.name).read_bytes():
            raise RuntimeError('Backup verification failed')
    for (path, rows), item in zip(pending, audit):
        write_csv(path, OUTPUT_FIELDS, rows)
        item['augmented_sha256'] = hashlib.sha256(path.read_bytes()).hexdigest()
    (DATA / 'noise_augmentation.json').write_text(json.dumps(dict(seed=SEED,
        backup=str(BACKUP.relative_to(BASE)), trials=audit,
        policy='Same noise distributions for both labels; original labels and turn intervals retained.',
        limitation='Exploratory measurement perturbations, not new validated biomechanics or calibrated sensor noise.'), indent=2), encoding='utf-8')
    print('Backed up and augmented 30 trials:', DATA)


if __name__ == '__main__':
    main()
