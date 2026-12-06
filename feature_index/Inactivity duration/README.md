## Definition

The following recorded activities count as inactivity:

- `inactive`
- `sleep`
- `lying`
- `sitting`
- `standing`

Walking, transitions, turning, bending, household activities, and other moving
states are active. Rows with the wrong wear status or insufficient signal
quality are excluded.

## Database inputs

The algorithm uses fields that exist in `public.imu_motion_records`:

- `subject_id`
- `recorded_at`
- `activity` or `label`
- `window_minutes`
- `wear_status`
- `signal_quality`
- `acc_x`, `acc_y`, `acc_z`
- `gyro_x`, `gyro_y`, `gyro_z`

Acceleration and gyroscope magnitudes are derived from the stored axes and
reported as supporting period measurements. They are not used to invent
high-frequency statistics that are unavailable from minute-level rows.

## Flow

1. Receive rows fetched for one subject and reporting range.
2. Sort by `recorded_at`.
3. Validate activity, wear status, and signal quality.
4. Classify the five non-moving states above as inactive.
5. Break periods on active/invalid rows or excessive timestamp gaps.
6. Merge consecutive inactive window support without double-counting overlap.
7. Split supported time at UTC midnight, matching the existing motion report.
8. Return period, daily, and reporting-period metrics.

Missing time is never counted as inactivity. Duration is based on the stored
`window_minutes`, while timestamps determine ordering, gaps, period boundaries,
and calendar dates.

## API

```javascript
import { analyzeInactivity } from '@/data/inactivityData'

const result = analyzeInactivity(rows, {
  subjectId: 'SYN-OPENSIM-001',
  minimumSignalQuality: 0.8,
})
```

The result contains:

- `monthly`: total, daily average, longest period, period count, monitored
  duration, percentage, and recorded-day count for the supplied range;
- `daily`: the same relevant metrics for each UTC date;
- `periods`: start, end, supported duration, contributing activities, record
  count, and supporting motion magnitudes for every continuous period.

The name `monthly` means the aggregate for the supplied reporting range. The
caller should fetch a calendar month when a monthly result is required.

## Configuration

The defaults require `wear_status = WORN`, accept all valid signal-quality
values, assume a one-minute window when `window_minutes` is missing, and split
a period when the timestamp spacing exceeds the configured gap tolerance.
These values can be overridden through the second argument to
`analyzeInactivity`.

## Test

```powershell
npm run test:inactivity
```

Database import and setup: see the root README and database/README.md.
