# BHUSHAKTI v2 — Landslide screening intelligence for India

**Academic / research prototype. Not a certified landslide early-warning system.**
A low score does **not** mean terrain is safe. Scores are uncalibrated indicator scores, not probabilities of failure. For real-world decisions follow NDMA, State Disaster Management Authorities, IMD, GSI and local officials.

## What changed from the supplied prototype

- Replaced hardcoded zone scores with **live free data sources**.
- Expanded from North-East demo zones to **30 illustrative reference points** across the Himalayas, Western Ghats, Eastern Ghats and North-East India.
- Added **any-location lookup** by Indian place name or latitude/longitude.
- Added terrain elevation and a coarse DEM slope proxy.
- Added recent USGS earthquake context.
- Added source timestamps, cache age, stale-data labels and visible source errors.
- Replaced the misleading “confidence” framing with **data coverage / band-distance notes**.
- Kept XGBoost as a **separate synthetic-data teaching comparison**, not as a validated live predictor.
- Added persistent local field reports and local alert acknowledgements in SQLite.
- Added live public official-context ingestion: IMD CAP RSS, NDMA/SDMA Sachet CAP RSS, and GSI public bulletin status.
- Added ESA WorldCover land-cover and HydroSHEDS river-network reference inputs for vegetation and drainage proxies.
- Added a physical-sensor gateway API for rain gauges, soil-moisture probes, piezometers, inclinometers, tiltmeters and crack meters.
- Added opt-in SMTP, SMS-webhook, push-webhook and authorized CAP delivery adapters, all disabled by default.
- Added optional NASA GPM IMERG / SMAP adapters, disabled by default.
- Local Leaflet/Chart.js assets; only map tiles and live APIs need internet.
- FastAPI backend, automated tests, Windows PowerShell launcher.

## Quick start — Windows

Requirements: Python 3.10+ and internet access.

**Which window are you in?** `run.ps1` and `Set-ExecutionPolicy` only work in **PowerShell**. If your prompt looks like `C:\Users\you>` in a black *Command Prompt* window, use **`run.bat`** instead:

```bat
cd C:\Users\you\Downloads\bhushakti     &:: use YOUR real folder path (the one containing run.bat), not "path\to\bhushakti"
run.bat
```

Or just double-click `run.bat` in File Explorer. Then open http://127.0.0.1:8000.

```powershell
# From the folder containing this README:
cd bhushakti
.\run.ps1
```

If PowerShell blocks scripts:

```powershell
Set-ExecutionPolicy -Scope Process Bypass
.\run.ps1
```

Or manually:

```powershell
py -3 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
python -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
```

Open:

- Dashboard: http://127.0.0.1:8000
- API docs: http://127.0.0.1:8000/docs
- Health: http://127.0.0.1:8000/health

The first startup fetches live data and may take ~10–30 seconds. Later requests use cache. The background refresh interval defaults to 15 minutes.

### macOS / Linux

```bash
cd bhushakti
chmod +x run.sh
./run.sh
```

## Configuration

Copy `.env.example` to `.env` to override defaults. `run.ps1` / `run.sh` load it.

| Variable | Default | Meaning |
|---|---|---|
| `HOST` | `127.0.0.1` | Bind address. Use `0.0.0.0` only when you intentionally expose the server. |
| `PORT` | `8000` | HTTP port |
| `REFRESH_SECONDS` | `900` | Background refresh interval, minimum 300 |
| `CACHE_TTL_SECONDS` | `1800` | Age after which cache is labelled stale |
| `HTTP_TIMEOUT_SECONDS` | `25` | Per-request timeout |
| `LIVE_DATA_ENABLED` | `true` | Disable live fetching for offline simulator/tests |
| `NASA_GPM_ENABLED` | `false` | Optional NASA IMERG Early adapter |
| `NASA_SMAP_ENABLED` | `false` | Optional NASA SMAP L4 adapter |
| `OFFICIAL_FEEDS_ENABLED` | `true` | Read IMD, NDMA/SDMA and GSI public sources |
| `GEOSPATIAL_LAYERS_ENABLED` | `true` | Read ESA WorldCover and HydroSHEDS reference layers |
| `SENSOR_INGEST_TOKEN` | unset | Token required in `X-Sensor-Token` for sensor write endpoints when deployed |
| `SENSOR_STALE_SECONDS` | `900` | Freshness window for sensor readings used by an assigned zone |
| `ALERT_DELIVERY_ENABLED` | `false` | Enables configured email, SMS, push and authorized CAP delivery |
| `NDMA_SDMA_CAP_ENDPOINT` | unset | Authorized NDMA/SDMA CAP receiving endpoint; legacy `AUTHORIZED_CAP_ENDPOINT` also works |
| `GOOGLE_MAPS_API_KEY` | unset | Optional Google Maps JavaScript API key (`maps3d`) for embedded Photorealistic 3D Maps |

