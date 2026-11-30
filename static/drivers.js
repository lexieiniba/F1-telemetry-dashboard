const sessionKey = window.location.pathname.split('/').pop();
const slider = document.getElementById('timeSlider');
const timeLabel = document.getElementById('timeLabel');
const statusEl = document.getElementById('statusMsg');
const driverListEl = document.getElementById('driverList');
const telemetryStatsEl = document.getElementById('telemetryStats');

let sessionStartMs = null;
let telemetryByDriver = {};
let telemetryLoading = new Set();
let telemetryErrors = {};
let lastTelemetryRenderKey = null;


let drivers = [];
let locations = {};   
let resultsByDriver = {};

let sessionStints = [];
let sessionLaps = [];
let sessionIntervals = [];

// The race is loaded in chunks ("windows") of windowSize seconds, only when needed.
let windowSize = 120;               // seconds per chunk
let totalTime = 120;                // length of the session in seconds
let raceStart = 0;
let activateUntil = {};
let selectedDriverNumber = null;
const loadedWindows = new Set();    // chunks already stored in `locations`
const failedWindows = new Set();    // chunks the server could not provide
const loadingWindows = new Set();   // chunks being fetched right now


// Official circuit geometry
let circuitGeometry = null;
let circuitProject = null;

function getBounds(xs, ys) {
  return {
    minX: Math.min(...xs),
    maxX: Math.max(...xs),
    minY: Math.min(...ys),
    maxY: Math.max(...ys),
  };
}

function makeGeometryProjector(bounds) {
  const padding = 50;

  const width = bounds.maxX - bounds.minX || 1;
  const height = bounds.maxY - bounds.minY || 1;

  const scale = Math.min(
    (canvas.width - padding * 2) / width,
    (canvas.height - padding * 2) / height
  );

  const drawnWidth = width * scale;
  const drawnHeight = height * scale;

  const left = (canvas.width - drawnWidth) / 2;
  const top = (canvas.height - drawnHeight) / 2;

  return (x, y) => ({
    x: left + (x - bounds.minX) * scale,
    y: canvas.height - (top + (y - bounds.minY) * scale),
  });
}

async function loadCircuitGeometry() {
  const response = await fetch(
    `/api/circuit-geometry/${sessionKey}`
  );

  if (!response.ok) {
    throw new Error('Could not load circuit geometry');
  }

  const geometry = await response.json();

  if (
    !Array.isArray(geometry.x) ||
    !Array.isArray(geometry.y) ||
    geometry.x.length !== geometry.y.length
  ) {
    throw new Error('Invalid circuit geometry');
  }

  circuitGeometry = geometry;
  const bounds = getBounds(geometry.x, geometry.y);
  circuitProject = makeGeometryProjector(bounds);

}

// Find where a driver is at time t.
// `points` is a list of {t, x, y} sorted by time. If t falls between two samples,
// blend between them (linear interpolation) so movement looks smooth.
// The list can hold a whole race, so use binary search to find the two samples fast.
function positionAt(points, t) {
  if (!points || points.length === 0) return null;
  if (t <= points[0].t) return points[0];
  const last = points[points.length - 1];
  if (t >= last.t) return last;

  let lo = 0;
  let hi = points.length - 1;
  while (hi - lo > 1) {                      // keep the range [lo, hi] around t
    const mid = (lo + hi) >> 1;
    if (points[mid].t <= t) lo = mid;
    else hi = mid;
  }
  const a = points[lo];
  const b = points[hi];
  const f = (t - a.t) / ((b.t - a.t) || 1); // 0 = at a, 1 = at b
  return { x: a.x + (b.x - a.x) * f, y: a.y + (b.y - a.y) * f };
}

// 4500 -> "1:15:00", 75 -> "1:15"
function formatTime(t) {
  const sign = t < 0 ? '-' : '';
  const s = Math.floor(Math.abs(t));
  const h = Math.floor(s / 3600);
  const m = Math.floor((s % 3600) / 60);
  const sec = s % 60;
  const pad = (n) => String(n).padStart(2, '0');
  return sign + (h > 0 ? `${h}:${pad(m)}:${pad(sec)}` : `${m}:${pad(sec)}`);
}

// Drawing

function renderCircuitGeometry() {
  if (!circuitGeometry || !circuitProject) return;

  ctx.clearRect(0, 0, canvas.width, canvas.height);

  const xs = circuitGeometry.x;
  const ys = circuitGeometry.y;

  ctx.beginPath();

  const first = circuitProject(xs[0], ys[0]);
  ctx.moveTo(first.x, first.y);

  for (let i = 1; i < xs.length; i++) {
    const p = circuitProject(xs[i], ys[i]);
    ctx.lineTo(p.x, p.y);
  }

  ctx.closePath();
  ctx.save();


  ctx.strokeStyle = '#94a3b8';
  ctx.lineWidth = 4;
  ctx.lineJoin = 'round';
  ctx.lineCap = 'round';
  ctx.stroke();
}

