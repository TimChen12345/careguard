"""Conservative v2 pilot. Old stage outputs are retained as historical results.

Run: python revised_pipeline.py --output-dir revised_v2
Resume interrupted runs with the same command plus --resume.
Full-trial intervals remain provisional, not validated turn boundaries.

The optional ``synthetic_30day`` source reads the OpenSim/Moco daily turning
trials using their manifest-confirmed turning intervals. Its outputs should be
treated as a synthetic benchmark, not as evidence of real-world generalisation.
"""
import argparse
import csv
import hashlib
import json
import math
from pathlib import Path

import torch

from audit_turning_data import build_recording_inputs, convert_folder_recording, infer_label, safe_name
from extract_turning_features import feature_row
from pytorch_model import TurningStabilityMLP
from train_decision_tree import fit_tree, predict_tree, classification_metrics

BASE = Path(__file__).resolve().parent
ROOT = BASE.parents[1]
SYNTHETIC_DEFAULT_ROOT = ROOT / 'Data/Simulation/imu_data/opensim_moco/30day/turning_stability'
# Keep existing interpretable candidates, excluding acquisition metadata and
# the duplicated magnitude RMS. Counts/angles remain signal proxies only.
FEATURES = [
    'interval_duration_s', 'peak_gyro_magnitude_dps',
    'mean_gyro_magnitude_dps', 'gyro_magnitude_std_dps',
    'gyro_magnitude_q25_dps', 'gyro_magnitude_q75_dps',
    'dominant_signed_angle_proxy_deg', 'dominant_absolute_angle_proxy_deg',
    'dominant_peak_count', 'dominant_direction_change_count',
    'acceleration_magnitude_std_g', 'gyro_rate_change_rms_dps_per_s',
    'low_gyro_fraction',
]
CLASSES = ['stable', 'unstable']


def save_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')


def save_csv(path, rows):
    with path.open('w', newline='', encoding='utf-8') as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def read_csv(path):
    with path.open('r', newline='', encoding='utf-8-sig') as handle:
        return list(csv.DictReader(handle))


def prepare_real():
    dataset, audit = [], []
    data_root = ROOT / 'Data/Real/IMU/imu_logs/Turing_Stability_Data'
    for name, source, metadata_path, fmt in build_recording_inputs(data_root):
        label, _ = infer_label(name)
        item = dict(trial_id=safe_name(name) + ('__samples' if fmt == 'samples_csv' else '__legacy'),
                    label=label, source=str(source.relative_to(ROOT)),
                    source_sha256=hashlib.sha256(source.read_bytes()).hexdigest())
        if fmt == 'legacy_csv':
            item['status'] = 'excluded_unverified_gyro_scale'
            audit.append(item)
            continue
        meta = json.loads(metadata_path.read_text(encoding='utf-8'))
        device = meta['device']
        for field in ('accel_g_per_lsb', 'gyro_dps_per_lsb'):
            if not math.isfinite(device[field]) or device[field] <= 0:
                raise ValueError(f'Invalid scale: {name} {field}')
        with source.open(encoding='utf-8-sig') as handle:
            raw = list(csv.DictReader(handle))
        t = [float(r['device_timestamp_us']) for r in raw]
        if any(b <= a for a, b in zip(t, t[1:])):
            raise ValueError(f'Non-monotonic raw timestamps: {name}')
        signal, conversion = convert_folder_recording(source, meta)
        if conversion['invalid_value_rows']:
            raise ValueError(f'Invalid sensor samples: {name}')
        delta = sorted(b['time_s'] - a['time_s'] for a, b in zip(signal, signal[1:]))
        median_dt = delta[len(delta)//2]
        if max(delta) > 1.5 * median_dt:
            raise ValueError(f'Timing gap: {name}')
        item.update(session_id=meta.get('session_id'), gyro_dps_per_lsb=device['gyro_dps_per_lsb'],
                    metadata_sha256=hashlib.sha256(metadata_path.read_bytes()).hexdigest(),
                    label_source='filename_protocol_label_not_independent_observation')
        if label == 'no_turn':
            item['status'] = 'reserved_control'
        elif label in CLASSES:
            _, features = feature_row(dict(trial_id=item['trial_id'], label=label,
                                           source_format=fmt, sample_rate_hz=1/median_dt), signal)
            item.update(status='included_provisional_full_trial', start_s=signal[0]['time_s'],
                        end_s=signal[-1]['time_s'], dominant_axis=features['dominant_gyro_axis'])
            dataset.append(dict(trial_id=item['trial_id'], label=label,
                                **{f: features[f] for f in FEATURES}))
        else:
            raise ValueError(f'Unknown label: {name}')
        audit.append(item)
    return sorted(dataset, key=lambda r: r['trial_id']), audit


def prepare_synthetic(data_root):
    """Prepare one feature vector per manifest-defined synthetic daily trial."""

    manifest_path = data_root / 'turning_30day_manifest.csv'
    if not manifest_path.is_file():
        raise FileNotFoundError(f'Synthetic 30-day manifest not found: {manifest_path}')

    dataset, audit = [], []
    for manifest in read_csv(manifest_path):
        label = manifest.get('label', '')
        if label not in CLASSES:
            raise ValueError(f'Unexpected synthetic label: {label}')
        source = data_root / manifest['file_name']
        if not source.is_file():
            raise FileNotFoundError(f'Synthetic trial not found: {source}')
        scale = float(manifest['gyro_dps_per_lsb'])
        sample_rate = float(manifest['sample_rate_hz'])
        start_s = float(manifest['turning_start_s'])
        end_s = float(manifest['turning_end_s'])
        signal = []
        for raw in read_csv(source):
            elapsed = float(raw['elapsed_s'])
            if elapsed < start_s - 1e-9 or elapsed > end_s + 1e-9:
                continue
            gx_dps = float(raw['gx_lsb']) * scale
            gy_dps = float(raw['gy_lsb']) * scale
            gz_dps = float(raw['gz_lsb']) * scale
            signal.append({
                'time_s': elapsed - start_s,
                'ax_g': float(raw['ax_g']),
                'ay_g': float(raw['ay_g']),
                'az_g': float(raw['az_g']),
                'a_mag_g': float(raw['a_mag_g']),
                'gx_dps': gx_dps,
                'gy_dps': gy_dps,
                'gz_dps': gz_dps,
                'g_mag_dps': math.sqrt(gx_dps ** 2 + gy_dps ** 2 + gz_dps ** 2),
            })
        if len(signal) < 3:
            raise ValueError(f'Synthetic trial has too few turning samples: {source}')

        direction = manifest['turn_direction']
        trial_id = f"synthetic_day_{int(manifest['day_number']):02d}_{direction}"
        _, features = feature_row(
            dict(
                trial_id=trial_id,
                label=label,
                source_format='simulation_csv',
                sample_rate_hz=sample_rate,
            ),
            signal,
        )
        dataset.append(dict(
            trial_id=trial_id,
            label=label,
            **{feature: features[feature] for feature in FEATURES},
        ))
        audit.append(dict(
            trial_id=trial_id,
            label=label,
            source=str(source.relative_to(ROOT)),
            source_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),
            source_format='simulation_csv',
            date=manifest['date'],
            unstable_type=manifest.get('unstable_type', ''),
            turn_direction=direction,
            turn_angle_deg=float(manifest['turn_angle_deg']),
            turning_start_s=start_s,
            turning_end_s=end_s,
            sample_rate_hz=sample_rate,
            sample_count=len(signal),
            status='included_synthetic_manifest_interval',
            interval_policy='manifest_confirmed_turning_interval',
        ))

    if len(dataset) != 30:
        raise ValueError(f'Expected 30 synthetic trials, found {len(dataset)}')
    if any(sum(row['label'] == label for row in dataset) < 2 for label in CLASSES):
        raise ValueError('Synthetic data must contain at least two trials per class')
    return sorted(dataset, key=lambda r: r['trial_id']), sorted(audit, key=lambda r: r['trial_id'])


