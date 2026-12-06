from pathlib import Path
import ast
import pandas as pd


BASE_DIR = Path(__file__).parent
PROJECT_ROOT = BASE_DIR.parent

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
    / "daily_sleep_summary.csv"
)

FRONTEND_OUTPUT = (
    BASE_DIR
    / "data"
    / "private_exports"
    / "daily_sleep_summary.csv"
)


def numeric_value(df):
    return pd.to_numeric(df["value"], errors="coerce")


def parse_sleep_quality_analysis(value):
    if pd.isna(value):
        return None

    try:
        values = ast.literal_eval(str(value))
    except (ValueError, SyntaxError):
        return None

    if not isinstance(values, (list, tuple)):
        return None

    if len(values) < 12:
        return None

    return values


def get_sleep_quality(device_df, end_time, sleep_score):
    quality_rows = device_df[
        (device_df["method"] == "sleepQualityAnalysis") & (device_df["timestamp"] >= end_time) & (device_df["timestamp"] <= end_time + pd.Timedelta(minutes=1))
    ].sort_values("timestamp")

    for value in quality_rows["value"]:
        values = parse_sleep_quality_analysis(value)

        if values is None:
            continue

        quality_score = pd.to_numeric(values[0], errors="coerce")

        if pd.isna(quality_score):
            continue

        if float(quality_score) == float(sleep_score):
            return values

    return None

def get_max_value(session, method):
    rows = session[session["method"] == method]

    if rows.empty:
        return 0

    values = pd.to_numeric(
        rows["value"],
        errors="coerce"
    )

    if values.dropna().empty:
        return 0

    return float(values.max())


def get_average_value(session, method):
    rows = session[
        session["method"] == method
    ]

    if rows.empty:
        return None

    values = pd.to_numeric(
        rows["value"],
        errors="coerce"
    )

    values = values[
        values > 0
    ]

    if values.empty:
        return None

    return round(
        float(values.mean()),
        2
    )


def count_bed_exits(session):
    rows = session[
        session["method"] == "getIntoBed"
    ].copy()

    if rows.empty:
        return 0

    values = pd.to_numeric(
        rows["value"],
        errors="coerce"
    )

    return int(
        (values == 0).sum()
    )