function drawDots(t) {
  renderCircuitGeometry();

  // Draw unselected drivers first, selected driver last
  const orderedDrivers = [
    ...drivers.filter(
      d => String(d.driver_number) !== String(selectedDriverNumber)
    ),
    ...drivers.filter(
      d => String(d.driver_number) === String(selectedDriverNumber)
    )
  ];

  for (const d of orderedDrivers) {
    const until = activateUntil[String(d.driver_number)];

    if (until !== undefined && t > until + 5) continue;

    const pos = positionAt(locations[String(d.driver_number)], t);
    if (!pos) continue;

    const p = circuitProject(pos.x, pos.y);

    const isSelected =
      String(d.driver_number) === String(selectedDriverNumber);

    // Selected driver's glow and outer ring
    if (isSelected) {
      ctx.beginPath();
      ctx.arc(p.x, p.y, 6, 0, Math.PI * 2);
      ctx.shadowColor = '#FFFFFF';
      ctx.shadowBlur = 12;
      ctx.fillStyle = '#' + d.team_colour;
      ctx.fill();
      ctx.shadowBlur = 0;

      ctx.beginPath();
      ctx.arc(p.x, p.y, 11, 0, Math.PI * 2);
      ctx.strokeStyle = '#FFFFFF';
      ctx.lineWidth = 1.5;
      ctx.stroke();
    }

    // Draw the actual driver dot
    ctx.beginPath();
    ctx.arc(p.x, p.y, 6, 0, Math.PI * 2);
    ctx.fillStyle = '#' + d.team_colour;
    ctx.strokeStyle = '#FFFFFF';
    ctx.lineWidth = 1;
    ctx.fill();
    ctx.stroke();
  }
}


  

function renderDriverList() {
  driverListEl.textContent = '';
  const sorted = [...drivers].sort((a, b) => a.team.localeCompare(b.team));
  for (const d of sorted) {
    const li = document.createElement('li');
    li.className = 'flex items-center gap-2';

    const swatch = document.createElement('span');
    swatch.className = 'inline-block w-2 h-2 rounded-full';
    swatch.style.background = '#' + d.team_colour;

    const code = document.createElement('span');
    code.className = 'font-bold text-slate-200 uppercase tracking-wide truncate';
    code.style.fontFamily = '"Arial Narrow", "Roboto Condensed", sans-serif';

    const nameParts = (d.full_name || d.acronym).trim().split(/\s+/);

    const firstName = document.createElement('span');
    firstName.textContent = nameParts.slice(0, -1).join(' ') +
    (nameParts.length > 1 ? ' ' : '');

    const lastName = document.createElement('span');
    lastName.className = 'font-extrabold';
    lastName.textContent = nameParts[nameParts.length - 1];

    code.append(firstName, lastName);

    // Current tyre compound
const tyre = getDriverTyre(d.driver_number, playTime);
const compound = tyre?.compound || '';

const tyreLabel = document.createElement('span');
tyreLabel.className =
  'text-[9px] font-bold rounded px-1.5 py-1 flex-shrink-0';

const tyreStyles = {
  SOFT: 'text-red-400 bg-red-400/10',
  MEDIUM: 'text-yellow-400 bg-yellow-400/10',
  HARD: 'text-slate-200 bg-slate-400/10',
  INTERMEDIATE: 'text-green-400 bg-green-400/10',
  WET: 'text-blue-400 bg-blue-400/10',
};

const team = document.createElement('span');
team.className = 'text-slate-500 text-xs truncate ml-auto';
team.textContent = d.team;

    li.append(swatch, code, team);
    driverListEl.appendChild(li);
  }
}

// Fetch one chunk of the race from server and add it to `locations`.
async function loadWindow(i) {
  if (i < 0 || i * windowSize >= totalTime) return;
  if (loadedWindows.has(i) || failedWindows.has(i) || loadingWindows.has(i)) return;

  loadingWindows.add(i);
  try {
    const offset = i * windowSize;
    const res = await fetch(`/api/locations/${sessionKey}?offset=${offset}&duration=${windowSize}`);
    if (!res.ok) throw new Error('chunk unavailable');
    const data = await res.json();
    if (Object.keys(data).length === 0) throw new Error('chunk is empty');

    for (const [number, pts] of Object.entries(data)) {
      if (!locations[number]) locations[number] = [];
      for (const p of pts) {
        locations[number].push({ t: p.t + offset, x: p.x, y: p.y });
      }
      locations[number].sort((a, b) => a.t - b.t);
    }
    loadedWindows.add(i);
  } catch (err) {
    failedWindows.add(i);
  } finally {
    loadingWindows.delete(i);
  }
}

