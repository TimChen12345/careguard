"""Transform the backed-up ORIGINAL CSV waveforms, never generate replacement turns.

Time resampling, fixed sensor-frame rotation, measurement noise and variable
transients are exploratory signal augmentation, not a new physics simulation.
"""
import bisect
import csv
import hashlib
import json
import math
import random
import shutil

from augment_existing_turning import BASE, DATA, BACKUP, augment
from generate_turning_30day_imu import OUTPUT_FIELDS, write_csv

SEED = 20261015
VECTOR_FIELDS = ('ax_g', 'ay_g', 'az_g', 'gx_lsb', 'gy_lsb', 'gz_lsb')


def read(path):
    with path.open(newline='', encoding='utf-8') as f:
        return list(csv.DictReader(f))


def rotate(vector, angles):
    x, y, z = vector
    a, b, c = angles
    y, z = y*math.cos(a)-z*math.sin(a), y*math.sin(a)+z*math.cos(a)
    x, z = x*math.cos(b)+z*math.sin(b), -x*math.sin(b)+z*math.cos(b)
    return (x*math.cos(c)-y*math.sin(c), x*math.sin(c)+y*math.cos(c), z)


def time_map(t, start, old_end, new_end, end):
    if t < start:
        return t, 1.0
    if t <= new_end:
        rate = (old_end-start)/(new_end-start)
        return start+(t-start)*rate, rate
    rate = (end-old_end)/(end-new_end)
    return old_end+(t-new_end)*rate, rate


def transform(rows, metadata, seed):
    rng = random.Random(seed)
    start, old_end = float(metadata['turning_start_s']), float(metadata['turning_end_s'])
    duration = round(rng.uniform(1.6, 4.5)*50)/50
    new_end = start+duration
    angles = [math.radians(rng.uniform(-15, 15)) for _ in range(3)]
    gain = rng.uniform(0.3, 2.0)
    times = [float(r['elapsed_s']) for r in rows]
    values = [[float(r[k]) for k in VECTOR_FIELDS] for r in rows]
    warped = []
    for raw, t in zip(rows, times):
        source_t, rate = time_map(t, start, old_end, new_end, times[-1])
        j = min(max(bisect.bisect_right(times, source_t)-1, 0), len(times)-2)
        weight = (source_t-times[j])/(times[j+1]-times[j])
        v = [a+(b-a)*weight for a,b in zip(values[j], values[j+1])]
        # d(theta)/dt changes inversely with duration to retain integrated turn.
        acc = rotate(v[:3], angles)
        gyro = rotate([x*rate for x in v[3:]], angles)
        warped.append(dict(raw, **dict(zip(VECTOR_FIELDS, acc+gyro))))
    result, noise = augment(warped, float(metadata['gyro_dps_per_lsb']), seed+100000,
                            disturbance_gain=gain)
    return result, dict(seed=seed, original_turning_end_s=old_end,
                       turning_start_s=start, turning_end_s=new_end,
                       duration_s=duration, mounting_angles_rad=angles,
                       disturbance_gain=gain, noise=noise)


def main():
    if (DATA / 'transform_augmentation.json').exists():
        raise ValueError('Already transformed; refusing to compound changes')
    previous = BASE / 'backups' / 'turning_stability_noise_only'
    recovering = previous.exists()
    config = json.loads((BACKUP / 'generation_config.json').read_text(encoding='utf-8'))
    original = read(BACKUP / 'turning_30day_manifest.csv')
    noise_audit = json.loads((DATA / 'noise_augmentation.json').read_text(encoding='utf-8'))
    expected = {r['file_name']: r['original_sha256'] for r in noise_audit['trials']}
    pending, audit = [], []
    for meta in original:
        path = BACKUP / meta['file_name']
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        if digest != expected[path.name]:
            raise ValueError('Original backup checksum mismatch')
        rows, parameters = transform(read(path), meta, SEED+int(meta['day_number']))
        pending.append((meta['file_name'], rows))
        audit.append(dict(file_name=path.name, original_sha256=digest, parameters=parameters))
        meta['turning_end_s'] = parameters['turning_end_s']
        meta['sensor_orientation'] = 'original sensor frame with constant XYZ mounting rotation; see transform_augmentation.json'
        meta['source_method'] += ' + original-CSV time warp, mounting rotation and measurement perturbation'
    if not recovering:
        shutil.copytree(DATA, previous)
        for path in DATA.iterdir():
            if path.is_file() and path.read_bytes() != (previous / path.name).read_bytes():
                raise RuntimeError('Previous-state backup verification failed')
    else:
        for record in noise_audit['trials']:
            if hashlib.sha256((previous / record['file_name']).read_bytes()).hexdigest() != record['augmented_sha256']:
                raise RuntimeError('Recovery backup mismatch')
    for (name, rows), record in zip(pending, audit):
        write_csv(DATA / name, OUTPUT_FIELDS, rows)
        record['augmented_sha256'] = hashlib.sha256((DATA / name).read_bytes()).hexdigest()
    write_csv(DATA / 'turning_30day_manifest.csv', list(original[0]), original)
    config['turning_end_s'] = 'per trial: see turning_30day_manifest.csv'
    config['augmentation'] = 'transform_augmentation.json'
    config['limitations'].append('Time-warped acceleration is an observation approximation, not force-recomputed biomechanics. Labels inherit original synthetic protocols.')
    (DATA / 'generation_config.json').write_text(json.dumps(config, indent=2), encoding='utf-8')
    # Keep the four-indicator index consistent with the updated turning intervals.
    index_path = DATA.parent / 'all_indicators_30day_manifest.csv'
    if not (previous / index_path.name).exists():
        shutil.copy2(index_path, previous / index_path.name)
    index = read(index_path)
    lookup = {int(m['day_number']):m for m in original}
    for item in index:
        if item['indicator'] == 'turning_stability':
            meta = lookup[int(item['day_number'])]
            item['action_end_s'] = meta['turning_end_s']
            item['sensor_orientation'] = meta['sensor_orientation']
            item['source_method'] = meta['source_method']
    write_csv(index_path, list(index[0]), index)
    # Retain history but explicitly prevent stale noise-only provenance confusion.
    noise_audit['status'] = 'superseded; hashes refer to backups/turning_stability_noise_only'
    (DATA / 'noise_augmentation.json').write_text(json.dumps(noise_audit, indent=2), encoding='utf-8')
    (DATA / 'transform_augmentation.json').write_text(json.dumps(dict(seed=SEED, trials=audit,
        source='backups/turning_stability_before_noise',
        policy='Identical parameter distributions across labels; fixed before evaluation.',
        limitation='Original synthetic protocol labels; shared source templates. No independent-source validation.'), indent=2), encoding='utf-8')
    print('Transformed 30 original recordings in', DATA)


if __name__ == '__main__':
    main()
