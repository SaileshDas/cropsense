# CropSense

CropSense is a hyperlocal agrometeorological advisory system for Karnataka farms. It combines a saved farm profile, Open-Meteo weather data, and optional ESP32 soil-moisture readings to provide irrigation guidance, crop-health summaries, alerts, and localized advisories.

The React + TypeScript frontend communicates with a FastAPI backend. Crop decisions use transparent rules; the optional ML component corrects only forecast values and is served only after passing its documented promotion gate.

## What it does

- Shows current weather conditions and a five-day forecast for the farm location.
- Produces irrigation recommendations, crop-health scores, weather alerts, and actionable advisories.
- Ingests soil-moisture readings from an ESP32 or Arduino-compatible field device.
- Supports dry/wet voltage calibration and marks stale sensor readings as disconnected.
- Labels fallback weather, estimated moisture, sensor data, and model-derived information.
- Supports English and Hindi, farmer/farm setup, profile editing, and local theme/language preferences.

## Screenshots

The screenshots use illustrative sample API data, not live farm or sensor measurements.

| Farm dashboard | Irrigation and soil sensor |
|---|---|
| ![CropSense dashboard](public/images/cropsense-dashboard.png) | ![CropSense irrigation and sensor page](public/images/cropsense-irrigation-sensor.png) |

## Architecture

![CropSense system architecture](docs/architecture.svg)