// Show the race at time t: load the chunk (and the next one), then draw.
async function showTime(t) {
    renderTelemetry(t);

  const i = Math.floor(t / windowSize);
  updateLeaderboard(t);
  timeLabel.textContent = formatTime(t - raceStart);

  if (loadedWindows.has(i)) {
    drawDots(t);
    statusEl.textContent = '';
  } else {
    renderCircuitGeometry();
    statusEl.textContent = failedWindows.has(i)
      ? 'This part of the race is not available.'
      : 'Loading...';
  }

  await Promise.all([loadWindow(i), loadWindow(i + 1)]);   // the next chunk loads ahead of time


  const now = parseFloat(slider.value);
  const j = Math.floor(now / windowSize);
  timeLabel.textContent = formatTime(now - raceStart);
  if (loadedWindows.has(j)) {
    drawDots(now);
    statusEl.textContent = '';
  } else if (failedWindows.has(j)) {
    renderCircuitGeometry();
    statusEl.textContent = 'This part of the race is not available.';
  }
}



async function loadSession() {
  const driversRes = await fetch(`/api/drivers/${sessionKey}`);
  const infoRes = await fetch(`/api/session/${sessionKey}`);
  const resultsRes = await fetch(`/api/results/${sessionKey}`);

  if (!driversRes.ok || !infoRes.ok) {
    throw new Error('Could not load session data');
  }

  drivers = await driversRes.json();
  const info = await infoRes.json();

  resultsByDriver = {};

  if (resultsRes.ok) {
    const results = await resultsRes.json();

    resultsByDriver = Object.fromEntries(
      results.map(result => [
        String(result.driver_number),
        result
      ])
    );
  }

  // Load tyre stint and lap data
const stintsRes = await fetch(`/api/stints/${sessionKey}`);
const lapsRes = await fetch(`/api/laps/${sessionKey}`);

sessionStints = stintsRes.ok
  ? await stintsRes.json()
  : [];

sessionLaps = lapsRes.ok
  ? await lapsRes.json()
  : [];

  windowSize = info.window;
  totalTime = info.duration;
  raceStart = info.race_start || 0;
  activateUntil = info.active_until || {};
  sessionStartMs = Date.parse(info.session_start);

  // Session information bar
  document.getElementById('sessionGrandPrix').textContent =
    info.meeting_name || 'Unknown Grand Prix';

  document.getElementById('sessionType').textContent =
    info.session_name || 'Unknown Session';

  document.getElementById('sessionCircuit').textContent =
    info.circuit_short_name || 'Unknown Circuit';

  document.getElementById('sessionDate').textContent =
    info.session_start
      ? new Date(info.session_start).toLocaleDateString('en-US', {
          month: 'short',
          day: 'numeric',
          year: 'numeric',
        })
      : 'Unknown Date';

  // Load gap-to-leader data
  const intervalsRes = await fetch(`/api/intervals/${sessionKey}`);

  sessionIntervals = intervalsRes.ok
    ? await intervalsRes.json()
    : [];

  
  // Automatically select the session leader on page load
  const topDriver = Object.values(resultsByDriver)
    .filter(result => result.position != null)
    .sort((a, b) => a.position - b.position)[0];

  selectedDriverNumber =
    topDriver?.driver_number ?? drivers[0]?.driver_number ?? null;

  if (selectedDriverNumber !== null) {
    loadDriverTelemetry(selectedDriverNumber);
  }

    
}

function getDriverTyre(driverNumber, time) {
  const driverLaps = sessionLaps.filter(
    lap => String(lap.driver_number) === String(driverNumber)
  );

  // Find the latest lap that started before the selected time
  let currentLap = null;

  for (const lap of driverLaps) {
    if (lap.t <= time) {
      currentLap = lap.lap_number;
    } else {
      break;
    }
  }

  if (currentLap === null) return null;

  const stint = sessionStints.find(stint =>
    String(stint.driver_number) === String(driverNumber) &&
    currentLap >= stint.lap_start &&
    (stint.lap_end === null || currentLap <= stint.lap_end)
  );

  if (!stint) return null;

  return {
    compound: stint.compound,
    stintNumber: stint.stint_number,
    tyreAge: stint.tyre_age_at_start + (currentLap - stint.lap_start)
  };
}

