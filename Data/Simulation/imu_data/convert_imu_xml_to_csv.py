import csv
import struct
import xml.etree.ElementTree as ET

from pathlib import Path

raw_data_dir = Path(__file__).parent/"raw"
output = Path(__file__).parent/"imu_data.csv"

sample_size = 16


def parse_value(value):
    value = value.strip()

    if value.lower().startswith("0x"):
        value = value[2:]

    try:
        data = bytes.fromhex(value)
    except ValueError:
        return None

    if not data or len(data) % sample_size != 0:
        return None

    samples = []

    for offset in range(0, len(data), sample_size):
        sample = struct.unpack(">hhhhhhI", data[offset:offset + sample_size])
        samples.append(sample)

    return samples


def parse_imu():
    rows = []
    skipped_blocks = 0

    xml_files = sorted(raw_data_dir.glob("*.xml"))

    if not xml_files:
        print("No .xml files found in the raw data folder!")
        return

    for xml_file in xml_files:
        print(f"Reading from: {xml_file.name}")

        try:
            root = ET.parse(xml_file).getroot()
        except ET.ParseError:
            print(f"Skipping invalid XML file: {xml_file.name}")
            continue

        activity = root.attrib.get("name", xml_file.stem)
        sample_index = 0

        for block_index, element in enumerate(root.iter("assert-value"), start=1):
            value = element.attrib.get("value")

            if value is None:
                skipped_blocks += 1
                continue

            samples = parse_value(value)

            if samples is None:
                skipped_blocks += 1
                continue

            for sample_in_block, sample in enumerate(samples, start=1):
                sample_index += 1
                ax, ay, az, gx, gy, gz, timestamp_or_counter = sample

                rows.append({
                    "source_file": xml_file.name,
                    "activity": activity,
                    "block_index": block_index,
                    "sample_index": sample_index,
                    "sample_in_block": sample_in_block,
                    "ax": ax,
                    "ay": ay,
                    "az": az,
                    "gx": gx,
                    "gy": gy,
                    "gz": gz,
                    "timestamp_or_counter": timestamp_or_counter
                })

    fieldnames = [
        "source_file",
        "activity",
        "block_index",
        "sample_index",
        "sample_in_block",
        "ax",
        "ay",
        "az",
        "gx",
        "gy",
        "gz",
        "timestamp_or_counter"
    ]

    with open(output, "w", newline="", encoding="utf-8-sig") as file:
        writer = csv.DictWriter(file, fieldnames=fieldnames)

        # Write the parsed IMU data into the output file
        writer.writeheader()
        writer.writerows(rows)

    print()
    print(f"Parsed samples: {len(rows)}")
    print(f"Skipped blocks: {skipped_blocks}")
    print(f"Output: {output}")


if __name__ == "__main__":
    parse_imu()
