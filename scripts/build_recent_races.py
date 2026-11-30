"""Build and validate the five newest completed races before cleaning old data."""

import glob
import gzip
import json
import os

from src.f1_data import get_available_sessions
from src.lib.cache import DATA_DIR
from scripts.build_race import build, cleanup_old_races


def read_data_json(name):
    """Read a JSON file directly from data/, not from the cache."""
    for extension in (".json.gz", ".json"):
        path = os.path.join(DATA_DIR, name + extension)

        if not os.path.isfile(path):
            continue

        try:
            if extension == ".json.gz":
                with gzip.open(path, "rt", encoding="utf-8") as file:
                    return json.load(file)

            with open(path, encoding="utf-8") as file:
                return json.load(file)

        except (json.JSONDecodeError, EOFError, gzip.BadGzipFile):
            return None

    return None


def validate_race(session_key, session):
    """Check that the race bundle was copied and contains required data."""

    track_name = (
        f"circuit_geometry_{session['circuit_key']}_{session['year']}"
    )

    required_files = [
        f"session_{session_key}",
        f"driverinfo_{session_key}",
        f"duration_{session_key}",
        f"positions_{session_key}",
        f"racestart_{session_key}",
        f"activity_{session_key}",
        f"results_{session_key}",
        f"stints_{session_key}",
        f"laps_{session_key}",
        f"intervals_{session_key}",
        track_name,
    ]

    for name in required_files:
        if read_data_json(name) is None:
            raise RuntimeError(
                f"Session {session_key} is missing or has invalid data: {name}"
            )

    drivers = read_data_json(f"driverinfo_{session_key}")

    if not isinstance(drivers, list) or not drivers:
        raise RuntimeError(f"Session {session_key} has no driver information.")

    for driver in drivers:
        number = driver.get("driver_number")

        if number is None:
            raise RuntimeError(
                f"Session {session_key} has a driver without a driver number."
            )

        telemetry = read_data_json(
            f"telemetry_{session_key}_{int(number)}"
        )

        if not telemetry:
            raise RuntimeError(
                f"Session {session_key} is missing telemetry for driver {number}."
            )

    location_files = glob.glob(
        os.path.join(DATA_DIR, f"locations_{session_key}_*.json*")
    )

    if not location_files:
        raise RuntimeError(
            f"Session {session_key} has no location data."
        )

    print(f"Session {session_key}: validation passed.")


def main():
    sessions = get_available_sessions()

    if len(sessions) != 5:
        raise RuntimeError(
            f"Expected 5 completed races, but found {len(sessions)}. "
            "No old race files will be removed."
        )

    session_keys = [session["session_key"] for session in sessions]

    print(f"Preparing these five races: {session_keys}")

    # Build and validate every race before deleting anything.
    for session in sessions:
        session_key = session["session_key"]
        try:
            # Check if the complete race dataset already exists
            validate_race(session_key, session)
            print(f"Session({session_key}): already cached. Skipping build.")

        except RuntimeError:
            # If data is missing or invalid, rebuild the race.
            print(f"Session({session_key}: data is incomplete. Rebuilding.)")
            build(session_key)

    # Cleanup only happens if every race passed validation.
    cleanup_old_races(session_keys)

    print("All five races built and validated successfully.")


if __name__ == "__main__":
    main()