function getDriverGapToLeader(driverNumber, time) {
  const driverIntervals = sessionIntervals.filter(
    row => String(row.driver_number) === String(driverNumber)
  );

  let currentInterval = null;

  for (const row of driverIntervals) {
    if (row.t <= time) {
      currentInterval = row;
    } else {
      break;
    }
  }

  // Don't display outdated interval data
  if (!currentInterval || time - currentInterval.t > 10) {
    return null;
  }

  const gap = currentInterval.gap_to_leader;

  if (gap === null || gap === undefined) {
    return null;
  }

  if (typeof gap === 'number') {
    return gap === 0 ? 'Leader' : `+${gap.toFixed(3)}s`;
  }

  return gap;
}

// Fetch and prepare telemetry for one driver.
async function loadDriverTelemetry(driverNumber) {
  const key = String(driverNumber);

  // Already loaded: reuse the cached data.
  if (Object.hasOwn(telemetryByDriver, key)) {
    renderTelemetry(playTime);
    return;
  }

  // Avoid duplicate requests.
  if (telemetryLoading.has(key)) return;

  telemetryLoading.add(key);
  renderTelemetry(playTime);

  try {
    const res = await fetch(
      `/api/telemetry/${sessionKey}/${driverNumber}`
    );

    if (!res.ok) {
      throw new Error('Could not load driver telemetry.');
    }

    const records = await res.json();

    const samples = records
      .map(record => {
        const timestamp = Date.parse(record.Time);

        return {
          ...record,
          t: (timestamp - sessionStartMs) / 1000
        };
      })
      .filter(sample =>
        Number.isFinite(sample.t) &&
        sample.t >= 0 &&
        sample.t <= totalTime
      )
      .sort((a, b) => a.t - b.t);

    telemetryByDriver[key] = samples;

  } catch (err) {
    console.error('Telemetry loading failed:', err);
    telemetryErrors[key] = 'Could not load telemetry.';
  } finally {
    telemetryLoading.delete(key);
    renderTelemetry(playTime);
  }
}


// Find the latest telemetry sample at or before playback time.
function telemetryAt(samples, t) {
  if (!samples || samples.length === 0) return null;

  let lo = 0;
  let hi = samples.length;

  while (lo < hi) {
    const mid = (lo + hi) >> 1;

    if (samples[mid].t <= t) {
      lo = mid + 1;
    } else {
      hi = mid;
    }
  }

  const sample = samples[lo - 1];

  if (!sample || t - sample.t > 2) {
    return null;
  }

  return sample;
}


function createSpeedChart(samples, currentTime) {
  const width = 640;
  const height = 48;
  const padding = 10;
  const chartWidth = width - padding * 2;
  const chartHeight = height - padding * 2;

  const startTime = Math.max(0, currentTime - 30);
  const endTime = currentTime;

  const visibleSamples = samples.filter(sample =>
    sample.t >= startTime &&
    sample.t <= endTime &&
    Number.isFinite(Number(sample.Speed))
  );

  const svgNS = 'http://www.w3.org/2000/svg';

  const svg = document.createElementNS(svgNS, 'svg');
  svg.setAttribute('viewBox', `0 0 ${width} ${height}`);
  svg.setAttribute('width', '100%');
  svg.setAttribute('height', height);
  svg.setAttribute('preserveAspectRatio', 'none');

  // Background grid lines.
  for (let i = 0; i <= 4; i++) {
    const y = padding + (chartHeight / 4) * i;

    const line = document.createElementNS(svgNS, 'line');
    line.setAttribute('x1', padding);
    line.setAttribute('x2', width - padding);
    line.setAttribute('y1', y);
    line.setAttribute('y2', y);
    line.setAttribute('stroke', '#334155');
    line.setAttribute('stroke-dasharray', '3 5');

    svg.appendChild(line);

  }

  if (visibleSamples.length < 2 || endTime <= startTime) {
    return svg;
  }

  const maxSpeed = 350;

  const points = visibleSamples.map(sample => {
    const x =
      padding +
      ((sample.t - startTime) / (endTime - startTime)) * chartWidth;

    const y =
      padding +
      chartHeight -
      (Number(sample.Speed) / maxSpeed) * chartHeight;

    return `${x},${y}`;
  });

  const path = document.createElementNS(svgNS, 'polyline');
  path.setAttribute('points', points.join(' '));
  path.setAttribute('fill', 'none');
  path.setAttribute('stroke', '#e10600');
  path.setAttribute('stroke-width', '2.5');
  path.setAttribute('stroke-linejoin', 'round');
  path.setAttribute('stroke-linecap', 'round');

  svg.appendChild(path);

  return svg;
}


