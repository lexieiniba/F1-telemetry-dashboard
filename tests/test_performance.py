# Initial performance measurements:
# Cached race loading: 1.29 ms
# Telemetry API response: 243.42 ms
# Telemetry records returned: 15,717
import time

from fastapi.testclient import TestClient

from main import app
from src.f1_data import get_bundled_sessions, get_session_drivers


client = TestClient(app)


def test_cached_race_loading():
    start = time.perf_counter()

    sessions = get_bundled_sessions()

    elapsed = time.perf_counter() - start

    assert len(sessions) == 5

    print("\n--- Cached Race Loading ---")
    print(f"Load time: {elapsed * 1000:.2f} ms")


def test_telemetry_endpoint_performance():
    sessions = get_bundled_sessions()
    session_key = sessions[0]["session_key"]

    drivers = get_session_drivers(session_key)
    assert drivers

    driver_number = drivers[0]["driver_number"]

    start = time.perf_counter()

    response = client.get(
        f"/api/telemetry/{session_key}/{driver_number}"
    )

    elapsed = time.perf_counter() - start

    assert response.status_code == 200

    print("Telemetry API Performance")
    print(f"Session: {session_key}")
    print(f"Driver: {driver_number}")
    print(f"Response time: {elapsed * 1000:.2f} ms")
    print(f"Telemetry records returned: {len(response.json()):,}")
