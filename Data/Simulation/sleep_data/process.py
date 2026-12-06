import subprocess
import sys
from pathlib import Path


base_dir = Path(__file__).parent

# Define the execute order of the script
order = [
    ("Parsing raw sleep data", base_dir / "parser.py"),
    ("Generating daily sleep analytics", base_dir / "analytics.py"),
    ("Generating nightly trend data", base_dir / "trend.py"),
    ("Generating personal baseline", base_dir / "baseline.py"),
    ("Exporting data for frontend", base_dir / "export_frontend.py"),
]


def run_step(name, script_path):
    print()
    print("=" * 60)
    print(name)
    print("=" * 60)

    result = subprocess.run([sys.executable, str(script_path)])

    if result.returncode != 0:
        print()
        print(f"Processing failed at: {name}")
        sys.exit(result.returncode)

    print(f"Completed: {name}")


def main():
    print()
    print("Starting sleep data processing.")

    # Run the script in order
    for name, script_path in order:
        run_step(name, script_path)

    print()
    print("=" * 60)
    print("Sleep data processing completed successfully.")
    print("=" * 60)


if __name__ == "__main__":
    main()
