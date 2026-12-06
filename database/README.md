# MySQL data storage

`npm run db:init` creates the schema in `schema.sql`. It is safe to rerun. Accounts and sessions have relational tables; analytics use the `records` table with an owner user ID, collection name, SHA-256 deterministic key and JSON document. Existing dashboard row fields are preserved, including nested result and quality objects. Filtering/pagination run on the server through parameterized SQL. Collection/field names and operations are validated. Every read requires an authenticated user and adds `owner_user_id = currentUser.id` in SQL. Caller-supplied owner/role fields cannot override this, including for administrators. MySQL JSON filtering currently scans each collection; add generated-column indexes when scaling large raw-sample collections.

Supported dashboard collections:

- `daily_sleep_summary`, `sleep_vitals_live`
- `imu_motion_records`, `imu_vitals_live`, `daily_motion_summary`, `fall_events`, `imu_month_closures`
- `turning_stability_monthly`, `turning_stability_daily`
- `postural_sway_daily`, `stride_variability_daily`, `stride_step_events`

The importer also accepts `imu_stride_samples`, `imu_sway_samples`, and `imu_turning_samples` for offline analysis. See the key definitions in `lib/data/mysql.mjs`; required key fields must be present. JSON arrays preserve data types. CSV imports convert numeric values and empty fields; use JSON for nested results, booleans and precise text identifiers.

This migration removes the former hosted migrations, REST upload clients and cloud simulator/cron scripts. It does not copy unreachable remote data. Exported or locally calculated rows can be imported with `npm run db:import -- collection file.json owner@example.com`. Background sensor generation and automatic monthly rollups must be run by a separate device ingestion/calculation job; the dashboard does not simulate new readings or close months when viewing a page. Persist externally calculated summaries and closures through the importer. Keep the database private and run imports as an operator, not from browser code.

Ownership is part of the primary key and references users with ON DELETE CASCADE. Rows with identical collection/business keys can belong to different accounts without collision. Legacy unassigned data is quarantined in records_unassigned rather than assigned to a guessed user. Re-import it with an explicit owner after review.
