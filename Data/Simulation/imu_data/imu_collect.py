"""Collect raw ABF2 BLE notifications. Stop with Ctrl+C."""

import asyncio
import json
import time
from datetime import datetime
from pathlib import Path

from bleak import BleakClient, BleakScanner

DEVICE_ADDRESS = "6AF29818-E1A5-3CC7-7B37-7494FE2CD23B"
SERVICE_UUID = "0000abf0-0000-1000-8000-00805f9b34fb"
CHAR_UUID = "0000abf2-0000-1000-8000-00805f9b34fb"


async def main():
    print("Searching for IMU device...", flush=True)

    device = await BleakScanner.find_device_by_address(
        DEVICE_ADDRESS,
        timeout=15.0
    )

    if device is None:
        print(
            "IMU device not found. Please make sure the device is powered on "
            "and disconnected from the phone."
        )
        return

    disconnected = asyncio.Event()

    def on_disconnect(client):
        disconnected.set()

    print(f"Connecting to {device.name}...", flush=True)

    async with BleakClient(
        device,
        timeout=20.0,
        disconnected_callback=on_disconnect
    ) as client:

        service = client.services.get_service(SERVICE_UUID)
        char = service.get_characteristic(CHAR_UUID) if service else None

        if char is None:
            print("ABF2 characteristic was not found under ABF0.")
            print("Available services and characteristics:")

            for svc in client.services:
                print(f"Service: {svc.uuid}")

                for ch in svc.characteristics:
                    print(f"  {ch.uuid} {ch.properties}")

            return

        if "notify" not in char.properties:
            print(
                f"ABF2 does not support notifications. "
                f"Properties: {char.properties}"
            )
            return

        log_dir = Path(__file__).resolve().parent / "imu_logs"
        log_dir.mkdir(exist_ok=True)

        filename = datetime.now().strftime(
            "imu_%Y%m%d_%H%M%S_%f.jsonl"
        )

        log_path = log_dir / filename

        count = 0
        started = time.monotonic()
        subscribed = False

        # Save one notification per line.
        # The timestamp represents the time when the Mac received the data,
        # not the original sampling time from the IMU device.
        with log_path.open(
            "x",
            encoding="utf-8",
            buffering=1
        ) as log:

            def on_data(sender, data):
                nonlocal count

                count += 1

                record = {
                    "timestamp": datetime.now()
                    .astimezone()
                    .isoformat(timespec="milliseconds"),

                    "elapsed_s": round(
                        time.monotonic() - started,
                        6
                    ),

                    "notification_index": count,

                    "byte_count": len(data),

                    "raw_hex": data.hex(" ").upper(),
                }

                log.write(
                    json.dumps(
                        record,
                        ensure_ascii=False
                    ) + "\n"
                )

                print(
                    f"{record['timestamp']} | "
                    f"#{count} | "
                    f"{len(data)} bytes | "
                    f"{record['raw_hex']}",
                    flush=True,
                )

            try:
                await client.start_notify(char, on_data)
                subscribed = True

                print(
                    "Connected and subscribed to ABF2. "
                    "Press Ctrl+C to stop."
                )

                print(
                    f"Saving data to: {log_path}",
                    flush=True
                )

                await disconnected.wait()

                print("\nThe device has disconnected.")

            finally:
                try:
                    if subscribed and client.is_connected:
                        await client.stop_notify(char)

                finally:
                    duration = time.monotonic() - started

                    print(
                        f"\nSaved {count} notifications "
                        f"over {duration:.1f} seconds."
                    )

                    print(
                        f"Log file: {log_path}"
                    )


if __name__ == "__main__":
    try:
        asyncio.run(main())

    except KeyboardInterrupt:
        print("Data collection stopped.")

    except Exception as exc:
        print(
            f"Data collection error: "
            f"{type(exc).__name__}: {exc}"
        )

        raise SystemExit(1)
