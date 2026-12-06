# October versus September: synthetic demonstration

Actual computed score: **89.15402126462797 / 100**. Compared with the ideal
normal-baseline reference score of 100, the score change is **-10.84597873537203
points (-10.84597873537203%)**, status **declined**. This is an engineering
comparison of constructed signals, not an observed change in a real person.
September has 30 five-minute recordings (270 detected turns); October has
31 five-minute recordings (279 detected turns). All October turns are scored.
Full October includes future dates relative to generation: simulation only.

October constructed events: 186 normal, 24 pauses, 23 reverse corrections,
23 speed-variation turns and 23 horizontal-sway turns. Each altered turn has
1.6 times its otherwise generated duration. The deterministic intervention
schedule and parameters were set before running the comparison, not tuned to
obtain a particular score. The detector found 24 turns with qualifying internal
pauses and 23 with reversals; these counts are not independent clinical validation.

| Direction | Angle bucket | September duration CV % | October duration CV % | Group score |
|---|---|---:|---:|---:|
| Left | 50–100 | 4.89 | 13.36 | 80.74 |
| Right | 50–100 | 4.99 | 16.75 | 90.21 |
| Left | 100–150 | 4.36 | 13.99 | 91.67 |
| Right | 100–150 | 5.87 | 14.59 | 92.76 |
| Left | 150–210 | 5.86 | 16.09 | 92.02 |
| Right | 150–210 | 5.04 | 16.39 | 87.58 |

Since most turns remain normal, group median pause and reversal counts remain
zero. The per-turn CSV exposes the intermittent events; median zero must not be
interpreted as no events. Duration CV is descriptive and does not itself replace
the original MAD-based consistency dimension. New metrics retain existing score weights.

Files:

- `turning_stability_result.json`: full grouped comparisons, scores and quality.
- `baseline_turn_features.csv`: September extracted metrics.
- `current_turn_features.csv`: October extracted metrics.
- `../../data/mixed_current_2026_10/generation_manifest.json`: dates and scenario truth.
- `../../data/mixed_current_2026_10/current_month.zip`: raw October input.

The generic ZIP comparison currently labels subjects `subject_001`. Both input
generation manifests identify the same virtual subject `SYN-NORMAL-OLDER-001`;
the generic label is not a verified patient identity.

Reproduce from the package directory, with new output directories:

```shell
python code/generate_normal_baseline.py --profile mixed --month 2026-10 --seed 20261001 --output-dir data/mixed_current_2026_10
python code/compare_month_zips.py --baseline-zip data/normal_baseline_2026_09/baseline_month.zip --current-zip data/mixed_current_2026_10/current_month.zip --output-dir results/2026_10_vs_09
```
