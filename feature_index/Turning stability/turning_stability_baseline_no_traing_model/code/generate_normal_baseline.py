"""Reproducible illustrative normal-activity baseline; not population norms."""
import argparse
import calendar
import csv
import json
import zipfile
from pathlib import Path

import numpy as np

from compare_month_zips import analyze_month, group_rows, feature_medians, write_csv
from comparison_metrics import duration_cv


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--month', default='2026-09')
    parser.add_argument('--seed', type=int, default=20260901)
    parser.add_argument('--profile', choices=['normal', 'mixed'], default='normal')
    parser.add_argument('--output-dir', type=Path, required=True)
    parser.add_argument('--cadence-hz', type=float, default=1.6)
    parser.add_argument('--mean-turn-speed-dps', type=float, default=55.0)
    args = parser.parse_args()
    year, month = map(int, args.month.split('-'))
    days = calendar.monthrange(year, month)[1]
    if args.cadence_hz <= 0 or args.mean_turn_speed_dps <= 0:
        parser.error('Cadence and turn speed must be positive')
    args.output_dir.mkdir(parents=True, exist_ok=False)
    raw = args.output_dir / 'raw'
    raw.mkdir()
    rng = np.random.default_rng(args.seed)
    annotations = []
    period = 'current' if args.profile == 'mixed' else 'baseline'
    daily = []
    for day in range(1, days + 1):
        t = np.arange(300 * 30) / 30
        # Three 100-second blocks: rest, standing, then ordinary walking.
        local = t % 100
        walking = local >= 30
        standing = (local >= 15) & (local < 30)
        cadence = args.cadence_hz * rng.uniform(.93, 1.07)
        phase = 2 * np.pi * cadence * t
        accel = np.column_stack([.035 * np.sin(phase), .025 * np.sin(phase / 2),
                                 np.ones_like(t) + .07 * np.cos(phase)])
        accel[:, :2] *= walking[:, None]
        accel[:, 2] = 1 + (accel[:, 2] - 1) * walking
        accel[:, 0] += standing * .004 * np.sin(2*np.pi*.2*t)
        gyro = np.column_stack([walking * 3*np.sin(phase), walking * 2*np.cos(phase), np.zeros_like(t)])
        speed_factor = rng.uniform(.92, 1.08)
        # Balanced controlled sampling of directions/angles, not daily turn prevalence.
        for k, start in enumerate([40, 60, 80, 140, 160, 180, 240, 260, 280]):
            angle = [80., 120., 175.][k % 3] + rng.uniform(-4, 4)
            direction = 1 if (k + day) % 2 else -1
            duration = angle / (args.mean_turn_speed_dps * speed_factor * rng.uniform(.9, 1.1))
            # Deterministic 1-in-3 intervention schedule, fixed before comparison.
            event_index = (day - 1) * 9 + k
            abnormal = args.profile == 'mixed' and (event_index + day // 3) % 3 == 0
            scenario = ['pause', 'reverse_correction', 'speed_variation', 'sway'][(event_index // 3) % 4] if abnormal else 'normal'
            if abnormal:
                duration *= 1.6
            u = (t - start) / duration
            mask = (u >= 0) & (u <= 1)
            # Nonnegative smooth angular velocity; no deliberately induced instability.
            profile = np.zeros_like(t)
            profile[mask] = np.sin(np.pi*u[mask]) ** 2
            if scenario == 'pause':
                profile[np.abs(t - (start + duration*.5)) < .15] = 0
            elif scenario == 'reverse_correction':
                profile[np.abs(t - (start + duration*.55)) < .10] = -.5
            elif scenario == 'speed_variation':
                profile[mask] *= 1 + .65*np.sin(6*np.pi*u[mask])
            elif scenario == 'sway':
                envelope = np.zeros_like(t)
                envelope[mask] = np.sin(np.pi*u[mask])**2
                accel[:, 0] += .12*envelope*np.sin(2*np.pi*1.2*(t-start))
                accel[:, 1] += .08*envelope*np.cos(2*np.pi*.8*(t-start))
            profile *= angle / np.trapezoid(profile, t)
            gyro[:, 2] += direction * profile
            annotations.append({'date': f'{args.month}-{day:02d}', 'start_s': float(start),
                                'end_s': float(start + duration), 'angle_deg': float(angle),
                                'scenario': scenario,
                                'direction': 'left' if direction > 0 else 'right'})
        accel += rng.normal(0, .003, accel.shape)
        gyro += rng.normal(0, .15, gyro.shape) + rng.normal(0, .1, (1, 3))
        # Constant small placement rotation about X, shared by acceleration and gyro.
        theta = np.deg2rad(rng.uniform(-5, 5))
        rot = np.array([[1,0,0],[0,np.cos(theta),-np.sin(theta)],[0,np.sin(theta),np.cos(theta)]])
        accel, gyro = accel @ rot.T, gyro @ rot.T
        path = raw / f'day_{day:02d}.csv'
        with path.open('w', newline='', encoding='utf-8') as f:
            writer = csv.writer(f)
            writer.writerow(['time_s','ax_g','ay_g','az_g','gx_dps','gy_dps','gz_dps'])
            writer.writerows(np.round(np.column_stack([t, accel, gyro]), 7))
        daily.append({'date': f'{args.month}-{day:02d}', 'file': path.name,
                      'sample_count': len(t), 'sample_support_seconds': 300,
                      'walking_seconds': 210, 'standing_seconds': 45, 'rest_seconds': 45})
    rows, quality = analyze_month(sorted(raw.glob('day_*.csv')), period)
    for row in rows:
        row['subject_id'] = 'SYN-NORMAL-OLDER-001'
    write_csv(args.output_dir / f'{period}_turn_features.csv', rows)
    groups = [{'turn_direction': k[0], 'angle_bucket': k[1], 'count': len(v),
               'feature_medians': feature_medians(v), 'turn_duration_cv_percent': duration_cv(v)}
              for k, v in sorted(group_rows(rows).items())]
    manifest = {'data_type': 'synthetic', 'subject_id': 'SYN-NORMAL-OLDER-001',
        'month': args.month, 'seed': args.seed, 'sample_rate_hz': 30,
        'cadence_hz_centre': args.cadence_hz, 'mean_turn_speed_dps_centre': args.mean_turn_speed_dps,
        'profile': args.profile,
        'intended_profile': 'Illustrative normal activity with some constructed altered turns' if args.profile == 'mixed' else 'Illustrative independently mobile older adult normal activity',
        'scenario_counts': {name: sum(a['scenario'] == name for a in annotations) for name in sorted({a['scenario'] for a in annotations})},
        'intervention_parameters': {'schedule': 'one in three turns, rotating scenarios', 'duration_multiplier': 1.6,
            'pause_s': .3, 'reverse_s': .2, 'speed_modulation': .65, 'sway_acceleration_g': [.12,.08]} if args.profile == 'mixed' else None,
        'limitations': ['Engineering waveform assumptions, not fitted to older-adult recordings.',
                       'Chest signal simulation; cited lumbar-sensor studies do not validate these waveforms.',
                       'Five minutes per day, not whole-day monitoring; rest is not classified sitting.',
                       'Balanced turn sampling is not natural turn frequency.',
                       'Any altered turns are constructed scenarios, not observed clinical deterioration.',
                       'Full month may include future dates: simulation only.'],
        'references': ['https://pmc.ncbi.nlm.nih.gov/articles/PMC5007616/',
                       'https://pmc.ncbi.nlm.nih.gov/articles/PMC5385627/'],
        'daily_recordings': daily, 'constructed_turns': annotations}
    for filename, payload in [('generation_manifest.json', manifest),
                              (f'{period}_summary.json', {'quality': quality, 'groups': groups,
                               'detected_turn_count': len(rows), 'comparison_score': None})]:
        (args.output_dir / filename).write_text(json.dumps(payload, indent=2), encoding='utf-8')
    with zipfile.ZipFile(args.output_dir / f'{period}_month.zip', 'w', zipfile.ZIP_DEFLATED) as archive:
        for path in sorted(raw.glob('*.csv')):
            archive.write(path, arcname=f'{args.month}/{path.name}')
    print(json.dumps({'detected_turn_count': len(rows), 'groups': groups}, indent=2))


if __name__ == '__main__':
    main()