def build_sleep_sessions(device_df):
    device_df = device_df.sort_values(
        "timestamp"
    ).copy()

    score_rows = device_df[
        device_df["method"] == "sleepScore"
    ].copy()

    score_rows["score"] = pd.to_numeric(
        score_rows["value"],
        errors="coerce"
    )

    completed_scores = score_rows[
        score_rows["score"] > 0
    ]

    sessions = []

    previous_completed_time = None

    for _, score_row in completed_scores.iterrows():

        end_time = score_row["timestamp"]
        sleep_score = float(
            score_row["score"]
        )

        if previous_completed_time is None:
            candidate = device_df[
                device_df["timestamp"]
                < end_time
            ]
        else:
            candidate = device_df[
                (
                    device_df["timestamp"]
                    > previous_completed_time
                )
                & (
                    device_df["timestamp"]
                    < end_time
                )
            ]

        zero_scores = candidate[
            candidate["method"]
            == "sleepScore"
        ].copy()

        zero_scores["numeric_value"] = (
            pd.to_numeric(
                zero_scores["value"],
                errors="coerce"
            )
        )

        zero_scores = zero_scores[
            zero_scores["numeric_value"]
            == 0
        ]

        if not zero_scores.empty:

            start_time = (
                zero_scores
                .iloc[-1]["timestamp"]
            )

        else:

            bed_in = candidate[
                candidate["method"]
                == "getIntoBed"
            ].copy()

            bed_in["numeric_value"] = (
                pd.to_numeric(
                    bed_in["value"],
                    errors="coerce"
                )
            )

            bed_in = bed_in[
                bed_in["numeric_value"]
                == 1
            ]

            if bed_in.empty:
                previous_completed_time = (
                    end_time
                )
                continue

            start_time = (
                bed_in.iloc[0]["timestamp"]
            )

        session = device_df[
            (
                device_df["timestamp"]
                >= start_time
            )
            & (
                device_df["timestamp"]
                <= end_time
            )
        ].copy()

        light_sleep = get_max_value(
            session,
            "lightSleepDuration"
        )

        deep_sleep = get_max_value(
            session,
            "deepSleepDuration"
        )

        awake = get_max_value(
            session,
            "awakeDuration"
        )

        sleep_duration = (
            light_sleep
            + deep_sleep
        )

        recorded_duration = (
            light_sleep
            + deep_sleep
            + awake
        )

        if recorded_duration > 0:
            sleep_efficiency = round(
                sleep_duration
                / recorded_duration
                * 100,
                2
            )
        else:
            sleep_efficiency = None

        avg_hr = get_average_value(
            session,
            "heartRateValue"
        )

        avg_rr = get_average_value(
            session,
            "breathValue"
        )

        quality = get_sleep_quality(
            device_df,
            end_time,
            sleep_score
        )

        if quality is not None:
            bed_exit_count = int(quality[7]) # Number of times getting out of bed at night

            apnea_count = int(quality[11]) # Number of apneas

        else:
            bed_exit_count = count_bed_exits(session)

            apnea_count = None

        sessions.append(
            {
                "device_id":
                    score_row["device_id"],

                "device_type":
                    score_row["device_type"],

                # 以睡醒/报告产生的日期作为报告日期
                "date":
                    end_time.date(),

                "session_start":
                    start_time,

                "session_end":
                    end_time,

                "sleep_score":
                    sleep_score,

                "light_sleep_min":
                    light_sleep,

                "deep_sleep_min":
                    deep_sleep,

                "awake_min":
                    awake,

                "sleep_duration_min":
                    sleep_duration,

                "sleep_efficiency":
                    sleep_efficiency,

                "avg_heart_rate":
                    avg_hr,

                "avg_respiratory_rate":
                    avg_rr,

                "bed_exit_count":
                    bed_exit_count,

                "apnea_count":
                    apnea_count,
            }
        )

        previous_completed_time = (
            end_time
        )

    return sessions


def main():

    if not INPUT.exists():
        print(
            f"Input file does not exist: {INPUT}"
        )
        return

    df = pd.read_csv(
        INPUT
    )

    df["timestamp"] = pd.to_datetime(
        df["timestamp"],
        errors="coerce"
    )

    df = df.dropna(
        subset=["timestamp"]
    )

    all_sessions = []

    for device_id, device_df in df.groupby(
        "device_id"
    ):

        sessions = build_sleep_sessions(
            device_df
        )

        all_sessions.extend(
            sessions
        )

    if not all_sessions:
        print(
            "No completed sleep sessions found."
        )
        return

    session_df = pd.DataFrame(
        all_sessions
    )

    session_df = session_df.sort_values(
        [
            "device_id",
            "date",
            "sleep_duration_min"
        ],
        ascending=[
            True,
            True,
            False
        ]
    )

    daily_df = (
        session_df
        .groupby(
            [
                "device_id",
                "date"
            ],
            as_index=False
        )
        .first()
    )

    OUTPUT.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    daily_df.to_csv(
        OUTPUT,
        index=False,
        encoding="utf-8-sig"
    )

    FRONTEND_OUTPUT.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    daily_df.to_csv(
        FRONTEND_OUTPUT,
        index=False,
        encoding="utf-8-sig"
    )

    print()
    print(
        "=== Daily Sleep Summary ==="
    )
    print(
        daily_df.to_string(
            index=False
        )
    )

    print()
    print(
        f"Processed output: {OUTPUT}"
    )
    print(
        f"Frontend output: {FRONTEND_OUTPUT}"
    )


if __name__ == "__main__":
    main()