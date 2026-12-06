import csv
import io
import json
import tempfile
import unittest
from pathlib import Path

from sleep_data import parser


def raw_line(timestamp, method, value, **extra):
    payload = {
        "time": extra.get("time", 123456),
        "id": extra.get("record_id", "record-1"),
        "mac": extra.get("device_id", "863060076192434"),
        "deviceType": extra.get("device_type", "JLSP01"),
        "method": method,
        "params": {method: value},
    }
    return f"{timestamp}'{json.dumps(payload)}'\n"


class ParserTests(unittest.TestCase):
    def test_parse_line_extracts_standardised_event_fields(self):
        row = parser.parse_line(raw_line("2026-06-01 22:00:00", "heartRateValue", 64))

        self.assertEqual(row["timestamp"], "2026-06-01 22:00:00")
        self.assertEqual(row["device_id"], "863060076192434")
        self.assertEqual(row["device_type"], "JLSP01")
        self.assertEqual(row["method"], "heartRateValue")
        self.assertEqual(row["value"], 64)

    def test_parse_line_serialises_list_values_and_rejects_malformed_input(self):
        row = parser.parse_line(raw_line("2026-06-01 22:00:00", "sleepQualityAnalysis", [80, 0, 0]))

        self.assertEqual(row["value"], "[80, 0, 0]")
        self.assertIsNone(parser.parse_line("not a valid device log"))
        self.assertIsNone(parser.parse_line(""))

    def test_read_log_skips_an_identical_duplicate(self):
        output = io.StringIO()
        writer = csv.DictWriter(output, fieldnames=[
            "timestamp", "device_time_ms", "record_id", "device_id", "device_type", "method", "value"
        ])
        writer.writeheader()
        content = raw_line("2026-06-01 22:00:00", "heartRateValue", 64).encode("utf-8")
        seen = {}

        parsed, skipped = parser.read_log(io.BytesIO(content), "night-1.txt", writer, seen)
        duplicate_parsed, duplicate_skipped = parser.read_log(io.BytesIO(content), "copy.txt", writer, seen)

        self.assertEqual((parsed, skipped), (1, 0))
        self.assertEqual((duplicate_parsed, duplicate_skipped), (0, 0))

    def test_parse_log_writes_valid_events_and_skips_malformed_lines(self):
        original_raw = parser.raw_data_dir
        original_processed = parser.processed_data_dir
        original_output = parser.output

        with tempfile.TemporaryDirectory() as temporary_directory:
            temporary_root = Path(temporary_directory)
            raw_directory = temporary_root / "raw"
            processed_directory = temporary_root / "processed"
            raw_directory.mkdir()
            (raw_directory / "device-log.txt").write_text(
                raw_line("2026-06-01 22:00:00", "heartRateValue", 64) + "malformed line\n",
                encoding="utf-8",
            )

            try:
                parser.raw_data_dir = raw_directory
                parser.processed_data_dir = processed_directory
                parser.output = processed_directory / "cleaned_sleep_events.csv"
                parser.parse_log()

                with parser.output.open(newline="", encoding="utf-8-sig") as csv_file:
                    rows = list(csv.DictReader(csv_file))

                self.assertEqual(len(rows), 1)
                self.assertEqual(rows[0]["method"], "heartRateValue")
                self.assertEqual(rows[0]["value"], "64")
            finally:
                parser.raw_data_dir = original_raw
                parser.processed_data_dir = original_processed
                parser.output = original_output


if __name__ == "__main__":
    unittest.main()
