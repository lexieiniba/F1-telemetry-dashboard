import os
import math
from urllib.request import Request, urlopen
from urllib.error import HTTPError
from urllib.parse import quote
import json
import pandas as pd
from src.lib.settings import setup_cache
from src.lib.season import get_season
from src.lib.cache import load_json, save_json
from datetime import timedelta


setup_cache()


OPENF1_BASE = "https://api.openf1.org/v1"

HEADERS = {'User-Agent': 'Mozilla/5.0'}


FETCH_TIMEOUT = 15 # seconds to wait for OpenF1

class OpenF1Unavailable(Exception):
    # OpenF1 cannot be used right now: locked during a live session (401), rate limited (429),
    # having a server problem (5xx), too slow, or unreachable. `status` holds the HTTP code
    # when there is one. A 404 is not in this group: it means "no data for this request"
    def __init__(self, message: str, status: int | None = None):
        super().__init__(message)
        self.status = status

class DataNotFound(ValueError):
    # OpenF1 is working, but has no data (unknown session, or a race
    # that has not happened yet)
    pass


def fetch_json(url: str, timeout: int = FETCH_TIMEOUT):
    # Ask OpenF1 for a URL and return the parsed JSON
    req = Request(url, headers=HEADERS)
    try:
        with urlopen(req, timeout=timeout) as response:
            return json.loads(response.read().decode('utf-8'))
    except HTTPError as e:
        if e.code == 401:
            raise OpenF1Unavailable("OpenF1 is locked during a live session", status=401) from e
        if e.code == 429:
            raise OpenF1Unavailable("OpenF1 rate limit reached", status=429) from e
        if e.code >= 500:
            raise OpenF1Unavailable(f"OpenF1 server error ({e.code})", status=e.code) from e
        if e.code == 404:
            return []
        raise    
    except OSError as e:    # timeouts, connection problems, no internet
        raise OpenF1Unavailable(f"Could not reach OpenF1: {e}") from e




def load_season_sessions(season: int):
    return load_json(f"sessions_{season}") or []

def get_available_sessions(season: int | None = None):
    if season is None:
        season = get_season()

    cache_name = f"sessions_{season}"
    url = f"{OPENF1_BASE}/sessions?year={season}&session_name=Race"

    try:
        sessions = fetch_json(url)

        if sessions:
            save_json(cache_name, sessions)
        else:
            sessions = load_json(cache_name) or []

    except OpenF1Unavailable:
        sessions = load_json(cache_name) or []

    except Exception as e:
        print(f"Could not refresh race sessions: {e}")
        sessions = load_json(cache_name) or []

    now = pd.Timestamp.now(tz="UTC")
    completed_races = []

    for session in sessions:
        date_end = session.get("date_end")

        if not date_end:
            continue

        try:
            end_time = pd.Timestamp(date_end)

            if end_time.tzinfo is None:
                end_time = end_time.tz_localize("UTC")

            if end_time < now:
                completed_races.append(session)

        except (ValueError, TypeError):
            continue

    completed_races.sort(
        key=lambda session: session.get("date_start", ""),
        reverse=True
    )

    return completed_races[:5]


def get_bundled_sessions():
    sessions = []

    for filename in os.listdir("data"):
        if filename.startswith("session_") and filename.endswith(".json.gz"):
            session_key = filename.removeprefix("session_").removesuffix(".json.gz")

            session = load_json(f"session_{session_key}")

            if session:
                sessions.append(session)

    sessions.sort(
        key=lambda session: session.get("date_start", ""),
        reverse=True
    )

    return sessions[:5]

def load_session(grand_prix: str | int = None, session_type: str = None, year: int = None, session_key: int = None):
    # Look up a session either by session_key, or by country + session type + year
    if session_key is not None:
        cached = load_json(f"session_{session_key}")
        if cached:
            return cached
        url = f"{OPENF1_BASE}/sessions?session_key={session_key}"
    else:
        if year is None:
            year = int(get_season())
        url = f"{OPENF1_BASE}/sessions?year={year}&country_name={grand_prix}&session_name={session_type}"

    try:
        data = fetch_json(url)
    except OpenF1Unavailable:
        raise
    except Exception as e:
        print(f"load_session error: {e}")
        data = []
        
    if not data:
        raise ValueError(f"No session found for {year} {grand_prix} {session_type}")

    session = data[0]
    # Add meeting information
    meeting_key = session.get("meeting_key")

    if meeting_key is not None:
        try:
            meeting_data = fetch_json(
                f"{OPENF1_BASE}/meetings?meeting_key={meeting_key}"
            )
            if meeting_data:
                session["meeting_name"] = meeting_data[0].get("meeting_name")
        except Exception as e:
            print(f"Could not load meeting information: {e}")
            session["meeting_name"] = None

    if session_key is not None:
        save_json(f"session_{session_key}", data[0])
    return session



