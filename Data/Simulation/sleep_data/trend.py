from pathlib import Path

import pandas as pd


BASE_DIR = Path(__file__).parent

INPUT = (
    BASE_DIR
    / "data"
    / "processed"
    / "cleaned_sleep_events.csv"
)

OUTPUT = (
    BASE_DIR
    / "data"
    / "processed"
    / "nightly_trend.csv"
)

SLEEP_STAGE_MAP = {
    0: "deep",
    1: "light",
    2: "awake",
    3: "other",
}


def main():
    df = pd.read_csv(INPUT)

    df["timestamp"] = pd.to_datetime(
        df["timestamp"],
        errors="coerce"
    )

    df = df.dropna(subset=["timestamp"])

    output_rows = []

    for device_id, device_df in df.groupby("device_id"):

        device_df = device_df.sort_values("timestamp")

        score_rows = device_df[
            device_df["method"] == "sleepScore"
        ].copy()

        score_rows["numeric_value"] = pd.to_numeric(
            score_rows["value"],
            errors="coerce"
        )

        score_rows = score_rows[
            score_rows["numeric_value"] > 0
        ]

        if score_rows.empty:
            continue

        session_end = score_rows.iloc[-1]["timestamp"]

        before_end = device_df[
            device_df["timestamp"] < session_end
        ].copy()

        zero_score_rows = before_end[
            before_end["method"] == "sleepScore"
        ].copy()

        zero_score_rows["numeric_value"] = pd.to_numeric(
            zero_score_rows["value"],
            errors="coerce"
        )

        zero_score_rows = zero_score_rows[
            zero_score_rows["numeric_value"] == 0
        ]

        if zero_score_rows.empty:
            print(
                f"No session start found for {device_id}"
            )
            continue

        session_start = zero_score_rows.iloc[-1]["timestamp"]

        session = device_df[
            (device_df["timestamp"] >= session_start)
            & (device_df["timestamp"] <= session_end)
        ].copy()

        session["numeric_value"] = pd.to_numeric(
            session["value"],
            errors="coerce"
        )

        session["time_bucket"] = (
            session["timestamp"]
            .dt.floor("5min")
        )

        # ----------
        # Heart rate
        # ----------
        hr = session[
            session["method"] == "heartRateValue"
        ].copy()

        hr = hr[
            hr["numeric_value"] > 0
        ]

        hr_grouped = (
            hr.groupby("time_bucket")["numeric_value"]
            .mean()
            .round(2)
        )

        # ----------
        # Respiratory rate
        # ----------
        rr = session[
            session["method"] == "breathValue"
        ].copy()

        rr = rr[
            rr["numeric_value"] > 0
        ]

        rr_grouped = (
            rr.groupby("time_bucket")["numeric_value"]
            .mean()
            .round(2)
        )

        # ----------
        # Sleep stage
        # ----------
        stage = session[
            session["method"] == "sleepStatus"
        ].copy()

        stage = (
            stage.sort_values("timestamp")
            .groupby("time_bucket")
            .last()
        )

        stage_series = stage[
            "numeric_value"
        ].map(SLEEP_STAGE_MAP)

        buckets = sorted(
            set(hr_grouped.index)
            | set(rr_grouped.index)
            | set(stage_series.index)
        )

        for bucket in buckets:

            output_rows.append(
                {
                    "device_id": device_id,
                    "timestamp": bucket,

                    "heart_rate": (
                        hr_grouped.get(
                            bucket,
                            None
                        )
                    ),

                    "respiratory_rate": (
                        rr_grouped.get(
                            bucket,
                            None
                        )
                    ),

                    "sleep_stage": (
                        stage_series.get(
                            bucket,
                            None
                        )
                    ),
                }
            )

    result = pd.DataFrame(output_rows)

    OUTPUT.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    result.to_csv(
        OUTPUT,
        index=False,
        encoding="utf-8-sig"
    )

    print()
    print("=== Nightly Trend ===")
    print(result.head(30).to_string(index=False))

    print()
    print(f"Rows: {len(result)}")
    print(f"Output: {OUTPUT}")


if __name__ == "__main__":
    main()