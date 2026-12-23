"""RescueSync AI FastAPI backend.

Provides:
- Simulation-only Random Forest urgency prediction (/api/predict, /api/predict/batch, /api/rank)
- Independent critical safety rules & weighted scoring fallback
- Live SQLite database read/write APIs (/api/state, /api/incidents, /api/resources, /api/hospitals, /api/weights, /api/plan, /api/audit)
- Salted PBKDF2 dispatcher authentication with HttpOnly session cookies (/api/auth/*)
- Static frontend hosting at /

AI outputs remain strictly simulation-only and never override protected patient assignments or human approval.
"""
from __future__ import annotations

import math
from pathlib import Path
from typing import Any, Optional

import joblib
import pandas as pd
from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

try:
    from . import auth, db
except ImportError:
    import auth, db

app = FastAPI(title="RescueSync AI Backend", version="2.0.0")
BASE = Path(__file__).resolve().parent


@app.middleware("http")
async def no_cache_static_assets(request: Request, call_next):
    response = await call_next(request)
    path = request.url.path.lower()
    if path == "/" or path.endswith((".html", ".js", ".css")):
        response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
    return response

# Initialize SQLite tables and hashed credentials on startup
db.init_db()
auth.seed_credentials()

# Load simulation-only Random Forest model
model_error: Optional[str] = None
bundle: Optional[dict[str, Any]] = None
model = None
try:
    bundle = joblib.load(BASE / "random_forest_demo.joblib")
    model = bundle["model"]
except Exception as exc:
    model_error = str(exc)

DEFAULT_WEIGHTS = [45, 20, 25, 10]


def weighted_urgency_score(
    severity: float,
    people_affected: int,
    time_sensitivity: float,
    waiting_minutes: float,
    weights: Optional[list[int]] = None,
) -> int:
    """Exact match of RescueEngine.score(i, s) weighted fallback formula."""
    w = weights if weights and len(weights) == 4 else DEFAULT_WEIGHTS
    total = sum(w) or 100
    parts = [
        float(severity),
        min(max(0, int(people_affected)) * 10, 100),
        float(time_sensitivity),
        min(max(0, float(waiting_minutes)) / 30.0 * 100.0, 100.0),
    ]
    return round(sum(p * wt for p, wt in zip(parts, w)) / total)


def priority_from_score(score: float, critical_flag: bool = False) -> str:
    if critical_flag or score >= 80:
        return "Critical"
    if score >= 60:
        return "High"
    if score >= 40:
        return "Medium"
    return "Low"


def apply_safety_rules(
    ai_score: Optional[float],
    weighted_score: float,
    critical_flag: bool,
) -> dict[str, Any]:
    """Independent critical safety rules.

    AI simulation scores never downgrade a dispatcher-confirmed critical flag
    or a weighted-critical incident (>= 80).
    """
    if ai_score is not None and math.isfinite(ai_score):
        clamped_ai = round(max(0.0, min(100.0, float(ai_score))), 2)
        base_score = clamped_ai
        source = "ai_simulation"
    else:
        clamped_ai = None
        base_score = float(weighted_score)
        source = "weighted_fallback"

    weighted_critical = weighted_score >= 80
    safety_override = False
    safety_reasons: list[str] = []

    if critical_flag:
        safety_reasons.append("Dispatcher-confirmed critical safety flag")
        if clamped_ai is not None and clamped_ai < 80:
            safety_override = True
    if weighted_critical:
        safety_reasons.append("Weighted safety floor (>= 80)")
        if clamped_ai is not None and clamped_ai < 80:
            safety_override = True

    effective_priority = priority_from_score(
        max(base_score, 80.0 if (critical_flag or weighted_critical) else base_score),
        critical_flag=critical_flag,
    )
    effective_score = round(base_score, 2)

    return {
        "urgency_score": effective_score,
        "ai_score": clamped_ai,
        "weighted_score": round(float(weighted_score), 2),
        "priority": effective_priority,
        "critical_flag": bool(critical_flag),
        "safety_override": safety_override,
        "safety_reasons": safety_reasons,
        "source": source,
        "mode": "AI simulation" if source == "ai_simulation" else "Weighted fallback",
    }


def _predict_rows(rows: list[dict[str, Any]]) -> list[Optional[float]]:
    if model is None or bundle is None or not rows:
        return [None] * len(rows)
    features = bundle["features"]
    df = pd.DataFrame(rows)[features]
    preds = model.predict(df)
    return [float(p) if math.isfinite(float(p)) else None for p in preds]


