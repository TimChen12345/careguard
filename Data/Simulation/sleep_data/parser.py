import csv
import json
import hashlib
import tempfile
import zipfile

from pathlib import Path

raw_data_dir = Path(__file__).parent/"data"/"raw"
processed_data_dir = Path(__file__).parent/"data"/"processed"
output = processed_data_dir/"cleaned_sleep_events.csv"

def parse_line(line):
    line = line.strip()

    if not line:
        return

    parts = line.split("'", 1)

    if len(parts) != 2:
        return None

    timestamp = parts[0].strip()
    text = parts[1]

    # Remove the final "'"
    if text.endswith("'"):
        text = text[: -1]

    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        return None

    method = data.get("method")
    params = data.get("params", {})

    value = params.get(method)
    if isinstance(value, (list, dict)):
        value = json.dumps(value)

    return {
        "timestamp": timestamp,
        "device_time_ms": data.get("time"),
        "record_id": data.get("id"),
        "device_id": data.get("mac"),
        "device_type": data.get("deviceType"),
        "method": method,
        "value": value
    }


def read_log(file, name, writer, seen):
    name = Path(name.replace("\\", "/")).name.lower()
    file_hash = hashlib.sha256()

    for chunk in iter(lambda: file.read(1024 * 1024), b""):
        file_hash.update(chunk)

    file_hash = file_hash.hexdigest()

    if name in seen and seen[name] != file_hash:
        raise ValueError(f"Different log files have the same name: {name}")

    if file_hash in seen.values():
        seen[name] = file_hash
        print(f"Skipping duplicate: {name}")
        return 0, 0

    seen[name] = file_hash
    file.seek(0)
    count = 0
    skip = 0

    for line in file:
        row = parse_line(line.decode("utf-8-sig"))

        if row is None:
            skip += 1
        else:
            writer.writerow(row)
            count += 1

    return count, skip


def parse_log():
    count = 0
    skip = 0
    seen = {}

    log_files = sorted(file for file in raw_data_dir.iterdir() if file.is_file() and file.suffix.lower() in [".txt", ".zip"]) if raw_data_dir.exists() else []

    if not log_files:
        raise FileNotFoundError("No .txt or .zip files found in the raw data folder!")

    processed_data_dir.mkdir(parents=True, exist_ok=True)

    fieldnames = [
        "timestamp",
        "device_time_ms",
        "record_id",
        "device_id",
        "device_type",
        "method",
        "value"
    ]

    # Keep the previous CSV if a ZIP is damaged or duplicate files conflict.
    temp_path = None

    try:
        with tempfile.NamedTemporaryFile(mode="w", newline="", encoding="utf-8-sig", dir=processed_data_dir, delete=False) as temp_file:
            temp_path = Path(temp_file.name)
            writer = csv.DictWriter(temp_file, fieldnames=fieldnames)
            writer.writeheader()

            for log_file in log_files:
                print(f"Reading from: {log_file.name}")

                if log_file.suffix.lower() == ".txt":
                    with open(log_file, "rb") as file:
                        parsed, skipped = read_log(file, log_file.name, writer, seen)
                        count += parsed
                        skip += skipped
                else:
                    with zipfile.ZipFile(log_file) as archive:
                        members = sorted(archive.infolist(), key=lambda item: item.filename)

                        for member in members:
                            if member.is_dir() or not member.filename.lower().endswith(".txt"):
                                continue

                            print(f"Reading ZIP: {member.filename}")

                            # Read in memory without extracting paths onto the computer.
                            with archive.open(member) as file:
                                parsed, skipped = read_log(file, member.filename, writer, seen)
                                count += parsed
                                skip += skipped

        if count == 0:
            raise ValueError("No valid sleep records found; the previous CSV was kept.")

        temp_path.replace(output)
    finally:
        if temp_path is not None and temp_path.exists():
            temp_path.unlink()

    print()
    print(f"Parsed records: {count}")
    print(f"Skipped lines: {skip}")
    print(f"Output: {output}")

if __name__ == "__main__":
    parse_log()
