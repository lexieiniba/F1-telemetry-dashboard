"""Download a whole race once and save it in data/, so the app never needs OpenF1 at runtime.
Run from the project root with the venv active, while OpenF1 is open (not during a live session)
Windows that are already saved are skipped.
"""
import glob
import os
import shutil
import sys
import time
import re
from urllib.error import HTTPError


from src.f1_data import (
    WINDOW_SECONDS,
    DataNotFound,
    OpenF1Unavailable,
    build_driver_activity,
    get_circuit_geometry,
    get_driver_locations_window,
    get_driver_telemetry,
    get_session_drivers,
    get_session_duration,
    get_race_start,
    get_session_intervals,
    get_session_laps,
    get_session_positions,
    get_session_results,
    get_session_stints,
    load_session,
)
from src.lib.cache import DATA_DIR, load_json, save_json
from src.lib.settings import CACHE_DIR

PAUSE = 2.5   # seconds to wait between API requests (the free limit is about 30 per minute)
STEP = 3      # keep every 3rd location sample (about one point per second)


class BuildFailed(Exception):
    """One race could not be built, for example because OpenF1 has no data for it.
    Other races can still be built."""


def call_api(label, fn, *args, **kwargs):
    """Run one API call. Retries when OpenF1 is rate limited or slow.
    If OpenF1 is locked (401) the error is raised, since retrying will not help."""
    for _ in range(4):
        try:
            return fn(*args, **kwargs)
        except DataNotFound as e:
            raise BuildFailed(str(e)) from e
        except OpenF1Unavailable as e:
            if e.status == 401:
                raise
            wait = 30 if e.status == 429 else 5
            print(f"  {e} on {label}, waiting {wait} seconds...")
            time.sleep(wait)
        except HTTPError as e:
            if e.code == 404:
                return None   # no data for this request
            raise
    print(f"  giving up on {label} after several tries")
    return None


