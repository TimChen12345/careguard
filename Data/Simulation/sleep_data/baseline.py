from pathlib import Path
import json

import pandas as pd


BASE_DIR = Path(__file__).parent

INPUT = (
    BASE_DIR
    / "data"
    / "processed"
    / "daily_sleep_summary.csv"
)

OUTPUT = (
    BASE_DIR
    / "data"
    / "processed"
    / "personal_baseline.json"
)


RECENT_NIGHTS = 7

# Personal baseline：
BASELINE_MAX_NIGHTS = 14

BASELINE_MIN_NIGHTS = 7


METRICS = [
    "sleep_duration_min",
    "sleep_score",
    "sleep_efficiency",
    "avg_heart_rate",
    "avg_respiratory_rate",
    "bed_exit_count",
]


def round_value(value):
    if pd.isna(value):
        return None

    return round(float(value), 2)


def calculate_change(baseline, recent):
    if baseline is None or recent is None:
        return {
            "change": None,
            "change_percent": None,
        }

    change = recent - baseline

    if baseline == 0:
        change_percent = None
    else:
        change_percent = (
            change / baseline * 100
        )

    return {
        "change": round(change, 2),
        "change_percent": (
            round(change_percent, 2)
            if change_percent is not None
            else None
        ),
    }


def analyse_device(device_df):
    device_df = (
        device_df
        .sort_values("date")
        .drop_duplicates(
            subset=["date"],
            keep="last"
        )
        .reset_index(drop=True)
    )

    available_nights = len(device_df)

    required_nights = (
        RECENT_NIGHTS
        + BASELINE_MIN_NIGHTS
    )

    if available_nights < required_nights:

        latest = (
            device_df.iloc[-1]
            if available_nights > 0
            else None
        )

        latest_night = None

        if latest is not None:
            latest_night = {
                "date": str(latest["date"]),
            }

            for metric in METRICS:
                latest_night[metric] = (
                    round_value(latest[metric])
                    if metric in latest
                    else None
                )

        return {
            "status": "insufficient_data",

            "available_nights": available_nights,

            "required_nights": required_nights,

            "recent_window_required": RECENT_NIGHTS,

            "baseline_window_min": BASELINE_MIN_NIGHTS,

            "baseline_window_max": BASELINE_MAX_NIGHTS,

            "message": (
                "More historical sleep data is required "
                "to establish a reliable personal baseline."
            ),

            "latest_night": latest_night,
        }

    recent_df = device_df.tail(
        RECENT_NIGHTS
    )

    historical_df = device_df.iloc[
        :-RECENT_NIGHTS
    ]

    baseline_df = historical_df.tail(
        BASELINE_MAX_NIGHTS
    )

    comparison = {}

    for metric in METRICS:

        baseline_value = round_value(
            pd.to_numeric(
                baseline_df[metric],
                errors="coerce"
            ).mean()
        )

        recent_value = round_value(
            pd.to_numeric(
                recent_df[metric],
                errors="coerce"
            ).mean()
        )

        changes = calculate_change(
            baseline_value,
            recent_value
        )

        comparison[metric] = {
            "baseline": baseline_value,
            "recent": recent_value,
            **changes,
        }

    return {
        "status": "ready",

        "available_nights": available_nights,

        "baseline_nights": len(
            baseline_df
        ),

        "recent_nights": len(
            recent_df
        ),

        "baseline_period": {
            "start": str(
                baseline_df.iloc[0]["date"]
            ),
            "end": str(
                baseline_df.iloc[-1]["date"]
            ),
        },

        "recent_period": {
            "start": str(
                recent_df.iloc[0]["date"]
            ),
            "end": str(
                recent_df.iloc[-1]["date"]
            ),
        },

        "comparison": comparison,
    }


def main():

    if not INPUT.exists():
        print(
            f"Input file does not exist: {INPUT}"
        )
        return

    df = pd.read_csv(INPUT)

    df["date"] = pd.to_datetime(
        df["date"],
        errors="coerce"
    )

    df = df.dropna(
        subset=["date"]
    )

    df["date"] = (
        df["date"]
        .dt.date
    )

    output = {
        "baseline_definition": {
            "recent_nights": RECENT_NIGHTS,
            "baseline_min_nights": BASELINE_MIN_NIGHTS,
            "baseline_max_nights": BASELINE_MAX_NIGHTS,
        },

        "devices": {}
    }

    for device_id, device_df in df.groupby(
        "device_id"
    ):

        output["devices"][str(device_id)] = (
            analyse_device(device_df)
        )

    OUTPUT.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    with open(
        OUTPUT,
        "w",
        encoding="utf-8"
    ) as f:

        json.dump(
            output,
            f,
            indent=2,
            ensure_ascii=False
        )

    print()
    print("=== Personal Baseline ===")

    print(
        json.dumps(
            output,
            indent=2,
            ensure_ascii=False
        )
    )

    print()
    print(f"Output: {OUTPUT}")


if __name__ == "__main__":
    main()