function createInputChart(samples, currentTime, field, color) {
  const width = 640;
  const height = 38;
  const padding = 8;
  const chartWidth = width - padding * 2;
  const chartHeight = height - padding * 2;

  const startTime = Math.max(0, currentTime - 30);
  const endTime = currentTime;

  const visibleSamples = samples.filter(sample =>
    sample.t >= startTime &&
    sample.t <= endTime &&
    Number.isFinite(Number(sample[field]))
  );

  const svgNS = 'http://www.w3.org/2000/svg';

  const svg = document.createElementNS(svgNS, 'svg');
  svg.setAttribute('viewBox', `0 0 ${width} ${height}`);
  svg.setAttribute('width', '100%');
  svg.setAttribute('height', height);
  svg.setAttribute('preserveAspectRatio', 'none');

  // Horizontal grid lines.
  for (let i = 0; i <= 2; i++) {
    const y = padding + (chartHeight / 2) * i;

    const line = document.createElementNS(svgNS, 'line');
    line.setAttribute('x1', padding);
    line.setAttribute('x2', width - padding);
    line.setAttribute('y1', y);
    line.setAttribute('y2', y);
    line.setAttribute('stroke', '#334155');
    line.setAttribute('stroke-dasharray', '3 5');

    svg.appendChild(line);
  }

  if (visibleSamples.length < 2 || endTime <= startTime) {
    return svg;
  }

  const points = visibleSamples.map(sample => {
    const x =
      padding +
      ((sample.t - startTime) / (endTime - startTime)) * chartWidth;

    const value = Math.max(0, Math.min(100, Number(sample[field])));

    const y =
      padding +
      chartHeight -
      (value / 100) * chartHeight;

    return `${x},${y}`;
  });

  const path = document.createElementNS(svgNS, 'polyline');
  path.setAttribute('points', points.join(' '));
  path.setAttribute('fill', 'none');
  path.setAttribute('stroke', color);
  path.setAttribute('stroke-width', '2.5');
  path.setAttribute('stroke-linejoin', 'round');
  path.setAttribute('stroke-linecap', 'round');

  svg.appendChild(path);

  return svg;
}