def build(session_key: int, pause: float = PAUSE):
    print(f"Building session {session_key}")

    try:
        session = load_session(session_key=session_key)
    except DataNotFound as e:
        raise BuildFailed(str(e)) from e
    save_json(f"session_{session_key}", session)   # make sure the session is saved for copy_to_data
    time.sleep(pause)

    duration = get_session_duration(session_key)
    windows = -(-duration // WINDOW_SECONDS)   # round up
    print(f"{session['country_name']} {session['year']}: {duration // 60} minutes, {windows} windows")

    print("Drivers...")
    drivers = call_api("drivers", get_session_drivers, session_key)
    time.sleep(pause)

    print("Driver telemetry...")
    for driver in drivers or []:
        driver_number = driver.get("driver_number")

        if driver_number is None:
            continue

        print(f"  Downloading telemetry for driver {driver_number}...")
        telemetry = call_api(
            f"telemetry for driver {driver_number}",
            get_driver_telemetry,
            session_key,
            int(driver_number)
        )

        if not telemetry:
            raise BuildFailed(
                f"Missing telemetry for driver {driver_number}. "
                "The race was not copied to data."
            )
        time.sleep(pause)

    print("Positions...")
    positions = call_api("positions", get_session_positions, session_key)
    time.sleep(pause)
    if not positions:
        raise BuildFailed("OpenF1 has no position data for this race (it may not have happened yet)")

    print("Race start time...")
    call_api("race start", get_race_start, session_key)
    time.sleep(pause)

    print("Circuit geometry...")
    geometry = call_api("circuit geometry", get_circuit_geometry, session_key)
    time.sleep(pause)
    if not geometry:
        raise BuildFailed("Could not get the circuit geometry")

    for label, fetch in (("Results", get_session_results), ("Tyre stints", get_session_stints),
                         ("Laps", get_session_laps), ("Gaps", get_session_intervals)):
        print(f"{label}...")
        call_api(label.lower(), fetch, session_key)
        time.sleep(pause)

    saved = skipped = empty = 0
    for i in range(windows):
        offset = i * WINDOW_SECONDS
        name = f"locations_{session_key}_{offset}_{WINDOW_SECONDS}"
        if load_json(name) is not None:
            skipped += 1
            continue
        result = call_api(f"window {i + 1}/{windows}", get_driver_locations_window,
                          session_key, offset, WINDOW_SECONDS, STEP)
        if result:
            saved += 1
        else:
            empty += 1
        print(f"  window {i + 1}/{windows} {'saved' if result else 'no data'}")
        time.sleep(pause)


    activity = build_driver_activity(session_key)
    names = {str(d["driver_number"]): d["acronym"] for d in (load_json(f"driverinfo_{session_key}") or [])}
    for number, last_move in sorted(activity.items(), key=lambda kv: kv[1]):
        if last_move < duration - 600:
            when = "never moved" if last_move < 0 else f"stopped moving at {int(last_move // 60)}:{int(last_move % 60):02d}"
            print(f"  {names.get(number, number)}: {when} (the page will hide this car afterwards)")

    # The scheduled end time is longer than the race, so remember where the data really ends.
    with_data = [
        i for i in range(windows)
        if load_json(f"locations_{session_key}_{i * WINDOW_SECONDS}_{WINDOW_SECONDS}") is not None
    ]
    if not with_data:
        raise BuildFailed("OpenF1 has no location data for this race")
    real_duration = (max(with_data) + 1) * WINDOW_SECONDS
    save_json(f"duration_{session_key}", {"duration": real_duration})
    print(f"Race data ends after about {real_duration // 60} minutes")

    print(f"Done: {saved} windows downloaded, {skipped} already saved, {empty} with no data.")
    track_name = f"circuit_geometry_{session['circuit_key']}_{session['year']}"
    copy_to_data(session_key, track_name)

def copy_to_data(session_key: int, track_name: str):
    os.makedirs(DATA_DIR, exist_ok=True)
    names = [f"session_{session_key}", f"driverinfo_{session_key}", f"duration_{session_key}", f"positions_{session_key}", f"racestart_{session_key}", f"activity_{session_key}", f"results_{session_key}", f"stints_{session_key}", f"laps_{session_key}", f"intervals_{session_key}", track_name]
    files = []
    for pattern in names + [f"locations_{session_key}_*", f"telemetry_{session_key}_*"]:
        compressed = glob.glob(os.path.join(CACHE_DIR, f"{pattern}.json.gz"))
        files += compressed
        # an older plain .json file is only copied when there is no compressed version of it
        files += [p for p in glob.glob(os.path.join(CACHE_DIR, f"{pattern}.json")) if p + ".gz" not in compressed]
    total = 0
    for path in files:
        shutil.copy2(path, DATA_DIR)
        total += os.path.getsize(path)
    print(f"Copied {len(files)} files to {DATA_DIR}/ ({total / 1_000_000:.1f} MB)")


def cleanup_old_races(keep_session_keys):
    """
    Remove data files belonging to races outside the keep list.
    Shared circuit geometry files are preserved.
    """
    keep = {str(key) for key in keep_session_keys}

    session_file_pattern = re.compile(
        r"^(?:session|activity|duration|driverinfo|positions|racestart|"
        r"results|stints|laps|intervals)_(\d+)\.json(?:\.gz)?$"
    )

    collection_pattern = re.compile(
        r"^(?:locations|telemetry)_(\d+)_"
    )

    removed = []

    for filename in os.listdir(DATA_DIR):
        session_key = None

        match = session_file_pattern.match(filename)
        if match:
            session_key = match.group(1)
        else:
            match = collection_pattern.match(filename)
            if match:
                session_key = match.group(1)

        if session_key is not None and session_key not in keep:
            path = os.path.join(DATA_DIR, filename)
            os.remove(path)
            removed.append(filename)

    print(f"Removed {len(removed)} files belonging to old races.")



if __name__ == "__main__":
    if len(sys.argv) != 2:
        print("Usage: python -m scripts.build_race <session_key>")
        sys.exit(1)
    try:
        build(int(sys.argv[1]))
    except OpenF1Unavailable as e:
        print(f"{e}. Try again later (a live session may be in progress).")
        sys.exit(1)
    except BuildFailed as e:
        print(f"Could not build this race: {e}")
        sys.exit(1)