# --- Pydantic Models ---
class Incident(BaseModel):
    severity: int = Field(ge=0, le=100)
    people_affected: int = Field(ge=1, le=30)
    time_sensitivity: int = Field(ge=0, le=100)
    waiting_minutes: int = Field(ge=0, le=60)


class BatchIncidentItem(BaseModel):
    id: str
    severity: float = Field(ge=0, le=100)
    people: int = Field(ge=0, le=1000)
    sensitivity: float = Field(ge=0, le=100)
    created: int = 0
    critical: bool = False


class BatchPredictRequest(BaseModel):
    incidents: list[BatchIncidentItem]
    clock: int = 0
    weights: Optional[list[int]] = None


class LoginRequest(BaseModel):
    password: str = Field(min_length=1, max_length=200)


class IncidentPayload(BaseModel):
    id: Optional[str] = None
    title: str = Field(min_length=1, max_length=200)
    zone: str = "MVP Colony"
    severity: int = Field(ge=0, le=100)
    people: int = Field(ge=0, le=1000)
    sensitivity: int = Field(ge=0, le=100)
    created: int = 605
    needs: dict[str, int] = Field(default_factory=lambda: {"medical": 1})
    critical: bool = False
    cap: str = "standard"
    status: str = "Open"
    details: str = ""


class ResourcePayload(BaseModel):
    id: str = Field(min_length=1, max_length=40)
    dept: str
    zone: str = "MVP Colony"
    capacity: int = Field(ge=1, le=30, default=1)
    equipment: str = "standard"
    status: str = "Available"
    mission: Optional[str] = None
    provider: str = "City response"
    onboard: bool = False
    maxKm: float = Field(ge=1, le=100, default=25.0)
    destination: Optional[str] = None


class HospitalPayload(BaseModel):
    id: Optional[str] = None
    name: str = Field(min_length=1, max_length=200)
    zone: str = "MVP Colony"
    capacity: int = Field(ge=0, le=100, default=1)
    advanced: bool = True
    available: bool = True


class WeightsPayload(BaseModel):
    weights: list[int] = Field(min_length=4, max_length=4)


# --- Health ---
@app.get("/api/health")
def health():
    return {
        "status": "ok",
        "mode": "AI simulation" if model is not None else "Weighted fallback",
        "ai_available": model is not None,
        "ai_error": model_error,
        "database": str(db.LIVE_DB_PATH.name),
        "simulation_only": True,
    }


# --- Authentication ---
@app.post("/api/auth/login")
def login(payload: LoginRequest, request: Request, response: Response):
    client_key = request.client.host if request.client else "local"
    account = auth.authenticate_password(payload.password, client_key=client_key)
    if not account:
        raise HTTPException(status_code=401, detail="Incorrect access password. Please try again.")
    token, expires_at = auth.create_session(account["role"])
    is_https = (
        request.url.scheme == "https"
        or request.headers.get("x-forwarded-proto", "").lower() == "https"
    )
    response.set_cookie(
        key=auth.SESSION_COOKIE,
        value=token,
        httponly=True,
        samesite="lax",
        secure=is_https,
        max_age=auth.SESSION_TTL_SECONDS,
        path="/",
    )
    state = db.load_state()
    db.append_audit(state["clock"], "Sign in", f"{account['role']} dispatcher signed in (server auth)")
    return {
        "role": account["role"],
        "email": account["email"],
        "access": account["access"],
        "expires_at": expires_at,
    }


@app.post("/api/auth/logout")
def logout(request: Request, response: Response):
    session = auth.get_session(request)
    auth.delete_session(request)
    response.delete_cookie(key=auth.SESSION_COOKIE, path="/")
    if session:
        state = db.load_state()
        db.append_audit(state["clock"], "Sign out", f"{session['role']} dispatcher signed out")
    return {"ok": True}


@app.get("/api/auth/me")
def me(request: Request):
    session = auth.get_session(request)
    if not session:
        raise HTTPException(status_code=401, detail="Not signed in.")
    return session


