"""Exploratory boundary proposals; never changes training data or checkpoints.

Smoothed signed gyro reduces alternating motion. Adaptive hysteresis proposes
rotation episodes; short gaps can join pauses. This is not a validated detector.
No stability labels, nominal angles or control labels are used in detection.
"""
import csv
import hashlib
import html
import json
import math
from pathlib import Path
from statistics import median

from audit_turning_data import build_recording_inputs, convert_folder_recording, infer_label, safe_name
from extract_turning_features import percentile, integrate, moving_average, count_runs, fill_short_gaps

BASE = Path(__file__).resolve().parent
ROOT = BASE.parents[1]
OUT = BASE/'boundary_review'
AXES = ('gx', 'gy', 'gz')


def load_recording(source, metadata, fmt):
    with source.open(encoding='utf-8-sig') as f:
        raw = list(csv.DictReader(f))
    if fmt == 'samples_csv':
        meta = json.loads(metadata.read_text(encoding='utf-8'))
        ts = [float(r['device_timestamp_us'])/1e6 for r in raw]
        scale = float(meta['device']['gyro_dps_per_lsb'])
        gyro = [[float(r[a])*scale for a in AXES] for r in raw]
        unit = 'deg/s'
    else:
        # Do not assume a degrees/second conversion for legacy recordings.
        ts = [float(r['counter_ms'])/1000 for r in raw]
        gyro = [[float(r[a+'_lsb']) for a in AXES] for r in raw]
        unit = 'LSB (scale unverified)'
    if len(ts)<5 or any(b<=a for a,b in zip(ts,ts[1:])):
        raise ValueError(f'Invalid timestamp sequence: {source}')
    if not all(math.isfinite(v) for row in gyro for v in row):
        raise ValueError(f'Invalid gyro: {source}')
    return [t-ts[0] for t in ts], gyro, unit


def detect(times, gyro, fraction=.25, gap_s=1.25):
    dt=median([b-a for a,b in zip(times,times[1:])])
    window=max(3,round(.35/dt)) | 1
    smooth=[moving_average([r[j] for r in gyro],window) for j in range(3)]
    # Axis is a signal proxy; mounting orientation is not known.
    axis=max(range(3),key=lambda j:integrate([abs(v) for v in smooth[j]],times))
    signed=smooth[axis]
    envelope=[abs(v) for v in signed]
    baseline=percentile(envelope,.20)
    span=percentile(envelope,.95)-baseline
    if span<=1e-9:
        return dict(axis=axis, signed=signed, smooth=smooth, high=baseline,low=baseline,episodes=[],primary=None)
    high=baseline+fraction*span
    low=baseline+.45*fraction*span
    # Require sustained high activity, then grow along the lower threshold.
    episodes=[]
    for polarity in (-1,1):
        directional=[polarity*v for v in signed]
        high_runs=count_runs([v>=high for v in directional],max(2,round(.30/dt)))
        mask=fill_short_gaps([v>=low for v in directional],round(gap_s/dt))
        # Do not bridge a strong opposite rotation merely because it is short.
        mask=[active and v>-high for active,v in zip(mask,directional)]
        for start,end in count_runs(mask,2):
            if not any(a>=start and b<=end for a,b in high_runs):
                continue
            s=max(0,start-round(.15/dt)); e=min(len(times)-1,end+round(.15/dt))
            values=signed[s:e+1]; t=times[s:e+1]
            absolute=integrate([abs(v) for v in values],t)
            net=abs(integrate(values,t))
            episodes.append(dict(start_s=round(times[s],3),end_s=round(times[e],3),polarity=polarity,
                                 signed_integral_abs=net,absolute_integral=absolute,
                                 coherence=net/absolute if absolute else 0.))
    primary=max(episodes,key=lambda r:r['signed_integral_abs'],default=None)
    return dict(axis=axis,signed=signed,smooth=smooth,high=high,low=low,episodes=episodes,primary=primary)


def svg_panel(name,times,gyro,result,unit,flags):
    w,h=1100,310; left,top,pw,ph=65,60,1000,195
    limit=max(max(abs(v) for v in line) for line in result['smooth']) or 1
    limit*=1.1
    xx=lambda t:left+t/times[-1]*pw
    yy=lambda v:top+ph/2-v/limit*ph/2
    parts=[f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}"><rect width="100%" height="100%" fill="white"/>',
           f'<text x="15" y="22" font-size="14">{html.escape(name)}</text>',
           f'<text x="15" y="43" font-size="12">{html.escape(unit)}; selected axis {AXES[result["axis"]]}; orange = candidates, blue = primary</text>']
    for episode in result['episodes']:
        primary=episode is result['primary']
        parts.append(f'<rect x="{xx(episode["start_s"]):.1f}" y="{top}" width="{xx(episode["end_s"])-xx(episode["start_s"]):.1f}" height="{ph}" fill="{"#8cc7ee" if primary else "#f5cb88"}" opacity=".35"/>')
    for threshold in (0,result['low'],-result['low'],result['high'],-result['high']):
        parts.append(f'<path d="M {left} {yy(threshold):.1f} H {left+pw}" stroke="#aaa" stroke-dasharray="4 4"/>')
    for j,color in enumerate(('#a53927','#146b38','#2449b8')):
        points=' '.join(f'{xx(t):.1f},{yy(v):.1f}' for t,v in zip(times,result['smooth'][j]))
        parts.append(f'<polyline points="{points}" fill="none" stroke="{color}" stroke-width="{2 if j==result["axis"] else 1}"/>')
        parts.append(f'<text x="{780+j*90}" y="43" fill="{color}" font-size="13">{AXES[j]}</text>')
    for f in (0,.25,.5,.75,1):
        parts.append(f'<text x="{xx(f*times[-1]):.1f}" y="275" font-size="12">{f*times[-1]:.2f}s</text>')
    for v in (-limit,0,limit):
        parts.append(f'<text x="2" y="{yy(v):.1f}" font-size="11">{v:.1f}</text>')
    parts.append(f'<text x="15" y="302" font-size="12">{html.escape("; ".join(flags))}</text></svg>')
    return ''.join(parts)


