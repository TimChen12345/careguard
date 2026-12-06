from pathlib import Path
import json

import pandas as pd


# ============================================================
# Paths
# ============================================================

BASE_DIR = Path(__file__).parent
PROJECT_ROOT = BASE_DIR.parent

DAILY_INPUT = (
    BASE_DIR
    / "data"
    / "processed"
    / "daily_sleep_summary.csv"
)

TREND_INPUT = (
    BASE_DIR
    / "data"
    / "processed"
    / "nightly_trend.csv"
)

BASELINE_INPUT = (
    BASE_DIR
    / "data"
    / "processed"
    / "personal_baseline.json"
)

OUTPUT = (
    BASE_DIR
    / "data"
    / "private_exports"
    / "sleep-report.json"
)


# ============================================================
# Helpers
# ============================================================

def clean_value(value):
    """
    Convert pandas / numpy values into normal
    JSON-serialisable Python values.
    """

    if pd.isna(value):
        return None

    if hasattr(value, "item"):
        return value.item()

    return value


def clean_record(record):
    """
    Clean one pandas record before writing it to JSON.
    """

    cleaned = {}

    for key, value in record.items():
        cleaned[key] = clean_value(value)

    return cleaned


def read_daily_summary():
    """
    Read daily_sleep_summary.csv.
    """

    if not DAILY_INPUT.exists():
        raise FileNotFoundError(
            f"Missing daily summary file: {DAILY_INPUT}"
        )

    df = pd.read_csv(DAILY_INPUT)

    records = []

    for record in df.to_dict(orient="records"):
        records.append(
            clean_record(record)
        )

    return records


def read_nightly_trend():
    """
    Read nightly_trend.csv.
    """

    if not TREND_INPUT.exists():
        raise FileNotFoundError(
            f"Missing nightly trend file: {TREND_INPUT}"
        )

    df = pd.read_csv(TREND_INPUT)

    records = []

    for record in df.to_dict(orient="records"):
        records.append(
            clean_record(record)
        )

    return records


def read_baseline():
    """
    Read personal_baseline.json.
    """

    if not BASELINE_INPUT.exists():
        raise FileNotFoundError(
            f"Missing baseline file: {BASELINE_INPUT}"
        )

    with open(
        BASELINE_INPUT,
        "r",
        encoding="utf-8"
    ) as f:

        return json.load(f)


# ============================================================
# Build frontend JSON
# ============================================================

def main():

    print(
        "=== Exporting Sleep Data For Frontend ==="
    )

    print()
    print("Reading daily summary...")

    daily_records = read_daily_summary()

    print(
        f"Daily records: {len(daily_records)}"
    )

    print()
    print("Reading nightly trend...")

    trend_records = read_nightly_trend()

    print(
        f"Trend points: {len(trend_records)}"
    )

    print()
    print("Reading personal baseline...")

    baseline = read_baseline()

    # --------------------------------------------------------
    # Build final frontend structure
    # --------------------------------------------------------

    output_data = {
        "daily": daily_records,
        "trend": trend_records,
        "baseline": baseline,
    }

    # --------------------------------------------------------
    # Create private export directory
    # --------------------------------------------------------

    OUTPUT.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    # --------------------------------------------------------
    # Write JSON
    # --------------------------------------------------------

    with open(
        OUTPUT,
        "w",
        encoding="utf-8"
    ) as f:

        json.dump(
            output_data,
            f,
            indent=2,
            ensure_ascii=False
        )

    # --------------------------------------------------------
    # Result
    # --------------------------------------------------------

    print()
    print(
        "=== Frontend Sleep Data Export Complete ==="
    )

    print(
        f"Daily records: {len(daily_records)}"
    )

    print(
        f"Trend points: {len(trend_records)}"
    )

    print(
        f"Output: {OUTPUT}"
    )


if __name__ == "__main__":
    main()