def get_session_drivers(session_key: int):
    cached = load_json(f"driverinfo_{session_key}")
    if cached:
        return cached

    url =f"{OPENF1_BASE}/drivers?session_key={session_key}"
    data = fetch_json(url)

    drivers = [
        {
            "driver_number": d.get("driver_number"),
            "acronym": d.get("name_acronym", "---"),
            "full_name": d.get("full_name", ""),
            "team": d.get("team_name", ""),
            "team_colour": d.get("team_colour") or "64748b",
            "headshot_url": d.get("headshot_url") or "",
        }
        for d in data if d.get("driver_number")
    ]

    if drivers:
        save_json(f"driverinfo_{session_key}", drivers)
    return drivers

def get_session_positions(session_key: int):
    #Every position change in the session as [seconds since session start, driver_number, position]
    #One request for the entire session
    cache_name = f"positions_{session_key}"
    cached = load_json(cache_name)
    if cached:
        return cached

    session = load_session(session_key=session_key)
    start = pd.Timestamp(session['date_start'])

    url = f"{OPENF1_BASE}/position?session_key={session_key}"
    raw = fetch_json(url)

    changes = []
    for row in raw:
        if row.get('date') is None or row.get('driver_number') is None or row.get('position') is None:
            continue
        seconds = (pd.Timestamp(row['date']) - start).total_seconds()
        changes.append([round(seconds, 1), row['driver_number'], row['position']])
    changes.sort()

    if changes:
        save_json(cache_name, changes)
    return changes


def get_session_results(session_key: int):
    cache_name = f"results_{session_key}"
    cached = load_json(cache_name)
    if cached:
        return cached

    url = f"{OPENF1_BASE}/session_result?session_key={session_key}"
    raw = fetch_json(url)

    results = [
        {
            "driver_number": row.get("driver_number"),
            "position": row.get("position"),
            "dnf": row.get("dnf", False),
            "dns": row.get("dns", False),
            "dsq": row.get("dsq", False),
            "gap_to_leader": row.get("gap_to_leader"),
            "number_of_laps": row.get("number_of_laps"),
        }
        for row in raw
        if row.get("driver_number") is not None
    ]

    if results:
        save_json(cache_name, results)

    return results


def get_session_stints(session_key: int):
    cache_name = f"stints_{session_key}"
    cached = load_json(cache_name)
    if cached:
        return cached

    url = f"{OPENF1_BASE}/stints?session_key={session_key}"
    raw = fetch_json(url)

    stints = [
        {
            "driver_number": row.get("driver_number"),
            "stint_number": row.get("stint_number"),
            "lap_start": row.get("lap_start"),
            "lap_end": row.get("lap_end"),
            "compound": row.get("compound"),
            "tyre_age_at_start": row.get("tyre_age_at_start"),
        }
        for row in raw
        if row.get("driver_number") is not None
    ]

    if stints:
        save_json(cache_name, stints)

    return stints


def get_session_laps(session_key: int):
    cache_name = f"laps_{session_key}"
    cached = load_json(cache_name)
    if cached:
        return cached

    session = load_session(session_key=session_key)
    start = pd.Timestamp(session["date_start"])

    url = f"{OPENF1_BASE}/laps?session_key={session_key}"
    raw = fetch_json(url)

    laps = []

    for row in raw:
        if (
            row.get("driver_number") is None
            or row.get("lap_number") is None
            or row.get("date_start") is None
        ):
            continue

        seconds = (
            pd.Timestamp(row["date_start"]) - start
        ).total_seconds()

        laps.append({
            "driver_number": row["driver_number"],
            "lap_number": row["lap_number"],
            "t": round(seconds, 1),
        })

    laps.sort(key=lambda row: (row["driver_number"], row["t"]))

    if laps:
        save_json(cache_name, laps)

    return laps