# --- AI Prediction & Ranking (Simulation-only) ---
@app.post("/api/predict")
def predict(incident: Incident):
    w_score = weighted_urgency_score(
        incident.severity,
        incident.people_affected,
        incident.time_sensitivity,
        incident.waiting_minutes,
    )
    if model is not None and bundle is not None:
        data = pd.DataFrame([incident.model_dump()])
        score = float(model.predict(data[bundle["features"]])[0])
        return {
            "urgency_score": round(score, 2),
            "mode": "AI simulation",
            "weighted_fallback_score": w_score,
            "priority": priority_from_score(max(score, 80.0 if w_score >= 80 else score)),
            "safety_override": bool(w_score >= 80 and score < 80),
        }
    return {
        "urgency_score": float(w_score),
        "mode": "Weighted fallback",
        "weighted_fallback_score": w_score,
        "priority": priority_from_score(w_score),
        "safety_override": False,
    }


@app.post("/api/predict/batch")
def predict_batch(payload: BatchPredictRequest):
    weights = payload.weights if payload.weights and len(payload.weights) == 4 else db.load_weights()
    model_rows = []
    meta = []
    for inc in payload.incidents:
        wait = min(60, max(0, int(payload.clock - inc.created)))
        people_clamped = min(30, max(1, int(inc.people)))
        model_rows.append(
            {
                "severity": int(round(inc.severity)),
                "people_affected": people_clamped,
                "time_sensitivity": int(round(inc.sensitivity)),
                "waiting_minutes": wait,
            }
        )
        w_score = weighted_urgency_score(inc.severity, inc.people, inc.sensitivity, wait, weights)
        meta.append((inc, w_score, wait))

    raw_preds = _predict_rows(model_rows)
    predictions: dict[str, dict[str, Any]] = {}
    ranked: list[dict[str, Any]] = []
    for (inc, w_score, wait), ai_raw in zip(meta, raw_preds):
        result = apply_safety_rules(ai_raw, w_score, inc.critical)
        result["id"] = inc.id
        result["waiting_minutes"] = wait
        result["updated_clock"] = int(payload.clock)
        predictions[inc.id] = result
        ranked.append(result)

    ranked.sort(
        key=lambda x: (1 if x["priority"] == "Critical" else 0, x["urgency_score"]),
        reverse=True,
    )
    return {
        "mode": "AI simulation" if model is not None else "Weighted fallback",
        "ai_available": model is not None,
        "simulation_only": True,
        "predictions": predictions,
        "ranking": [r["id"] for r in ranked],
    }


@app.post("/api/rank")
def rank_incidents(payload: BatchPredictRequest):
    result = predict_batch(payload)
    ordered = [result["predictions"][inc_id] for inc_id in result["ranking"]]
    return {
        "mode": result["mode"],
        "ai_available": result["ai_available"],
        "simulation_only": True,
        "note": "Simulation recommendation only. Does not override protected patient assignments or human dispatcher approval.",
        "ranked_incidents": ordered,
    }


# --- Live SQLite State APIs ---
@app.get("/api/state")
def get_state(user: dict = Depends(auth.require_user)):
    return db.load_state()


@app.put("/api/state")
def put_state(state: dict[str, Any], user: dict = Depends(auth.require_user)):
    if not isinstance(state, dict) or "incidents" not in state or "resources" not in state:
        raise HTTPException(status_code=400, detail="Invalid state payload.")
    existing = db.load_state()
    if state.get("scenario") != existing.get("scenario") and user["role"] != "Central":
        raise HTTPException(
            status_code=403,
            detail="Only the Central dispatcher can reset or switch the shared simulation scenario.",
        )
    db.save_state(state)
    return {"ok": True, "database": db.LIVE_DB_PATH.name}


@app.get("/api/incidents")
def list_incidents(user: dict = Depends(auth.require_user)):
    return {"incidents": db.load_incidents()}


@app.post("/api/incidents")
def create_incident(payload: IncidentPayload, user: dict = Depends(auth.require_user)):
    state = db.load_state()
    inc_id = payload.id or f"INC-{state['seq'] + 1}"
    item = payload.model_dump()
    item["id"] = inc_id
    db.upsert_incident(item)
    db.append_audit(state["clock"], "Incident created (API)", f"{inc_id} by {user['role']}")
    return {"ok": True, "incident": item}


@app.put("/api/incidents/{incident_id}")
def update_incident(incident_id: str, payload: IncidentPayload, user: dict = Depends(auth.require_user)):
    item = payload.model_dump()
    item["id"] = incident_id
    db.upsert_incident(item)
    state = db.load_state()
    db.append_audit(state["clock"], "Incident updated (API)", f"{incident_id} by {user['role']}")
    return {"ok": True, "incident": item}


