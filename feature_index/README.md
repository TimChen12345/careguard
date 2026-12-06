# Feature index

This directory is for indicator extraction and personal-baseline comparison:

- `Stride variability/`
- `Turning stability/`
- `Postural sway/`
- `Inactivity duration/`

`Turning stability/turning_stability_baseline_no_traing_model/` contains the
rule-based baseline package, including its code and documentation.

Inactivity duration is implemented in `src/data/inactivityData.js`. Postural
sway and stride variability are implemented under `Training_Model/`; the empty
feature-index folders are navigation placeholders rather than an indication
that their algorithms are absent. Existing training scripts, checkpoints,
experiments, and results remain in `Training_Model/`.

Frontend ownership, readiness, data contracts, display fields, and acceptance
checks for all four indicators are documented in
`Documentation/MOVEMENT_METRICS_FRONTEND_HANDOVER.md`.