def prepare(source='real', data_root=None):
    if source == 'real':
        return prepare_real()
    if source == 'synthetic_30day':
        return prepare_synthetic(data_root or SYNTHETIC_DEFAULT_ROOT)
    raise ValueError(f'Unknown data source: {source}')


def train_nn(raw_x, labels, context, path, epochs=1200, resume=False):
    """Full-batch SGD, with atomic checkpoint writes every 100 epochs."""
    torch.manual_seed(42)
    x = torch.tensor(raw_x, dtype=torch.float32)
    means, scales = x.mean(0), x.std(0, unbiased=False)
    scales = torch.where(scales == 0, torch.ones_like(scales), scales)
    x = (x-means)/scales
    y = torch.tensor(labels, dtype=torch.float32).reshape(-1, 1)
    model = TurningStabilityMLP(len(FEATURES), 8)
    optimizer = torch.optim.SGD(model.parameters(), lr=0.03, weight_decay=0.001)
    start, history = 0, []
    if resume and path.exists():
        saved = torch.load(path, weights_only=True)
        if saved['context'] != context or saved['feature_names'] != FEATURES:
            raise ValueError('Resume checkpoint data/config mismatch')
        if saved['epoch'] > epochs:
            raise ValueError('Target epoch precedes saved epoch')
        model.load_state_dict(saved['model_state_dict'])
        optimizer.load_state_dict(saved['optimizer_state_dict'])
        torch.set_rng_state(saved['rng_state'])
        start, history = saved['epoch'], saved['training_history']
        assert saved['scaler'] == dict(means=means.tolist(), scales=scales.tolist())
    path.parent.mkdir(parents=True, exist_ok=True)
    for epoch in range(start+1, epochs+1):
        optimizer.zero_grad()
        loss = torch.nn.functional.binary_cross_entropy_with_logits(model(x), y)
        if not torch.isfinite(loss):
            raise ValueError('Nonfinite training loss')
        loss.backward()
        optimizer.step()
        if epoch % 100 == 0 or epoch == epochs:
            with torch.no_grad():
                current_loss = torch.nn.functional.binary_cross_entropy_with_logits(model(x), y).item()
            history.append(dict(epoch=epoch, training_bce=current_loss))
            checkpoint = dict(model_state_dict=model.state_dict(), optimizer_state_dict=optimizer.state_dict(),
                              rng_state=torch.get_rng_state(), epoch=epoch, training_history=history,
                              scaler=dict(means=means.tolist(), scales=scales.tolist()),
                              feature_names=FEATURES, classes=CLASSES, hidden_size=8,
                              context=context, backend='pytorch', seed=42,
                              optimizer='SGD', learning_rate=0.03, weight_decay=0.001,
                              torch_version=str(torch.__version__))
            temporary = path.with_suffix('.tmp')
            torch.save(checkpoint, temporary)
            temporary.replace(path)
    model.eval()
    return model, means, scales


