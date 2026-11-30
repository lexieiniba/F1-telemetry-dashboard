# Data volume across 5 bundled F1 races:
# - 1,958,636 telemetry samples
# - 958,105 location points
# - 110 telemetry files
# - 262 location files
# - 14.07 MB compressed dataset

import gzip
import json
from pathlib import Path


DATA_DIR = Path(__file__).resolve().parents[1] / "data"


def read_json(path):
    if path.name.endswith(".gz"):
        with gzip.open(path, "rt", encoding="utf-8") as file:
            return json.load(file)

    with open(path, encoding="utf-8") as file:
        return json.load(file)


def test_race_data_volume():
    files = list(DATA_DIR.glob("*.json.gz"))

    session_files = [
        path for path in files
        if path.name.startswith("session_")
    ]

    telemetry_files = [
        path for path in files
        if path.name.startswith("telemetry_")
    ]

    location_files = [
        path for path in files
        if path.name.startswith("locations_")
    ]

    telemetry_samples = 0

    for path in telemetry_files:
        data = read_json(path)
        telemetry_samples += len(data.get("dt", []))

    location_points = 0

    for path in location_files:
        data = read_json(path)
        location_points += sum(
            len(points) for points in data.values()
        )

    total_size = sum(path.stat().st_size for path in files)
    size_mb = total_size / (1024 * 1024)

    assert len(session_files) == 5
    assert telemetry_samples > 0
    assert location_points > 0

    print("F1 Dashboard Data Volume")
    print(f"Bundled races: {len(session_files)}")
    print(f"Telemetry files: {len(telemetry_files)}")
    print(f"Telemetry samples: {telemetry_samples:,}")
    print(f"Location files: {len(location_files)}")
    print(f"Location points: {location_points:,}")
    print(f"Compressed data size: {size_mb:.2f} MB")