// Render the selected driver's telemetry.
function renderTelemetry(t) {
  if (!telemetryStatsEl) return;

  if (selectedDriverNumber === null) {
    telemetryStatsEl.textContent = 'Select a driver to view their telemetry.';
    lastTelemetryRenderKey = null;
    return;
  }

  const key = String(selectedDriverNumber);
  const driver = drivers.find(
    d => String(d.driver_number) === key
  );

  if (telemetryLoading.has(key)) {
    telemetryStatsEl.textContent = 'Loading telemetry...';
    lastTelemetryRenderKey = null;
    return;
  }

  if (telemetryErrors[key]) {
    telemetryStatsEl.textContent = telemetryErrors[key];
    lastTelemetryRenderKey = null;
    return;
  }

  if (!Object.hasOwn(telemetryByDriver, key)) {
    telemetryStatsEl.textContent = 'Loading telemetry...';
    lastTelemetryRenderKey = null;
    return;
  }

  const samples = telemetryByDriver[key];
  const sample = telemetryAt(samples, t);

  if (!sample) {
    telemetryStatsEl.textContent =
      'No telemetry available at this playback time.';
    lastTelemetryRenderKey = null;
    return;
  }

  // Avoid rebuilding the panel every animation frame
  // when the telemetry sample hasn't changed.
  const renderKey = `${key}:${sample.t}`;

  if (renderKey === lastTelemetryRenderKey) return;

  lastTelemetryRenderKey = renderKey;

  telemetryStatsEl.replaceChildren();

  const heading = document.createElement('div');
  heading.className = 'text-xs font-bold text-white mb-2';
  heading.textContent =
    `${driver.full_name || driver.acronym} · ${driver.team}`;

  const grid = document.createElement('div');
  grid.className = 'grid grid-cols-3 sm:grid-cols-6 gap-2';

  const metrics = [
    {
      label: 'Speed',
      value: `${Math.round(Number(sample.Speed))} km/h`
    },
    {
      label: 'Throttle',
      value: `${Math.round(Number(sample.Throttle))}%`
    },
    {
      label: 'Brake',
      value: Number(sample.Brake) > 0 ? 'ON' : 'OFF'
    },
    {
      label: 'Gear',
      value: sample.Gear ?? '—'
    },
    {
      label: 'RPM',
      value: sample.RPM == null
        ? '—'
        : Math.round(Number(sample.RPM)).toLocaleString()
    },
    {
      label: 'DRS',
      value: sample.drs ?? '—'
    }
  ];

  for (const metric of metrics) {
    const card = document.createElement('div');
    card.className = 'bg-slate-800 rounded-lg p-2 min-w-0';

    const label = document.createElement('div');
    label.className =
      'text-[9px] text-slate-400 uppercase tracking-wider';
    label.textContent = metric.label;

    const value = document.createElement('div');
    value.className = 'text-base font-bold text-white mt-0.5';
    value.textContent = metric.value;

    card.append(label, value);
    grid.appendChild(card);
  }

    // Speed chart
  const chartSection = document.createElement('div');
  chartSection.className = 'mt-2';

  const chartHeading = document.createElement('div');
  chartHeading.className =
    'flex items-center justify-between border-b border-slate-800 pb-1 mb-1';

  chartHeading.innerHTML = `
    <span class="text-xs font-bold text-white uppercase tracking-widest">
      Speed
    </span>
    <span class="text-xs text-slate-500">km/h · Last 30 seconds</span>
  `;

  const speedChart = createSpeedChart(samples, t);
  chartSection.append(chartHeading, speedChart);

  // Throttle chart
  const throttleSection = document.createElement('div');
  throttleSection.className = 'mt-2';

  const throttleHeading = document.createElement('div');
  throttleHeading.className =
    'flex items-center justify-between border-b border-slate-800 pb-1 mb-1';

  throttleHeading.innerHTML = `
    <span class="text-xs font-bold text-white uppercase tracking-widest">
      Throttle
    </span>
    <span class="text-xs text-slate-500">%</span>
  `;

  const throttleChart = createInputChart(
    samples,
    t,
    'Throttle',
    '#22c55e'
  );

  throttleSection.append(throttleHeading, throttleChart);

  // Brake chart
  const brakeSection = document.createElement('div');
  brakeSection.className = 'mt-2';

  const brakeHeading = document.createElement('div');
  brakeHeading.className =
    'flex items-center justify-between border-b border-slate-800 pb-1 mb-1';

  brakeHeading.innerHTML = `
    <span class="text-xs font-bold text-white uppercase tracking-widest">
      Brake
    </span>
    <span class="text-xs text-slate-500">ON / OFF</span>
  `;

  const brakeChart = createInputChart(
    samples.map(sample => ({
      ...sample,
      Brake: Number(sample.Brake) > 0 ? 100 : 0
    })),
    t,
    'Brake',
    '#ef4444'
  );

  brakeSection.append(brakeHeading, brakeChart);

  telemetryStatsEl.append(
    heading,
    grid,
    chartSection,
    throttleSection,
    brakeSection
  );
}

slider.addEventListener('input', () => showTime(parseFloat(slider.value)));

// Leaderboard
let positionsByDriver = {};   
let lastOrder = '';          

async function loadPositions() {
  try {
    const res = await fetch(`/api/positions/${sessionKey}`);
    if (!res.ok) return;                                   // no position data: keep the plain driver list
    const changes = await res.json();                      // [[t, driver_number, position], ...]
    for (const [t, number, position] of changes) {
      const key = String(number);
      if (!positionsByDriver[key]) positionsByDriver[key] = [];
      positionsByDriver[key].push({ t: t, p: position });
    }
    for (const list of Object.values(positionsByDriver)) {
      list.sort((a, b) => a.t - b.t);
    }
  } catch (err) {
    console.error(err);
  }
}

// A driver's position at time t is the last update at or before t (binary search).
function positionOf(list, t) {
  if (list[0].t > t) return list[0].p;        // before the first update: use the first known position
  let lo = 0;
  let hi = list.length - 1;
  while (lo < hi) {
    const mid = (lo + hi + 1) >> 1;
    if (list[mid].t <= t) lo = mid;
    else hi = mid - 1;
  }
  return list[lo].p;
}


