# CareGuard

AI-assisted aged-care monitoring dashboard. Next.js 15, React 19, MySQL 8.

## Local setup

Requires Node.js 22+ and a running MySQL 8 server.

1. Run `npm install`.
2. Copy `.env.example` to `.env` if it does not exist. Set `MYSQL_HOST`, `MYSQL_PORT`, `MYSQL_USER`, `MYSQL_PASSWORD`, and `MYSQL_DATABASE`.
3. Run `npm run db:init` to create the database and tables. The configured database user needs schema creation privileges for this step.
4. Set `SEED_ADMIN_EMAIL`, `SEED_ADMIN_PASSWORD` (at least 8 characters), and `SEED_ADMIN_NAME` in `.env`, then run `npm run seed:admin`. This creates a new account and does not overwrite existing accounts.
5. Run `npm run dev`, then open http://localhost:3000/login.

For production: `npm run build` followed by `npm start`. Serve over HTTPS and set `COOKIE_SECURE=true`.

## Data import

The app reads data through authenticated Next.js API routes; database credentials stay on the server. Analytics rows are stored in MySQL JSON documents with collection names and deterministic primary keys. Empty collections return no data; initialization does not manufacture sensor measurements.

Import local CSV or JSON arrays:

```sh
npm run db:import -- daily_sleep_summary path/to/daily_sleep_summary.csv owner@example.com
npm run db:import -- imu_motion_records path/to/imu_records.json owner@example.com
npm run db:import -- stride_variability_daily path/to/stride_results.json owner@example.com
```

See [database/README.md](database/README.md) for supported collections and migration details. Re-importing the same record key updates that row. The independent Python calculation/model code remains in `Training_Model`, `feature_index`, and `Data`. Run the sleep processing pipeline with `python3 Data/Simulation/sleep_data/process.py`, then import its generated daily summary CSV separately.

## Accounts

Administrators can create/remove members at `/admin/members`. Signed-in users can change their password at `/reset-password` by entering their current password. Forgotten passwords are reset by an operator: provide `RESET_EMAIL` and `RESET_PASSWORD` as environment variables, then run `npm run password:reset`. Resetting a password revokes existing sessions. Email delivery is not configured.

## Validation

- `npm run build`
- `npm run test:acceptance`
- `npm run test:database` (requires a running database; creates and removes isolated test rows)

For the HTTP authentication integration test, run the built server on port 3011 (`npm start -- --port 3011`), then run `npm run test:auth`. Set `TEST_BASE_URL` to use another port.

## Account isolation and older-adult demo data

Run `npm run db:init` before starting an older checkout. The ownership migration preserves any unassigned legacy rows in `records_unassigned`, a private table that web APIs never read. All new records require an explicit account owner; browser queries are always filtered by the authenticated session's user ID. Administrators manage account identities but have no override to view other accounts' health records. Unknown-owner or unauthenticated queries fail closed. User deletion cascades to owned health records and sessions.

`npm run db:seed-demo` inserts per-account synthetic data from the start of two months ago through the current time. Existing accounts have already been seeded for local use. Newly created members receive their own demo dataset automatically. Each account has stable subject/device IDs and a distinct routine. The demo models ages 70–85, sleep and naps, short walks, light household activity and sedentary periods. It includes daily sleep/activity summaries, minute-level motion for the current month, and illustrative stride/sway/turning outputs. It is synthetic test data, not real residents, clinical reference ranges, validated model predictions or a diagnosis. The overnight sleep snapshot keeps its original timestamp; reloading does not pretend that a new device measurement occurred. Re-run the seed command to extend the snapshots.

Routine design references: [NIA: Sleep and Older Adults](https://www.nia.nih.gov/health/sleep/sleep-and-older-adults), [CDC: Older Adult Activity](https://www.cdc.gov/physical-activity-basics/adding-older-adults/). These inform broad sleep/activity patterns, not the generator's arbitrary vital-sign and illustrative score parameters.

Historic public data exports were moved out of `public`; sleep processing now writes private exports. Importing data requires an owner email, even for an operator. `npm run test:rbac` runs two-account HTTP isolation checks against the same temporary server used by `test:auth`.

All activity timelines, report day/month boundaries and sleep-session clocks use Asia/Shanghai (UTC+8); database instants remain UTC. Demo v2 uses approximately 21:30–22:00 bedtime, 06:15–06:45 wake time, 15-minute sleep latency, two brief overnight awakenings and a 25–40 minute nap starting about 12:55–13:10. The sleep report and minute-level motion derive from the same deterministic day schedules. Re-seeding replaces only the account's v1/v2 demo records in a transaction and preserves other sources. Run `npm run test:routine` for local-midnight, month-boundary, nap and sleep-report consistency regression tests.

## IMU functional score

The motion report Overview calculates `100 × (1 − mean(valid deficits))` following the supplied reference's scoring discussion (pp. 12–13). This is a reference-informed engineering implementation, not a validated clinical prediction model. Each metric requires all 30 valid days immediately preceding the scored date; the scored date must be complete in Beijing time. Missing, duplicate-protocol and zero-baseline metrics are excluded. A composite needs at least three valid measures. Activity alone never becomes a movement-quality score.

Inputs: gait speed (measured, or derived step length / step time), stride-time CV, turning stability score, sway RMS and daily steps. Each is compared with its own baseline mean. Only deterioration contributes. The reference does not specify a complete normalization curve: the explicit project calibration is piecewise linear from 0% deterioration → 0 deficit, 30% → 0.7, 50% or more → 1. This unvalidated calibration is disclosed in the card details. Bands use non-diagnostic deviation labels at 90, 70 and 40. Confirmed, explicitly typed `fall`/`near_fall` events contribute a deficit of 1 and an independent visible event flag; heuristic event scores do not count as confirmed falls. Sit-to-stand smoothness, symmetry and transition quality are not invented from event counts.

The score endpoint is `/api/imu-score?date=YYYY-MM-DD`; it always derives identity and owner scope from the authenticated session, ignores caller-supplied identity, and sends `Cache-Control: private, no-store`. Synthetic underlying measurements remain labelled. Run `npm run test:imu-score`.

## Interface languages

The dashboard locale is provided through React context. Visible labels, dynamic detail strings, durations, units, tooltips and accessible labels use `useTranslation` and the catalog in `src/utils/pageTranslation.js`. Translation does not modify React-owned DOM text nodes; asynchronous content receives the current locale on render. Add whole-message translations or structured dynamic patterns for new UI text. Names, email addresses, device identifiers and passwords must remain unchanged. Localization regression tests cover IMU/sleep reports, scoring details, live views, account management and an English → Chinese → English round trip.

## Rolling live demo

For accounts whose latest live records are synthetic demo data, sleep and IMU live APIs return a deterministic rolling window of 60 simulated points at 2-second intervals, anchored to current server time. Clients poll every 2 seconds. Sleep live mode explicitly demonstrates an occupied-bed scenario (awake during daytime, light sleep at night); it is independent of the historical daily routine. These ephemeral readings are never written to reports or used to change historical scores. Existing non-demo device data remains unchanged. `?mode=history` returns stored samples. Missing ingestion timestamps remain unavailable. Every endpoint continues to enforce session-derived ownership before enabling a demo stream.