@app.get("/api/resources")
def list_resources(user: dict = Depends(auth.require_user)):
    return {"resources": db.load_resources()}


@app.post("/api/resources")
def create_resource(payload: ResourcePayload, user: dict = Depends(auth.require_user)):
    if not auth.can_access_dept(user["role"], payload.dept):
        raise HTTPException(status_code=403, detail="This dispatcher cannot modify that department.")
    item = payload.model_dump()
    item["id"] = item["id"].upper()
    db.upsert_resource(item)
    state = db.load_state()
    db.append_audit(state["clock"], "Resource saved (API)", f"{item['id']} by {user['role']}")
    return {"ok": True, "resource": item}


@app.put("/api/resources/{resource_id}")
def update_resource(resource_id: str, payload: ResourcePayload, user: dict = Depends(auth.require_user)):
    if not auth.can_access_dept(user["role"], payload.dept):
        raise HTTPException(status_code=403, detail="This dispatcher cannot modify that department.")
    item = payload.model_dump()
    item["id"] = resource_id.upper()
    db.upsert_resource(item)
    state = db.load_state()
    db.append_audit(state["clock"], "Resource updated (API)", f"{item['id']} by {user['role']}")
    return {"ok": True, "resource": item}


@app.get("/api/hospitals")
def list_hospitals(user: dict = Depends(auth.require_user)):
    return {"hospitals": db.load_hospitals()}


@app.post("/api/hospitals")
def create_hospital(payload: HospitalPayload, user: dict = Depends(auth.require_user)):
    if not auth.can_access_dept(user["role"], "medical"):
        raise HTTPException(status_code=403, detail="Only Medical or Central dispatchers can modify hospitals.")
    existing = db.load_hospitals()
    hosp_id = payload.id or f"HOS-{len(existing) + 1:02d}"
    item = payload.model_dump()
    item["id"] = hosp_id
    db.upsert_hospital(item)
    state = db.load_state()
    db.append_audit(state["clock"], "Hospital saved (API)", f"{hosp_id} by {user['role']}")
    return {"ok": True, "hospital": item}


@app.put("/api/hospitals/{hospital_id}")
def update_hospital(hospital_id: str, payload: HospitalPayload, user: dict = Depends(auth.require_user)):
    if not auth.can_access_dept(user["role"], "medical"):
        raise HTTPException(status_code=403, detail="Only Medical or Central dispatchers can modify hospitals.")
    item = payload.model_dump()
    item["id"] = hospital_id
    db.upsert_hospital(item)
    state = db.load_state()
    db.append_audit(state["clock"], "Hospital updated (API)", f"{hospital_id} by {user['role']}")
    return {"ok": True, "hospital": item}


@app.get("/api/plan")
def get_plan(user: dict = Depends(auth.require_user)):
    return {"plan": db.load_plan()}


@app.get("/api/audit")
def get_audit(limit: int = 200, user: dict = Depends(auth.require_user)):
    return {"audit": db.load_audit(limit=max(1, min(limit, 1000)))}


@app.get("/api/weights")
def get_weights(user: dict = Depends(auth.require_user)):
    return {"weights": db.load_weights()}


@app.put("/api/weights")
def put_weights(payload: WeightsPayload, user: dict = Depends(auth.require_user)):
    if all(w <= 0 for w in payload.weights):
        raise HTTPException(status_code=400, detail="At least one weight must be positive.")
    db.save_weights([max(0, min(100, int(w))) for w in payload.weights])
    state = db.load_state()
    db.append_audit(state["clock"], "Weights updated (API)", f"{payload.weights} by {user['role']}")
    return {"ok": True, "weights": db.load_weights()}


# Static frontend mounted last so /api/* routes take priority
FRONTEND_DIR = BASE.parent / "frontend"
if FRONTEND_DIR.is_dir():
    app.mount(
        "/",
        StaticFiles(directory=FRONTEND_DIR, html=True),
        name="frontend",
    )
else:
    @app.get("/")
    def missing_frontend():
        return {
            "status": "ok",
            "message": "RescueSync AI backend is running. To serve the frontend UI, set Vercel Root Directory to the repository root.",
            "health": "/api/health",
        }