function renderLeaderboard(rows) {
  driverListEl.textContent = '';

  for (const row of rows) {
    const d = row.driver;
    const result = resultsByDriver[String(d.driver_number)];

    const isSelected =
      String(d.driver_number) === String(selectedDriverNumber);

    const li = document.createElement('li');
    li.className =
      'rounded-lg overflow-hidden cursor-pointer transition-all duration-300';
    li.dataset.driver = d.driver_number;

    if (isSelected) {
      li.style.background =
        `linear-gradient(120deg, #${d.team_colour} 0%, #0f172a 100%)`;
    } else {
      li.classList.add('hover:bg-slate-800/70');
    }

    li.addEventListener('click', () => {
      selectedDriverNumber = d.driver_number;
      renderLeaderboard(rows);
      drawDots(playTime);

      loadDriverTelemetry(selectedDriverNumber);
      renderTelemetry(playTime);
    });

    
    // Leaderboard row
    const pos = document.createElement('span');
    pos.className = 'w-5 text-right text-slate-400 text-xs font-bold flex-shrink-0';
    pos.textContent = row.position === 99 ? '-' : row.position;

    const swatch = document.createElement('span');
    swatch.className = 'inline-block w-1 h-5 rounded-full flex-shrink-0';
    swatch.style.background = '#' + d.team_colour;

    const code = document.createElement('span');
    code.className =
      'text-xs font-normal text-slate-200 uppercase tracking-wide truncate flex-1 min-w-0';
    code.style.fontFamily =
      '"Arial Narrow", "Roboto Condensed", sans-serif';

    const nameParts = (d.full_name || d.acronym).trim().split(/\s+/);

    const firstName = document.createElement('span');
    firstName.textContent =
      nameParts.slice(0, -1).join(' ') + (nameParts.length > 1 ? ' ' : '');

    const lastName = document.createElement('span');
    lastName.className = 'font-extrabold';
    lastName.textContent = nameParts[nameParts.length - 1];

    code.append(firstName, lastName);

    // Current tyre compound
    const rowTyre = getDriverTyre(d.driver_number, playTime);
    const compound = rowTyre?.compound || '';

    const tyreLabel = document.createElement('span');
    tyreLabel.className =
      'text-[9px] font-bold rounded px-1.5 py-1 flex-shrink-0';

    const tyreStyles = {
      SOFT: 'text-red-400 bg-red-400/10',
      MEDIUM: 'text-yellow-400 bg-yellow-400/10',
      HARD: 'text-slate-200 bg-slate-400/10',
      INTERMEDIATE: 'text-green-400 bg-green-400/10',
      WET: 'text-blue-400 bg-blue-400/10',
    };

    tyreLabel.classList.add(
      ...(tyreStyles[compound] || 'text-slate-400 bg-slate-400/10').split(' ')
    );

    const tyreAbbreviations = {
      SOFT: 'S',
      MEDIUM: 'M',
      HARD: 'H',
      INTERMEDIATE: 'I',
      WET: 'W',
    };

    tyreLabel.textContent = tyreAbbreviations[compound] || '—';

    // Current gap to leader
    const gap = document.createElement('span');
    gap.className =
      'w-full text-right text-[9px] text-slate-400 font-medium tabular-nums';

    gap.textContent =
      getDriverGapToLeader(d.driver_number, playTime) ?? '—';

    // Final classification status
    const status = result?.dsq ? 'DSQ'
      : result?.dns ? 'DNS'
      : result?.dnf ? 'DNF'
      : '';

    const header = document.createElement('div');
    header.className =
      'grid items-center gap-1.5 px-2 py-1.5 min-h-[34px]';
    header.style.gridTemplateColumns = '18px 3px minmax(0, 1fr) 18px 48px 27px';

    header.append(pos, swatch, code, tyreLabel, gap);

    const statusSlot = document.createElement('span');
    statusSlot.className = 'flex justify-center';

    if (status) {
      const statusLabel = document.createElement('span');
      statusLabel.className =
        'text-[8px] font-bold text-red-400 bg-red-400/10 px-1 py-1 rounded';
      statusLabel.textContent = status;
      statusSlot.appendChild(statusLabel);
    }

    header.appendChild(statusSlot);
    li.appendChild(header);


    // Expanded driver profile
    if (isSelected) {
      const profile = document.createElement('div');
      profile.className = 'relative overflow-hidden';

      // Driver identity and photo
      const content = document.createElement('div');
      content.className = 'flex items-center justify-between px-3 py-1';

      const info = document.createElement('div');
      info.className = 'flex items-center gap-2';

      const number = document.createElement('span');
      number.className = 'text-xs text-white/80 font-semibold';
      number.textContent = `CAR ${d.driver_number}`;

      const teamName = document.createElement('span');
      teamName.className = 'text-xs text-white/70';
      teamName.textContent = d.team;

      info.append(number, teamName);
      content.appendChild(info);

      if (d.headshot_url) {
        const img = document.createElement('img');
        img.src = d.headshot_url;
        img.alt = d.full_name || d.acronym;
        img.className = 'w-[72px] h-[72px] object-contain flex-shrink-0';
        img.loading = 'lazy';
        content.appendChild(img);
      }

      // Four statistics in one row
      const stats = document.createElement('div');
      stats.className = 'grid grid-cols-4 gap-1 px-1.5 pb-2';

      function createStat(label, value) {
        const stat = document.createElement('div');
        stat.className = 'bg-black/20 rounded-md px-1.5 py-1.5 min-w-0';

        const statLabel = document.createElement('div');
        statLabel.className =
          'text-[7px] text-white/60 uppercase tracking-wide truncate';
        statLabel.textContent = label;

        const statValue = document.createElement('div');
        statValue.className =
          'text-[9px] font-bold text-white mt-1 truncate tabular-nums';
        statValue.textContent = value;
        statValue.title = value;

        stat.append(statLabel, statValue);
        return stat;
      }

      const resultStatus = result?.dsq ? 'DSQ'
        : result?.dns ? 'DNS'
        : result?.dnf ? 'DNF'
        : result?.position != null ? `P${result.position}`
        : 'Unclassified';

      let finishGap = '—';

      if (result?.gap_to_leader === 0) {
        finishGap = 'Leader';
      } else if (result?.gap_to_leader != null) {
        finishGap = typeof result.gap_to_leader === 'number'
          ? `+${result.gap_to_leader.toFixed(3)}s`
          : result.gap_to_leader;
      }

      const currentGap =
        getDriverGapToLeader(d.driver_number, playTime) ?? '—';

      const tyre = getDriverTyre(d.driver_number, playTime);

      const tyreText = tyre
        ? `${tyre.compound} · ${tyre.tyreAge}L`
        : 'No data';

      stats.append(
        createStat('Status', resultStatus),
        createStat('Finish Gap', finishGap),
        createStat('Live Gap', currentGap),
        createStat('Tyre', tyreText)
      );

      profile.append(content, stats);
      li.appendChild(profile);
    }


    driverListEl.appendChild(li);
  }
}