def get_session_intervals(session_key: int):
    cache_name = f"intervals_{session_key}"
    cached = load_json(cache_name)
    if cached:
        return cached

    session = load_session(session_key=session_key)
    start = pd.Timestamp(session["date_start"])

    url = f"{OPENF1_BASE}/intervals?session_key={session_key}"
    raw = fetch_json(url)

    intervals = []

    for row in raw:
        if (
            row.get("driver_number") is None
            or row.get("date") is None
        ):
            continue

        seconds = (
            pd.Timestamp(row["date"]) - start
        ).total_seconds()

        intervals.append({
            "driver_number": row["driver_number"],
            "t": round(seconds, 1),
            "gap_to_leader": row.get("gap_to_leader"),
        })

    intervals.sort(
        key=lambda row: (row["driver_number"], row["t"])
    )

    if intervals:
        save_json(cache_name, intervals)

    return intervals


def get_starting_grid(session_key: int):
    cache_name = f"starting_grid_{session_key}"
    cached = load_json(cache_name)
    if cached:
        return cached

    url = f"{OPENF1_BASE}/starting_grid?session_key={session_key}"
    raw = fetch_json(url)

    grid = [
        {
            "driver_number": row.get("driver_number"),
            "position": row.get("position"),
        }
        for row in raw
        if row.get("driver_number") is not None
    ]

    if grid:
        save_json(cache_name, grid)

    return grid