## Live data sources (no API key)

| Source | Used for | Important limitation |
|---|---|---|
| Open-Meteo forecast API | 24 h rainfall, 7-day rainfall, surface volumetric moisture proxy | Weather-model analysis/forecast blend, not rain gauges or measured slope saturation |
| OpenTopoData SRTM30m | Elevation + five-point slope proxy | ~30 m DEM sampled at ~110 m spacing; cannot resolve a road cut, wall, fracture or building site |
| USGS Earthquake catalog | M≥2.5 events in the last 7 days within the India bounding box | Catalog context only; not ground-motion / slope-stability analysis |
| OSM Nominatim | Place search | Public geocoder; results are approximate reference points |
| IMD CAP RSS | Official meteorological warnings | Public CAP context; not a local forecast or model validation |
| NDMA Sachet CAP RSS | Official NDMA/SDMA alert context | Public RSS feed; this app only reads it |
| GSI public portal | Landslide bulletin status | Portal status and bulletins can change or be paused seasonally |
| ESA WorldCover 2021 | Land-cover-class-derived vegetation proxy | Static 2021 land cover, not a local canopy survey |
| HydroSHEDS 15 arc-second rivers | Local drainage-density proxy | River network does not include site drains, culverts or retaining-wall drainage |

Public services have rate limits and may be unavailable. The app batches requests, caches results, labels stale data and surfaces errors. Do not hammer public endpoints.

## Optional NASA adapters

Install optional dependencies:

```powershell
pip install -r requirements-nasa.txt
```

Create a NASA Earthdata account and authenticate using either:

- `EARTHDATA_USERNAME` / `EARTHDATA_PASSWORD` environment variables, or
- a `~/.netrc` entry for `urs.earthdata.nasa.gov`.

Then set:

```text
NASA_GPM_ENABLED=true
NASA_SMAP_ENABLED=true
```

The adapters use NASA CMR search + Earthdata-authenticated downloads:

- **GPM IMERG Early half-hourly precipitation** (`GPM_3IMERGHHE`) — point sample, mm/hr.
- **SMAP L4 surface soil moisture** (`SPL4SMGP`) — 9 km EASE-grid volumetric moisture.

These are **context observations only**. They are not blended into the screening score because unit conversion, latency, grid representativeness and calibration require validation. SMAP volumetric moisture is not “percent saturation”. IMERG half-hour rate is not a 24-hour total.

NASA adapters require credentials and have not been credential-tested in this build; free sources are tested and work without keys.

## Official alerts, sensors and delivery

The **Official alerts** tab reads the public IMD CAP feed, NDMA Sachet national/state CAP feeds for the app’s reference states, and the GSI public bulletin portal. They are displayed as official source context and remain separate from the uncalibrated screening score.

The **Sensors** tab registers physical monitoring equipment and accepts readings over a local HTTP gateway. A compatible device or gateway can send a reading with:

```json
{
  "collected_at": "2026-11-27T10:00:00Z",
  "measurements": [{"metric": "rainfall_24h", "value": 22.4, "unit": "mm"}]
}
```

to `POST /api/v1/sensors/{sensor_id}/readings`. Set `SENSOR_INGEST_TOKEN` before deployment and send it as `X-Sensor-Token`. Fresh `rainfall_24h`, `antecedent_rainfall_7d`, and `soil_moisture` readings from a sensor assigned to a reference point override the matching model input; pore pressure, tilt, displacement and crack-width values remain visible context until a site-specific, validated interpretation protocol is configured.

Email, SMS, push and CAP delivery are deliberately disabled until `ALERT_DELIVERY_ENABLED=true` and the appropriate provider settings are set. The generic SMS/push webhooks receive JSON, SMTP sends email, and the CAP adapter sends CAP 1.2 XML to `NDMA_SDMA_CAP_ENDPOINT` only when `CAP_DISPATCH_AUTHORIZED=true`. It uses private CAP `Test` messages by default; set `CAP_MESSAGE_STATUS=Actual` only under an authorised operational procedure. Set `CAP_SENDER` to the organisation's authorised URI. An authorised NDMA/SDMA receiving endpoint and operating agreement are required before CAP delivery can be used; the app cannot independently publish an official NDMA/SDMA warning.

## How the screening score works

Primary method: transparent weighted indicators.

| Indicator | Weight | Normalisation |
|---|---:|---|
| 24 h rainfall | 0.28 | min(mm / 250, 1) |
| Surface moisture proxy | 0.18 | % volumetric / 100 |
| Slope proxy | 0.17 | min(degrees / 60, 1) |
| Earthquake context | 0.05 | distance/magnitude index, capped 0–1 |
| Vegetation cover | 0.10 | 1 − cover / 100 |
| Drainage density | 0.05 | min(density / 5, 1) |
| 7-day rainfall | 0.14 | min(mm / 500, 1) |
| Elevation | 0.03 | min(m / 3500, 1) |

