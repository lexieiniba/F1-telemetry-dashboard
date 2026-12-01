# F1 Telemetry Dashboard

An interactive Formula 1 race telemetry web application that allows users to explore historical race sessions, visualize driver positions on circuit maps, and inspect individual driver telemetry including speed, throttle, brake, gear, and RPM.

Race data is processed and stored locally in compressed datasets, allowing users to explore historical sessions without relying on runtime API requests


[View the F1 Telemetry Dashboard](https://f1-telemetry-dashboard-phi.vercel.app/)

![F1 Telemetry Dashboard](images/F1%20Telemetry%20Dashboard.png)

# Setup

You need Python 3.12 or newer. The dashboard loads Tailwind CSS and fonts from CDNs, so an internet connection is required for the intended appearance. No API key is needed. 

The repository includes prebuilt datasets for the five most recent completed races, so the dashboard can be run immediately after installing the dependencies.

# 1. Clone the repository

```bash
git clone https://github.com/lexieiniba/F1-telemetry-dashboard.git
cd F1-telemetry-dashboard
```

# 2. Create a virtual environment

```bash
python -m venv venv
```

Activate it:

**Windows (PowerShell):**
```powershell
venv\Scripts\Activate.ps1
```

**macOS / Linux:**
```bash
source venv/bin/activate
```

# 3. Install dependencies

```bash
pip install -r requirements.txt
```

# 4. Start the application

```bash
python -m uvicorn main:app --reload
```

# 5. Open the dashboard

Visit:

http://127.0.0.1:8000

Select a race to explore its telemetry.

bash
# Build one race (use a session key from OpenF1)
python -m scripts.build_race 11428

# Rebuild the five newest races and remove older ones (what the GitHub Action runs)
python -m scripts.build_recent_races

# Build every finished race of a season (large: several MB per race)
python -m scripts.build_season --limit 3

Notes:

OpenF1 blocks access during live sessions, and its free tier has a request limit. The build scripts pace their requests, retry when rate limited, and stop with a clear message if OpenF1 is locked. Just run them again later.
python -m scripts.compress_data compresses any plain .json files in data/.
python -m scripts.measure <session_key> times a dashboard data load with and without saved data.

# Features
Race Replay Visualization: Watch historical races unfold with animated-time driver positions on circuit maps. Drivers appear as team-colored dots on the circuit outline. Cars that never started, or have stopped for good, are hidden.
Live leaderboard: Follow driver positions, tyre compounds, team information, and gaps between drivers.
Driver Status: Drivers who retire are marked as (DNF) and drivers who did not start are marked as (DNS).
Driver Telemetry: View speed, throttle, brake, gear, and RPM for selected drivers, with corresponding speed, throttle, and brake charts.
Interactive Controls: Play, pause, and navigate through the race timeline, and adjust speeds from 0.5x to 60x. 
Session information bar: View race information (Grand Prix, session type, circuit, and date).

# Architecture
The free OpenF1 API is rate limited and blocks requests during live sessions (it answers with HTTP 401). An app that called it on every page view would break on race weekends, so the project is split into two stages:

BUILD TIME                         RUN TIME

OpenF1 API                         Browser
     |                                |
     v                                v
Python data pipeline               FastAPI
     |                                |
     v                                v
Compressed JSON datasets  ------>  Local data loading

Build time: scripts/build_race.py downloads one race and saves everything the dashboard needs: session details, drivers, car positions (in 2-minute chunks), position changes, laps, tyre stints, gaps, results, per-driver telemetry, and the circuit outline. It also works out a few things that need the whole race, such as when the lights go out and which cars stopped moving.

Run time. The server reads those files. The browser loads car positions in 2-minute chunks as you move through the race, prefetches the next chunk, and blends between samples so movement looks smooth.

Only the five most recent completed races are kept in data/ (about 3 MB per race, about 15 MB in total). A GitHub Action (.github/workflows/update-race-data.yml) runs every Monday at 06:00 UTC, and can also be started by hand. It:

- finds the five newest completed races,
- builds any that are missing,
- validates that every required file exists for all five,
- only then deletes the files of older races, and commits the result.

If anything fails validation, nothing is deleted.

# Technology Stack
Backend:
    - Python: Data processing and backend logic
    - FastAPI: API endpoints
    - Uvicorn
    - Pandas: 
Frontend: 
    - JavaScript: Interactive Frontend
    - HTML
    - Tailwind CSS (CDN)
    - Fonts: Chakra Petch
Data:
    - OPENF1 API: Source of race and telemetry data
Automation:
    - GitHub Actions: Automated data updates
Deployment:
    - Vercel

# API Endpoints
GET /: Race selection page (lists the bundled races)
GET /dashboard/{session_key}: Dashboard page
GET /api/session/{session_key}: Race length, chunk size, lights-out time, and which cars stopped
GET /api/drivers/{session_key}: Drivers, teams, team colours, photos
GET /api/locations/{session_key}?offset=&duration=: Car positions for a time window
GET /api/positions/{session_key}: Race position changes
GET /api/results/{session_key}: Final results
GET /api/stints/{session_key}: Tyre stints
GET /api/laps/{session_key}: Lap data
GET /api/intervals/{session_key}: Gaps between drivers
GET /api/telemetry/{session_key}/{driver_number}: One driver's telemetry
GET /api/circuit-geometry/{session_key}: Circuit Outline

Errors are explicit: 404 when a race isn't available, 503 when the data source is temporarily unavailable, and 422 for invalid parameters. Internal details are logged on the server and never sent to the browser.

# Project Structure
.
├── main.py                  FastAPI app and routes
├── src/
│   ├── f1_data.py           OpenF1 access, saved-data loading, processing
│   ├── interfaces/          HTML for the race list and dashboard pages
│   └── lib/                 cache, settings, season helpers
├── static/drivers.js        Front end: canvas, playback, leaderboard, telemetry
├── scripts/                 Build and maintenance tools
├── data/                    Pre-built race data (gzip JSON)
├── .github/workflows/       Weekly data update
└── requirements.txt

# Data and Performance
Completed races bundled: 5
Telemetry samples: 1.9M+
Circuit location points: 958K
Compressed dataset size: 14.07 MB
Cached race loading time: 1.29 ms
Cached telemetry API response: 243 ms

# Automation
Weekly GitHub Actions runs at every Monday at 06:00 UTC. It detects if the five last completed races have been cached, and rebuilds any incomplete or missing datasets. Only after the recent dataset has been cached, the least recent dataset is deleted. These changes are committed and pushed to GitHub.