function updateLeaderboard(t) {
  if (Object.keys(positionsByDriver).length === 0) return;
  const rows = drivers.map((d) => {
    const list = positionsByDriver[String(d.driver_number)];
    return { driver: d, position: list ? positionOf(list, t) : 99 };
  });
  rows.sort((a, b) => a.position - b.position || a.driver.driver_number - b.driver.driver_number);

  const order = rows.map((r) => r.driver.driver_number + ':' + r.position).join(',');
  if (order === lastOrder) return;                         // nothing changed, skip redrawing
  lastOrder = order;
  renderLeaderboard(rows);
}  

function startTime() {
    return Math.max(0, raceStart - 20);
}

// Play/Pause
const playBtn = document.getElementById('playBtn');
const speedSelect = document.getElementById('speedSelect');
let playing = false;
let playTime = 0;        // the current time in seconds, kept separately so slow speeds still move smoothly
let lastFrame = null;    // timestamp of the previous animation frame

function frame(now) {
  if (!playing) return;
  if (lastFrame !== null) {
    const dt = Math.min((now - lastFrame) / 1000, 0.1);   // seconds since the last frame (capped)
    playTime += dt * parseFloat(speedSelect.value);
  }
  lastFrame = now;

  if (playTime >= totalTime) {                            // reached the end of the race
    playTime = totalTime;
    setPlaying(false);
  }
  slider.value = playTime;
  showTime(playTime);
  if (playing) requestAnimationFrame(frame);
}

function setPlaying(on) {
  playing = on;
  playBtn.textContent = on ? 'Pause' : 'Play';
  if (on) {
    if (playTime >= totalTime) playTime = startTime();    // press Play again to replay from the start
    lastFrame = null;
    requestAnimationFrame(frame);
  }
}

playBtn.addEventListener('click', () => setPlaying(!playing));
// If you drag the slider yourself, continue from where you dropped it.
slider.addEventListener('input', () => { playTime = parseFloat(slider.value); });

async function init() {
  try {
    await loadSession();
    await loadCircuitGeometry();
  } catch (err) {
    console.error(err);
    driverListEl.textContent =
      'No driver data available. OpenF1 may be restricted during a live session, and this race is not saved yet.';
    return;
  }
  slider.max = totalTime;
  slider.step = 'any';
  renderDriverList();
  await loadPositions();
  playTime = startTime();
  slider.value = playTime;
  showTime(playTime);

  requestAnimationFrame(fitDashboardColumns);
}
init();

// Match the right column height to the leaderboard
function fitDashboardColumns() {
    const leaderboard = document.getElementById('leaderboardPanel');
    const rightColumn = document.getElementById('rightColumn');

    if (!leaderboard || !rightColumn) return;

    if (window.innerWidth < 1024) {
        rightColumn.style.height = '';
        return;
    }

    // Give the leaderboard a little extra breathing room.
    const extraSpace = 32;

    rightColumn.style.height =
        `${leaderboard.offsetHeight + extraSpace}px`;
}

window.addEventListener('resize', fitDashboardColumns);