def get_race_start(session_key: int, allow_api: bool = True) -> float:
    # Seconds after the session start when the race itself begins (lap 1 starts at lights out).
    # The session starts earlier, with the formation lap. Take the middle lap-1 start time
    # across all drivers. Returns 0 when it is not known.
    cache_name = f"racestart_{session_key}"
    cached = load_json(cache_name)
    if cached is not None:
        return cached["offset"]
    if not allow_api:
        return 0.0

    session = load_session(session_key=session_key)
    if session.get('session_name') not in ('Race', 'Sprint'):
        return 0.0
    start = pd.Timestamp(session['date_start'])

    url = f"{OPENF1_BASE}/laps?session_key={session_key}&lap_number=1"
    laps = fetch_json(url)

    starts = sorted(pd.Timestamp(lap['date_start']) for lap in laps if lap.get('date_start'))
    if not starts:
        return 0.0
    offset = round((starts[len(starts) // 2] - start).total_seconds(), 1)
    save_json(cache_name, {"offset": offset})
    return offset

def _load_location_samples(session_key: int):
    # Every saved location sample for the whole session
    # Sort by time
    windows = -(-get_session_duration(session_key) // WINDOW_SECONDS)
    samples = {}
    for i in range(windows):
        offset = i * WINDOW_SECONDS
        chunk = load_json(f"locations_{session_key}_{offset}_{WINDOW_SECONDS}") or {}
        for number, points in chunk.items():
            if points:
                samples.setdefault(number, []).extend((p['t'] + offset, p['x'], p['y']) for p in points)
    for points in samples.values():
        points.sort()
    return samples

def _last_move_time(points, radius: float):
    # The last time the car was farther than `radius` from the spot where it finally stopped.
    # Returns -1 if it never was, which means the car never moved.
    _, final_x, final_y = points[-1]
    for t, x, y in reversed(points):
        if math.hypot(x - final_x, y - final_y) > radius:
            return round(t, 1)
    return -1

def build_driver_activity(session_key: int):
    # For each driver, the last time (seconds after the session start) the car moved.
    # After that moment the car is parked or retired, and the page stops drawing it.
    samples = _load_location_samples(session_key)
    if not samples:
        return {}

    xs = [x for points in samples.values() for _, x, _ in points]
    ys = [y for points in samples.values() for _, _, y in points]
    radius = 0.01 * max(max(xs) - min(xs), max(ys) - min(ys))   # 1% of the track size

    activity = {number: _last_move_time(points, radius) for number, points in samples.items()}
    save_json(f"activity_{session_key}", activity)
    return activity

def get_driver_activity(session_key: int):
    # The saved result of build_driver_activity, or an empty dict if there is none
    return load_json(f"activity_{session_key}") or {}

WINDOW_SECONDS = 120
def get_session_duration(session_key: int):
    saved = load_json(f"duration_{session_key}")
    if saved:
        return saved["duration"]
    session = load_session(session_key=session_key)
    start = pd.Timestamp(session['date_start'])
    end = pd.Timestamp(session['date_end'])
    return int((end - start).total_seconds())

def get_driver_locations_window(session_key: int, offset: int = 0, duration: int = 120, step: int = 2):
    # Positions of ALL drivers for a short time window, using a single API request
    # (the free API only allows ~30 requests per minute, so never loop over drivers).
    # offset = seconds after the session start, duration = length of the window in seconds.
    duration = min(duration, 300)  # keep the response a reasonable size
    cache_name = f"locations_{session_key}_{offset}_{duration}"
    cached = load_json(cache_name)
    if cached:
        return cached
    if load_json(f"duration_{session_key}") is not None:
        return {}
    

    session = load_session(session_key=session_key)
    start = pd.Timestamp(session['date_start']) + pd.Timedelta(seconds=offset)
    end = start + pd.Timedelta(seconds=duration)

    url = (
        f"{OPENF1_BASE}/location?session_key={session_key}"
        f"&date>={quote(start.isoformat(), safe='')}&date<={quote(end.isoformat(), safe='')}"
    )
    raw = fetch_json(url)

    by_driver = {}
    for pt in raw:
        if pt.get('x') is None or pt.get('y') is None or pt.get('driver_number') is None:
            continue
        seconds = (pd.Timestamp(pt['date']) - start).total_seconds()
        by_driver.setdefault(str(pt['driver_number']), []).append(
            {'t': round(seconds, 2), 'x': pt['x'], 'y': pt['y']}
        )

    # sort by time, then keep every `step`-th point to shrink the data
    result = {}
    for number, points in by_driver.items():
        points.sort(key=lambda p: p['t'])
        result[number] = points[::step]

    if result:
        save_json(cache_name, result)
    return result


def load_driver_telemetry(session_key: int, driver_number: int = 1) -> pd.DataFrame:
    url = f"{OPENF1_BASE}/car_data?session_key={session_key}&driver_number={driver_number}"
    raw_data = fetch_json(url, timeout=TELEMETRY_TIMEOUT)
        
    df = pd.DataFrame(raw_data)
    
    if not df.empty:
        df = df.rename(columns={
            'speed': 'Speed',
            'throttle': 'Throttle',
            'brake': 'Brake',
            'n_gear': 'Gear',
            'rpm': 'RPM',
            'date': 'Time'
        })
    return df

TELEMETRY_STEP = 2       # keep every 2nd sample (about two per second)
TELEMETRY_TIMEOUT = 60   # a whole race for one driver is a big response, so wait longer than usual
TELEMETRY_FIELDS = ("Speed", "Throttle", "Brake", "Gear", "RPM", "drs")


def _compact_telemetry(df: pd.DataFrame, start: pd.Timestamp):
    # Columns instead of one record per sample, and time as small differences in milliseconds.
    df = df.iloc[::TELEMETRY_STEP]
    times = [round((pd.Timestamp(t) - start).total_seconds() * 1000) for t in df["Time"]]
    data = {"dt": [times[0]] + [b - a for a, b in zip(times, times[1:])]}   # first value is the offset from the start
    for field in TELEMETRY_FIELDS:
        if field in df:
            data[field] = df[field].astype(object).where(df[field].notna(), None).tolist()   # NaN is not valid JSON
        else:
            data[field] = [None] * len(times)
    return data


def _expand_telemetry(data, start: pd.Timestamp):
    # Turn the compact form back into records, the same shape the page has always received.
    base = start.to_pydatetime()
    records = []
    t = 0
    for i, delta in enumerate(data["dt"]):
        t += delta
        record = {"Time": (base + timedelta(milliseconds=t)).isoformat()}
        for field in TELEMETRY_FIELDS:
            record[field] = data[field][i]
        records.append(record)
    return records


def get_driver_telemetry(session_key: int, driver_number: int):
    # One driver's telemetry for the whole session, as a list of records.
    # It is saved in compact form the first time, and read from the saved file after that.
    session = load_session(session_key=session_key)
    start = pd.Timestamp(session["date_start"])

    cache_name = f"telemetry_{session_key}_{driver_number}"
    saved = load_json(cache_name)
    if saved is None:
        df = load_driver_telemetry(session_key, driver_number)
        if df.empty:
            return []
        saved = _compact_telemetry(df, start)
        save_json(cache_name, saved)
    return _expand_telemetry(saved, start)

def get_circuit_geometry(session_key: int):
    session = load_session(session_key=session_key)

    circuit_key = session.get("circuit_key")
    year = session.get("year")

    if not circuit_key or not year:
        raise DataNotFound("Circuit information is unavailable")

    cache_name = f"circuit_geometry_{circuit_key}_{year}"

    cached = load_json(cache_name)
    if cached:
        return cached

    url = (
        f"https://api.multiviewer.app/api/v1/circuits/"
        f"{circuit_key}/{year}"
    )

    geometry = fetch_json(url)

    if not isinstance(geometry, dict) or not geometry.get("x") or not geometry.get("y"):
        raise DataNotFound("Circuit geometry is unavailable")

    save_json(cache_name, geometry)

    return geometry