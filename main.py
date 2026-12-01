from fastapi import FastAPI, HTTPException, Request, Query
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.gzip import GZipMiddleware
from src.f1_data import  get_bundled_sessions, get_session_drivers, get_driver_locations_window, get_session_duration, WINDOW_SECONDS, get_session_positions, get_race_start, get_driver_activity, OpenF1Unavailable, DataNotFound, get_driver_telemetry, load_session, get_circuit_geometry, get_session_results, get_session_stints, get_session_laps, get_session_intervals
from src.interfaces.race_selection import get_races_html
from src.interfaces.dashboard import get_dashboard_html
import traceback
from pathlib import Path

app = FastAPI(title="F1 Telemetry Dashboard")
app.add_middleware(GZipMiddleware, minimum_size=1000)   # compress large JSON responses on the way to the browser
BASE_DIR = Path(__file__).resolve().parent
app.mount("/static", StaticFiles(directory=BASE_DIR / "static"), name="static")

def to_http_error(e: Exception) -> HTTPException:
    # The details stay in the server log. The browser only gets a short, safe message.
    if isinstance(e, DataNotFound):
        print(f"Not found: {e}")
        return HTTPException(status_code=404, detail="This race isn't available.")
    if isinstance(e, OpenF1Unavailable):
        print(f"OpenF1 unavailable: {e}")
        return HTTPException(status_code=503, detail="Race data is temporarily unavailable. Please try again later.")
    traceback.print_exc()    # anything else is unexpected, so keep the full traceback
    return HTTPException(status_code=500, detail="Something went wrong on the server.")


@app.get("/", response_class=HTMLResponse)
def list_races():
    sessions = get_bundled_sessions()
    return get_races_html(sessions)

@app.get("/dashboard/{session_key}", response_class=HTMLResponse)
async def dashboard_view(session_key: int):
    try:
        return get_dashboard_html(session_key)
    except Exception as e:
        raise to_http_error(e)

@app.get("/api/drivers/{session_key}")
def drivers_endpoint(session_key: int):
    try:
        return get_session_drivers(session_key)
    except Exception as e:
        raise to_http_error(e)

@app.get("/api/locations/{session_key}")
def locations_endpoint(
    session_key: int,
    offset: int = Query(0, ge=0, le=21600),               # seconds after the session start, up to 6 hours
    duration: int = Query(WINDOW_SECONDS, ge=1, le=300),  # length of the chunk, up to 5 minutes
):
    try:
        return get_driver_locations_window(session_key, offset, duration)
    except Exception as e:
        raise to_http_error(e)


@app.get("/api/session/{session_key}")
def session_endpoint(session_key: int):
    try:
        session = load_session(session_key=session_key)

        return {"duration": get_session_duration(session_key), 
                "window": WINDOW_SECONDS,
                "race_start":get_race_start(session_key, allow_api=False),
                "active_until": get_driver_activity(session_key),

                # Session Information
                "meeting_key": session.get("meeting_key"),
                "meeting_name": session.get("meeting_name"),
                "session_name": session.get("session_name"),
                "circuit_short_name": session.get("circuit_short_name"),
                "session_start": session.get("date_start"),
                }
    except Exception as e:
        raise to_http_error(e)
        
        
@app.get("/api/positions/{session_key}")
def positions_endpoint(session_key: int):
    try:
        return get_session_positions(session_key)
    except Exception as e:
        raise to_http_error(e)

@app.get("/api/results/{session_key}")
def results_endpoint(session_key: int):
    try:
        return get_session_results(session_key)
    except Exception as e:
        raise to_http_error(e)

@app.get("/api/stints/{session_key}")
def stints_endpoint(session_key: int):
    try:
        return get_session_stints(session_key)
    except Exception as e:
        raise to_http_error(e)


@app.get("/api/laps/{session_key}")
def laps_endpoint(session_key: int):
    try:
        return get_session_laps(session_key)
    except Exception as e:
        raise to_http_error(e)

@app.get("/api/intervals/{session_key}")
def intervals_endpoint(session_key: int):
    try:
        return get_session_intervals(session_key)
    except Exception as e:
        raise to_http_error(e)

@app.get("/api/telemetry/{session_key}/{driver_number}")
def telemetry_endpoint(session_key: int, driver_number: int):
    try:
        telemetry = get_driver_telemetry(session_key, driver_number)
        return telemetry
    except Exception as e:
        raise to_http_error(e)

@app.get("/api/circuit-geometry/{session_key}")
def circuit_geometry_endpoint(session_key: int):
    try:
        return get_circuit_geometry(session_key)
    except Exception as e:
        raise to_http_error(e)