def run(output, resume=False, source='real', data_root=None):
    output.mkdir(parents=True, exist_ok=True)
    dataset, audit = prepare(source, data_root)
    if len(dataset) < 3 or any(sum(r['label']==c for r in dataset)<2 for c in CLASSES):
        raise ValueError('Need at least two complete trials per class')
    signature = hashlib.sha256(json.dumps(dict(dataset=dataset, audit=audit), sort_keys=True).encode()).hexdigest()
    save_json(output/'data_review.json', audit)
    save_csv(output/'model_dataset.csv', dataset)
    predictions, splits = [], []
    for held in range(len(dataset)+1):
        final = held == len(dataset)
        name = 'final_model' if final else f'trial_{held+1:02d}_out'
        train = [r for i,r in enumerate(dataset) if final or i != held]
        test = [] if final else [dataset[held]]
        context = dict(data_sha256=signature, train_ids=[r['trial_id'] for r in train],
                       test_ids=[r['trial_id'] for r in test], interval_policy='provisional_full_trial')
        x = [[r[f] for f in FEATURES] for r in train]
        y = [CLASSES.index(r['label']) for r in train]
        tree = fit_tree(x,y,FEATURES,3,1)
        save_json(output/'decision_tree'/f'{name}.json', dict(
                  model_type='cart_decision_tree', purpose='checkpoint', tree=tree,
                  context=context, feature_names=FEATURES, classes=CLASSES,
                  max_depth=3, min_samples_leaf=1))
        model, means, scales = train_nn(x,y,context,output/'neural_network'/f'{name}.pth',resume=resume)
        if final:
            continue
        for r in dataset:
            splits.append(dict(fold=name,trial_id=r['trial_id'],split='test' if r in test else 'train'))
        r = test[0]
        values = [r[f] for f in FEATURES]
        with torch.no_grad():
            probability = torch.sigmoid(model((torch.tensor([values])-means)/scales)).item()
        # A training-fold majority baseline, with stable winning ties.
        majority = 'unstable' if y.count(1)>y.count(0) else 'stable'
        predictions.append(dict(fold=name,trial_id=r['trial_id'],true_label=r['label'],
                                decision_tree=predict_tree(tree,values),
                                neural_network=CLASSES[int(probability>=0.5)],
                                unstable_probability=probability, majority_baseline=majority))
    save_csv(output/'split_manifest.csv',splits)
    save_csv(output/'predictions.csv',predictions)
    metrics = {k: classification_metrics([r['true_label'] for r in predictions],
                                          [r[k] for r in predictions])
               for k in ('decision_tree','neural_network','majority_baseline')}
    limitations = [
        'Labels are recording protocol labels, not independently validated stability.',
        'Dominant-axis angles and peaks are proxies, not measured yaw or steps.',
        'Fixed hyperparameters; no model selection from these test predictions.',
    ]
    if source == 'real':
        limitations.extend([
            'Exact turn onset/offset still unverified; entire recordings used.',
            'Legacy scale unverified; legacy recordings excluded.',
            'Single-subject pilot; scores are not final generalisation performance.',
        ])
        status = 'provisional_single_subject_pilot'
    else:
        limitations.extend([
            'OpenSim/Moco base cycle plus a synthetic turning observation layer.',
            'Synthetic older-adult prior; not a real participant recording.',
            'Synthetic benchmark results must not be interpreted as real-world accuracy.',
        ])
        status = 'synthetic_benchmark_only'
    report = dict(trials=len(dataset),features=FEATURES,metrics=metrics,
                  label_counts={c:sum(r['label']==c for r in dataset) for c in CLASSES},
                  status=status, data_source=source, data_sha256=signature,
                  limitations=limitations)
    save_json(output/'report.json',report)
    print(json.dumps(report,indent=2))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output-dir',type=Path,default=BASE/'revised_v2')
    parser.add_argument('--source', choices=['real', 'synthetic_30day'], default='real')
    parser.add_argument('--data-root', type=Path, default=None,
                        help='Synthetic source directory containing the manifest and daily CSVs')
    parser.add_argument('--resume',action='store_true')
    args=parser.parse_args()
    torch.set_num_threads(1)
    data_root = args.data_root.expanduser().resolve() if args.data_root else None
    run(args.output_dir,args.resume,args.source,data_root)
