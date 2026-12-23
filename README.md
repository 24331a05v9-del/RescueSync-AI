# RescueSync AI — Full Integrated Simulation Package

**Simulation only.** All records, AI urgency predictions, hospital capacities, and ambulance routes are synthetic demonstration data. The AI model must never override protected patient assignments or human dispatcher approval.

## Quick Start (One-Click)

### Windows
1. Extract the ZIP folder.
2. Double-click **`run.bat`**.
3. Wait a few seconds for dependencies (first run only) and your browser will open **http://127.0.0.1:8000** automatically.

### macOS / Linux
```bash
chmod +x run.sh
./run.sh
```

### Manual Run
```bash
python -m pip install -r backend/requirements.txt
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

- **App URL:** http://127.0.0.1:8000
- **Interactive API Docs:** http://127.0.0.1:8000/docs

## Demo Dispatcher Passwords
Passwords are **not** stored in frontend JavaScript. On first server startup they are salted and PBKDF2-HMAC-SHA256 hashed (200,000 iterations) into SQLite (`backend/data/rescuesync_live.sqlite`).

| Role | Default Demo Password | Environment Override |
|---|---|---|
| Central | `Demo@2026` | `RESCUESYNC_CENTRAL_PASSWORD` |
| Medical | `Medical@2026` | `RESCUESYNC_MEDICAL_PASSWORD` |
| Fire | `Fire@2026` | `RESCUESYNC_FIRE_PASSWORD` |
| Police | `Police@2026` | `RESCUESYNC_POLICE_PASSWORD` |
| Rescue | `Rescue@2026` | `RESCUESYNC_RESCUE_PASSWORD` |

## What Is Integrated
1. **AI Predictions on Dashboard**: Inline AI simulation scores displayed on the Command centre priority queue, map markers, Incidents table, incident detail modal, and allocation explanation modal without changing the UI layout.
2. **AI-Based Ranking & Allocation Recommendations**: `RescueEngine` ranks active incidents and recommends units using the Random Forest simulation score within strict priority and eligibility constraints. Human dispatcher approval is always required.
3. **Weighted Scoring Fallback & Independent Critical Safety Rules**: Automatically falls back to the weighted scoring formula if the AI endpoint is offline or toggled off. Dispatcher-confirmed critical flags (`critical: true`) and weighted scores ≥ 80 can **never** be downgraded by the AI model or urgency sliders.
4. **Automatic Recalculation**: Adding/editing incidents, verifying emergency calls, advancing the simulation clock, changing weights, or loading scenarios automatically triggers debounced AI re-prediction and recalculates recommendations.
5. **SQLite Database Read/Write APIs**: Live transactional persistence to `backend/data/rescuesync_live.sqlite` (auto-initialized from the seed snapshot `frontend/data/rescuesync_demo.sqlite`), keeping browser `localStorage` as a fast local mirror.
6. **Secure Dispatcher Authentication**: Password-only login UI backed by salted PBKDF2 password hashes, rate limiting, and `HttpOnly`, `SameSite=Lax` opaque session cookies stored hashed in SQLite.

## Key API Endpoints
- `GET /api/health` — Backend status, AI availability, and mode
- `POST /api/auth/login` · `POST /api/auth/logout` · `GET /api/auth/me`
- `POST /api/predict` — Single-incident AI urgency prediction (`urgency_score`, `mode`)
- `POST /api/predict/batch` — Batch predictions with weighted fallback & independent safety rules
- `POST /api/rank` — AI-simulated ranking with safety floor
- `GET /api/state` · `PUT /api/state` — Full SQLite state sync (auth required)
- `GET/POST/PUT /api/incidents`, `/api/resources`, `/api/hospitals`, `/api/weights`
- `GET /api/plan` · `GET /api/audit`

## Project Structure
```
RescueSync-AI/
├── run.bat                  # Windows one-click launcher
├── run.sh                   # macOS/Linux launcher
├── README.md
├── frontend/
│   ├── index.html
│   ├── style.css
│   ├── app.js
│   ├── engine.js
│   ├── test.js
│   └── data/                # Seed SQLite snapshot & CSV exports
└── backend/
    ├── main.py              # FastAPI server & API routes
    ├── db.py                # SQLite read/write layer
    ├── auth.py              # Salted PBKDF2 auth & session management
    ├── random_forest_demo.joblib
    ├── requirements.txt
    ├── train_model.py
    └── data/                # ML training CSVs (live SQLite created here on run)
```

## Notes
- GitHub Pages can host static frontend files, but cannot run Python FastAPI, SQLite, or the ML model.
- Existing `frontend/test.js` checks pass with `node frontend/test.js`.