For live zones, ESA WorldCover produces a land-cover-class-derived vegetation proxy and HydroSHEDS produces local river-network density. They are reference-layer inputs, not a vegetation survey or site-drainage inspection. The score is re-normalised over available weights. Rainfall, 7-day rainfall and slope are required; otherwise the result is `Insufficient data`.

Bands:

- Low: <25
- Watch: 25–49
- Warning: 50–74
- Critical: ≥75

These bands are prototype conventions, not official thresholds. “Confidence” describes data coverage and distance from a band boundary, not validated predictive accuracy.

### Synthetic XGBoost

The simulator can show an XGBoost comparison trained on 1,200 synthetic rows generated from a teaching formula. Its MAE/RMSE/R² describe recovery of that synthetic formula only. It is **not** evidence of real-world landslide prediction accuracy and is not used as the live screening score.

## API overview

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/health` | Status, cache age, source errors |
| GET | `/api/v1/hazards/zones` | Cached live screening for reference points |
| GET | `/api/v1/hazards/zones/{id}` | One reference point |
| POST | `/api/v1/refresh` | Force live refresh |
| POST | `/api/v1/assess-location` | Live lookup for `{lat, lon, name}` |
| GET | `/api/v1/geocode?q=` | Indian place search |
| POST | `/api/v1/predict/risk` | Simulator screening + synthetic comparison |
| GET | `/api/v1/predict/status` | Synthetic model metadata |
| POST | `/api/v1/predict/train` | Retrain synthetic model |
| GET | `/api/v1/telemetry/zones` | All monitored locations with weather summary for time-series selection |
| GET | `/api/v1/telemetry?zone_id=` | Cached weather-model series for any zone (defaults to highest-risk zone) |
| GET | `/api/v1/terrain-mesh?lat=&lon=` | 9×9 SRTM30m elevation grid for the interactive WebGL 3D Terrain Twin |
| GET | `/api/v1/maps/config` | Optional Google Maps 3D configuration status |
| GET/POST | `/api/v1/reports` | Local user reports |
| GET | `/api/v1/official-alerts` | Cached public official alerts |
| POST | `/api/v1/official-alerts/refresh` | Force a public-official-feed refresh |
| GET/POST | `/api/v1/sensors` | Register/list physical sensors |
| GET/POST | `/api/v1/sensors/{id}/readings` | Read or ingest sensor readings |
| POST | `/api/v1/alerts/{id}/acknowledge` | Local review record |
| POST | `/api/v1/alerts/{id}/dispatch` | Deliver a Warning/Critical review through enabled channels |
| GET | `/api/v1/alerts/deliveries` | Local delivery-attempt audit log and channel status |
| GET | `/api/v1/sources` | Source inventory and limitations |

## Tests

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

Tests cover scoring bounds, missing-data handling, monotonic rainfall response, weather summarisation, earthquake distance context and API smoke tests. Live free-source integration was also exercised during development.

## Project structure

```text
bhushakti/
├── backend/
│   ├── app/
│   │   ├── main.py          # FastAPI routes
│   │   ├── service.py       # live cache / orchestration
│   │   ├── providers.py     # Open-Meteo, DEM, USGS, geocoding
│   │   ├── nasa.py          # optional Earthdata adapters
│   │   ├── official.py      # IMD, NDMA/SDMA and GSI public-feed readers
│   │   ├── geospatial.py    # ESA WorldCover and HydroSHEDS adapters
│   │   ├── delivery.py      # opt-in SMTP/webhook/CAP delivery adapters
│   │   ├── risk.py          # transparent screening heuristic
│   │   ├── model.py         # synthetic XGBoost comparison
│   │   ├── store.py         # SQLite reports / acknowledgements
│   │   ├── zones.py         # illustrative reference points
│   │   ├── schemas.py
│   │   └── config.py
│   └── tests/
├── frontend/
│   ├── index.html
│   ├── styles.css
│   ├── app.js
│   └── vendor/              # local Leaflet + Chart.js
├── docs/
│   └── VALIDATION_AND_SAFETY.md
├── requirements.txt
├── requirements-nasa.txt
├── run.ps1
├── run.sh
└── .env.example
```

Generated at runtime: `backend/artifacts/` (model, SQLite DB, JSON cache).

## What is still not implemented / not safe to claim

- CAP delivery cannot publish to NDMA/SDMA without an authorized receiving endpoint and operational agreement.
- SMS, email and push delivery require the user’s provider credentials and are disabled by default.
- Physical sensors require real equipment or a gateway that posts readings; their site-specific thresholds and calibration are outside this prototype.
- No validated landslide inventory training or real-world accuracy claim.
- No site-specific geotechnical investigation, retaining-wall analysis or building safety certification.
- No computer-vision crack detection.
- Reference points are illustrative, not official hazard-zone polygons.

See `docs/VALIDATION_AND_SAFETY.md` before using this beyond an academic demo.