The ESP32 is an external field device. This repository provides the HTTP ingestion and calibration APIs; it does not include ESP32 firmware. See [ESP32 soil sensor integration](#esp32-soil-sensor-integration) for the payload format.

### Main code areas

- `src/pages/` and `src/components/` – dashboard, farm setup, weather, irrigation, crop health, advisories, alerts, and settings UI.
- `src/services/` – typed frontend API access; network calls are kept out of page components.
- `backend/app/main.py` – FastAPI routes, weather cache, sensor freshness/calibration, and report responses.
- `backend/app/weather.py` – Open-Meteo request, normalization, and fallback weather.
- `backend/app/predictions.py` – irrigation, crop-health, alert, and advisory rules.
- `backend/app/database.py` – SQLite/PostgreSQL persistence for profiles, readings, and calibration.
- `backend/ml/` – feature builder, data preparation, evaluation, training, and optional forecast serving.

## Current implementation

- One farmer and farm profile is stored per installation. Local development defaults to `backend/cropsense.sqlite3`; `DATABASE_URL` or `POSTGRES_URL` enables PostgreSQL.
- PostgreSQL is required for durable profiles and sensor data on Vercel. Without it, the Vercel SQLite fallback is ephemeral.
- The latest 500 sensor readings are retained. A fresh calibrated reading is used for soil moisture; otherwise the app uses the clearly labelled estimated fallback.
- Voltage-to-moisture calibration is a linear field estimate between measured dry and wet voltages, not a laboratory soil-water measurement.
- The optional weather model currently does not pass the promotion gate, so the API continues to use raw forecasts.
- Ragi vegetative-stage thresholds are implemented; other crops and stages use generic thresholds.

## ESP32 soil sensor integration

The backend accepts one soil sensor stream for the configured farm. An ESP32 or Arduino-compatible controller on the same trusted network can send an HTTP `POST`
to `http://<backend-LAN-IP>:8000/api/sensors/soil-moisture` with JSON such as:

```json
{"deviceId":"esp32-field-node","rawAdc":2310,"voltage":1.87}
```

The response includes the stored reading. The latest 500 readings are retained
with the profile in SQLite or PostgreSQL. `GET /api/sensors/soil-moisture`
reports whether a reading arrived within the configured freshness window,
which defaults to two minutes. Older readings are not used in recommendations.
The dashboard refreshes sensor and irrigation status every two seconds.
An uncalibrated sensor can be connected, but its moisture value remains a
clearly labeled estimate until calibration is configured.

ADC count and voltage are stored as raw device data. To use voltage in
irrigation and crop-health recommendations, first measure the voltage with the
probe in dry soil and in thoroughly wet soil, then set these backend environment
variables before starting it:

```powershell
$env:CROPSENSE_SENSOR_DRY_VOLTAGE = "<dry voltage>"
$env:CROPSENSE_SENSOR_WET_VOLTAGE = "<wet voltage>"
```

The backend then maps the dry reading to 0% and the wet reading to 100%, with a
linear estimate between them. This is a sensor calibration estimate, not a
laboratory soil-water measurement. Until calibrated, the backend records the
readings and continues to label and use the existing estimated fallback. The
device may instead send a calibrated `moisturePercent` from 0 to 100.

For an ESP32 on the same Wi-Fi, start the backend so it listens on the LAN:

```powershell
python -m uvicorn app.main:app --app-dir backend --host 0.0.0.0 --port 8000
```

Use the computer's LAN IP in the ESP32 URL. Keep the backend on a trusted
local network. For public deployments, set `CROPSENSE_SENSOR_API_KEY` and include
the key in `X-Sensor-Key` or a Bearer authorization header. This MVP does not
provide user authentication or per-device authorization.

The first-run form asks for the farmer's name and contact details, farm location (latitude and longitude), area, crop and growth stage, soil type, and irrigation method. No demo profile is inserted. To store the database elsewhere, set `CROPSENSE_DB_PATH` before starting the backend. The current app stores one profile per installation; shared multi-user access needs authentication and is not enabled.

## Setup

### Prerequisites

- Python 3.10+
- Node.js 18+
- npm

### 1. Create and activate a Python environment

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r backend/requirements.txt
```

### 2. Install frontend dependencies

```powershell
npm install
```

### 3. Start the backend

```powershell
python -m uvicorn app.main:app --app-dir backend --reload
```

### 4. Start the frontend

```powershell
npm run dev
```

The frontend runs on:

```text
http://127.0.0.1:5173
```

The backend runs on:

```text
http://127.0.0.1:8000
```

### Optional API base configuration

The frontend uses `/api` by default and proxies to the local FastAPI app. If needed, you can override it with:

```powershell
$env:VITE_API_BASE_URL = "http://127.0.0.1:8000"
```

### WhatsApp notifications

Configure `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN`, and `TWILIO_FROM_NUMBER`,
along with `TWILIO_CONTENT_SID` for an approved WhatsApp Content Template that
accepts one variable (`{{1}}`). Set `TWILIO_STATUS_CALLBACK_URL` to the public,
exact URL for `POST /api/notifications/status`; Twilio uses this signed callback
to remove failed messages from the alert cooldown. Without the template and
callback URL, WhatsApp notifications are reported as unconfigured. Free-form
messages are sent only when the caller explicitly confirms that the 24-hour
customer-service window is open.

## Usage

After both services are running:

1. Open the frontend in the browser.
2. Enter farmer and farm details when the setup form appears.
3. Navigate through the Dashboard, Weather, Farm, Crop Health, Irrigation, Alerts, and Advisory pages.
4. Review live or fallback weather data.
5. Use recommendations to decide irrigation timing and crop action.
6. Switch language or theme from the settings area.

## Pipelines

### Weather pipeline

1. Backend reads the saved farm coordinates and requests weather data from Open-Meteo.
2. Data is normalized into consistent current and forecast fields.
3. If the source fails or returns incomplete data, it falls back to sample weather values.
4. If a validated model artifact is available, the backend optionally refines daily maximum/minimum temperatures and rain probability. Missing or failed model inference leaves weather unchanged; fallback weather is not refined.
5. Cached results are refreshed every 10 minutes.

### Prediction pipeline

1. Weather and soil conditions are passed into the prediction engine.
2. The engine evaluates rainfall, temperature, moisture, and humidity.
3. It computes irrigation status and crop health score.
4. Alerts and advisory objects are generated for the UI.

## API endpoints

All routes are under `/api` and accept an optional `language` query parameter, for example: `?language=hi`.

| Method | Endpoint | Description |
|---|---|---|
| GET | `/api/health` | Health check for the backend service |
| GET | `/api/profile` | Profile setup status and saved farmer/farm details |
| PUT | `/api/profile` | Create or update the farmer and farm profile |
| GET | `/api/farmer` | Farmer profile information |
| GET | `/api/farm` | Farm details and geographic metadata |
| GET | `/api/weather` | Current weather and 5-day forecast |
| GET | `/api/irrigation` | Irrigation recommendation |
| GET | `/api/crop-health` | Crop condition summary and score |
| GET | `/api/alerts` | Weather and crop alerts |
| GET | `/api/advisories` | Farmer guidance and next actions |
| GET | `/api/notifications/status` | WhatsApp configuration and latest send time |
| POST | `/api/notifications/test` | Send a test WhatsApp message |
| POST | `/api/notifications/status` | Signed Twilio delivery-status callback |
| POST | `/api/sensors/soil-moisture` | Ingest ESP32/Arduino soil-sensor data |
| GET | `/api/sensors/soil-moisture` | Sensor connection and latest-reading status |
| GET | `/api/sensors/soil-moisture/history` | Recent retained sensor readings |
| GET | `/api/sensors/calibration` | Current sensor calibration status |
| PUT | `/api/sensors/calibration` | Save dry/wet voltage calibration |

### Example response

#### Health check

```json
{
  "status": "ok",
  "service": "cropsense-api"
}
```

#### Weather

```json
{
  "current": {
    "temperature": 28.8,
    "weatherCondition": "Partly cloudy",
    "humidity": 62,
    "rainProbability": 20,
    "windSpeed": 10.1,
    "rainfall": 0.0,
    "feelsLike": 29.3,
    "icon": "CloudSun",
    "lastUpdated": "2026-10-11T12:34:56+00:00"
  },
  "forecast": [
    {
      "date": "2026-10-11",
      "dayName": "Today",
      "tempMax": 30.0,
      "tempMin": 21.0,
      "weatherCondition": "Partly cloudy",
      "rainProbability": 20,
      "expectedRainfall": 0.0,
      "icon": "CloudSun"
    }
  ],
  "dataSource": "Open-Meteo",
  "isFallback": false
}
```

## Validation

Run the project checks with:

```powershell
python -m unittest discover -s backend/tests
npm run build
npm run lint
```

## Repository structure

```text
CropSense/
├── backend/
│   ├── app/
│   │   ├── __init__.py
│   │   ├── crop_config.py
│   │   ├── data.py
│   │   ├── database.py
│   │   ├── main.py
│   │   ├── predictions.py
│   │   └── weather.py
│   ├── requirements.txt
│   ├── ml/
│   │   ├── __init__.py
│   │   ├── evaluate.py
│   │   ├── features.py
│   │   ├── README.md
│   │   ├── serve.py
│   │   └── train.py
│   └── tests/
│       ├── test_ml.py
│       └── test_predictions.py
├── public/
│   └── images/
├── docs/
│   └── architecture.svg
├── src/
│   ├── App.tsx
│   ├── components/
│   ├── context/
│   ├── data/
│   ├── pages/
│   ├── services/
│   ├── types/
│   ├── i18n.ts
│   ├── index.css
│   └── main.tsx
├── README.md
├── index.html
├── package.json
├── tsconfig.json
├── vite.config.ts
├── eslint.config.js
└── .gitignore
```

## Future scope

- improve and validate the optional weather correction model against proxy truth and, when available, local observations
- add authentication for shared multi-user deployments
- support multiple authenticated farms and sensor devices
- add ESP32 firmware examples and signed device provisioning
- support historical analytics and multi-farm management
- expand irrigation automation and remote monitoring

## Summary

CropSense is a practical crop advisory and monitoring dashboard designed for clear, actionable agricultural guidance. It combines weather intelligence, crop logic, and a simple interface to support farm decision-making in an easy-to-extend MVP format.