def main():
    OUT.mkdir(exist_ok=True)
    records=[]; cards=[]; csv_rows=[]
    data_root=ROOT/'Data/Real/IMU/imu_logs/Turing_Stability_Data'
    for name,source,metadata,fmt in build_recording_inputs(data_root):
        trial=safe_name(name)+('__samples' if fmt=='samples_csv' else '__legacy')
        times,gyro,unit=load_recording(source,metadata,fmt)
        result=detect(times,gyro)
        primary=result['primary']; flags=['candidate_only_needs_review']
        variants=[detect(times,gyro,f,g)['primary'] for f in (.20,.25,.30) for g in (.75,1.25,1.75)]
        present=[v for v in variants if v]
        boundary_range=None
        if present:
            boundary_range=dict(start_min=min(v['start_s'] for v in present),start_max=max(v['start_s'] for v in present),
                                end_min=min(v['end_s'] for v in present),end_max=max(v['end_s'] for v in present))
            if max(boundary_range['start_max']-boundary_range['start_min'],boundary_range['end_max']-boundary_range['end_min'])>.5:
                flags.append('threshold_or_gap_sensitive')
        if len(present)!=len(variants): flags.append('detection_not_robust')
        if primary:
            if primary['start_s']<.35: flags.append('start_may_be_truncated')
            if times[-1]-primary['end_s']<.35: flags.append('end_may_be_truncated')
            if primary['coherence']<.6: flags.append('weak_directional_rotation')
        else: flags.append('no_sustained_rotation_candidate')
        if len(result['episodes'])>1: flags.append('multiple_episodes_review_all')
        if fmt=='legacy_csv': flags.append('gyro_scale_unverified')
        label=infer_label(name)[0]
        if label=='no_turn' and primary: flags.append('candidate_in_no_turn_control_false_positive')
        rec=dict(trial_id=trial,label=label,unit=unit,duration_s=times[-1],axis_proxy=AXES[result['axis']],
                 source_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),
                 primary=primary,all_candidates=result['episodes'],sensitivity_range=boundary_range,
                 flags=flags,high_threshold=result['high'],low_threshold=result['low'])
        records.append(rec)
        csv_rows.append(dict(trial_id=trial,label=label,start_s=primary['start_s'] if primary else '',
                             end_s=primary['end_s'] if primary else '',flags=';'.join(flags)))
        svg=svg_panel(trial,times,gyro,result,unit,flags)
        (OUT/f'{trial}.svg').write_text(svg,encoding='utf-8')
        details=html.escape(json.dumps(dict(primary=primary,sensitivity_range=boundary_range,flags=flags),indent=2))
        cards.append(f'<section>{svg}<pre>{details}</pre></section>')
    with (OUT/'candidate_intervals.csv').open('w',encoding='utf-8',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=list(csv_rows[0]));writer.writeheader();writer.writerows(csv_rows)
    (OUT/'analysis.json').write_text(json.dumps(dict(method='exploratory_signed_gyro_hysteresis',
        settings=dict(smoothing_s=.35,high_fraction=.25,low_ratio=.45,min_high_s=.30,merge_gap_s=1.25,padding_s=.15),
        limitations=['Not validated onset/offset; no automatic adoption for training.',
                     'Adaptive thresholds can detect noise/control motion; inspect controls.',
                     'Axis is not calibrated yaw; corrections/sway can fall outside primary rotation.',
                     'Sensitivity ranges describe parameter changes, not statistical confidence intervals.',
                     'Legacy outputs use raw LSB, not assumed physical units.'],trials=records),indent=2),encoding='utf-8')
    page='<!doctype html><meta charset="utf-8"><title>Turning boundary review</title><style>body{font:15px system-ui;margin:25px;background:#f4f5f7;color:#17212b}section{background:white;padding:16px;margin:20px 0;border:1px solid #ccd3dc}svg{width:100%;height:auto}pre{white-space:pre-wrap}</style><h1>转身区间候选检查</h1><p>蓝色阴影：主要持续旋转候选；橙色：其他候选。三条曲线为平滑后的三轴陀螺仪。起止时间均相对录制开始。候选尚未确认，不会自动用于训练。</p><p>主要旋转不一定包含全部纠正步或摇晃。敏感性范围不是置信区间；no-turn 数据用于暴露误检。</p>'+''.join(cards)
    (OUT/'review.html').write_text(page,encoding='utf-8')
    print(json.dumps(csv_rows,indent=2))


if __name__=='__main__':
    main()
