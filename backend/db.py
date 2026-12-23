"""SQLite persistence layer for RescueSync AI (simulation-only backend)."""
from __future__ import annotations

import json
import os
import shutil
import sqlite3
import tempfile
import threading
from pathlib import Path
from typing import Any

BASE = Path(__file__).resolve().parent
SEED_SQLITE_PATH = BASE.parent / "frontend" / "data" / "rescuesync_demo.sqlite"


def _resolve_live_db_path() -> Path:
    override = os.environ.get("RESCUESYNC_DB_PATH")
    if override:
        return Path(override)
    if os.environ.get("VERCEL"):
        return Path(tempfile.gettempdir()) / "rescuesync_live.sqlite"
    return BASE / "data" / "rescuesync_live.sqlite"


LIVE_DB_PATH = _resolve_live_db_path()

_db_lock = threading.RLock()

DEPARTMENTS = ("medical", "fire", "police", "rescue")
WEIGHT_FACTORS = ("severity", "people affected", "time sensitivity", "waiting time")


def get_connection() -> sqlite3.Connection:
    global LIVE_DB_PATH
    try:
        LIVE_DB_PATH.parent.mkdir(parents=True, exist_ok=True)
        if not LIVE_DB_PATH.exists() and SEED_SQLITE_PATH.exists():
            shutil.copyfile(SEED_SQLITE_PATH, LIVE_DB_PATH)
    except OSError:
        fallback = Path(tempfile.gettempdir()) / "rescuesync_live.sqlite"
        fallback.parent.mkdir(parents=True, exist_ok=True)
        if not fallback.exists() and SEED_SQLITE_PATH.exists():
            shutil.copyfile(SEED_SQLITE_PATH, fallback)
        LIVE_DB_PATH = fallback
    conn = sqlite3.connect(str(LIVE_DB_PATH), check_same_thread=False, timeout=15.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA foreign_keys=OFF;")
    return conn


def init_db() -> None:
    """Ensure all core and companion tables exist without altering seed data shape."""
    with _db_lock:
        conn = get_connection()
        try:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS incidents (
                    id TEXT PRIMARY KEY,
                    title TEXT,
                    zone TEXT,
                    severity INTEGER,
                    people INTEGER,
                    sensitivity INTEGER,
                    created INTEGER,
                    critical INTEGER,
                    cap TEXT,
                    status TEXT,
                    details TEXT
                );
                CREATE TABLE IF NOT EXISTS departmental_requests (
                    incident_id TEXT,
                    department TEXT,
                    units INTEGER,
                    PRIMARY KEY(incident_id, department)
                );
                CREATE TABLE IF NOT EXISTS resources (
                    id TEXT PRIMARY KEY,
                    dept TEXT,
                    zone TEXT,
                    capacity INTEGER,
                    equipment TEXT,
                    status TEXT,
                    mission TEXT,
                    provider TEXT,
                    onboard INTEGER,
                    maxKm REAL,
                    destination TEXT
                );
                CREATE TABLE IF NOT EXISTS hospitals (
                    id TEXT PRIMARY KEY,
                    name TEXT,
                    zone TEXT,
                    capacity INTEGER,
                    advanced INTEGER,
                    available INTEGER
                );
                CREATE TABLE IF NOT EXISTS allocation_plan (
                    resource TEXT PRIMARY KEY,
                    incident TEXT,
                    dept TEXT,
                    status TEXT,
                    eta INTEGER,
                    distance REAL,
                    hospital TEXT
                );
                CREATE TABLE IF NOT EXISTS audit_log (
                    at INTEGER,
                    event TEXT,
                    detail TEXT
                );
                CREATE TABLE IF NOT EXISTS weight_settings (
                    factor TEXT PRIMARY KEY,
                    weight INTEGER
                );
                CREATE TABLE IF NOT EXISTS dispatcher_accounts (
                    role TEXT PRIMARY KEY,
                    email TEXT,
                    access TEXT
                );

                -- Companion tables for full UI state & auth persistence
                CREATE TABLE IF NOT EXISTS app_meta (
                    key TEXT PRIMARY KEY,
                    value TEXT
                );
                CREATE TABLE IF NOT EXISTS approvals_log (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    at INTEGER,
                    resource TEXT,
                    incident TEXT,
                    decision TEXT,
                    dispatcher TEXT,
                    note TEXT
                );
                CREATE TABLE IF NOT EXISTS calls_log (
                    id TEXT PRIMARY KEY,
                    lang TEXT,
                    zone TEXT,
                    report TEXT,
                    incident TEXT
                );
                CREATE TABLE IF NOT EXISTS backup_requests (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    at INTEGER,
                    inc TEXT,
                    d TEXT,
                    zone TEXT,
                    status TEXT,
                    note TEXT
                );
                CREATE TABLE IF NOT EXISTS previous_plan (
                    resource TEXT PRIMARY KEY,
                    incident TEXT,
                    dept TEXT,
                    status TEXT,
                    eta INTEGER,
                    distance REAL,
                    hospital TEXT
                );
                CREATE TABLE IF NOT EXISTS shortages_log (
                    incident TEXT,
                    dept TEXT,
                    needed INTEGER,
                    served INTEGER,
                    missing INTEGER,
                    PRIMARY KEY(incident, dept)
                );
                CREATE TABLE IF NOT EXISTS ai_predictions (
                    incident_id TEXT PRIMARY KEY,
                    urgency_score REAL,
                    weighted_score REAL,
                    priority TEXT,
                    safety_override INTEGER,
                    source TEXT,
                    updated_clock INTEGER
                );
                CREATE TABLE IF NOT EXISTS resources_extra (
                    resource_id TEXT PRIMARY KEY,
                    extra_json TEXT
                );
                CREATE TABLE IF NOT EXISTS dispatcher_credentials (
                    role TEXT PRIMARY KEY,
                    password_hash TEXT NOT NULL,
                    salt TEXT NOT NULL,
                    iterations INTEGER NOT NULL,
                    updated_at REAL NOT NULL
                );
                CREATE TABLE IF NOT EXISTS sessions (
                    token_hash TEXT PRIMARY KEY,
                    role TEXT NOT NULL,
                    created_at REAL NOT NULL,
                    expires_at REAL NOT NULL
                );
                """
            )
            # Ensure default dispatcher accounts exist
            existing_roles = {
                r["role"] for r in conn.execute("SELECT role FROM dispatcher_accounts")
            }
            defaults = [
                ("Central", "central@rescuesync.demo", "All departments"),
                ("Medical", "medical@rescuesync.demo", "Medical approvals"),
                ("Fire", "fire@rescuesync.demo", "Fire approvals"),
                ("Police", "police@rescuesync.demo", "Police approvals"),
                ("Rescue", "rescue@rescuesync.demo", "Rescue approvals"),
            ]
            for row in defaults:
                if row[0] not in existing_roles:
                    conn.execute(
                        "INSERT INTO dispatcher_accounts(role, email, access) VALUES(?,?,?)",
                        row,
                    )
            # Ensure default weight settings exist
            if conn.execute("SELECT COUNT(*) FROM weight_settings").fetchone()[0] == 0:
                for f, w in zip(WEIGHT_FACTORS, (45, 20, 25, 10)):
                    conn.execute(
                        "INSERT INTO weight_settings(factor, weight) VALUES(?,?)",
                        (f, w),
                    )
            conn.commit()
        finally:
            conn.close()


def _get_meta(conn: sqlite3.Connection) -> dict[str, str]:
    return {
        r["key"]: r["value"]
        for r in conn.execute("SELECT key, value FROM app_meta").fetchall()
    }


def _set_meta(conn: sqlite3.Connection, key: str, value: Any) -> None:
    conn.execute(
        "INSERT INTO app_meta(key, value) VALUES(?,?) "
        "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
        (key, json.dumps(value)),
    )


def _load_meta_value(meta: dict[str, str], key: str, default: Any) -> Any:
    if key not in meta:
        return default
    try:
        return json.loads(meta[key])
    except Exception:
        return default


def load_weights(conn: sqlite3.Connection | None = None) -> list[int]:
    owns = conn is None
    if owns:
        conn = get_connection()
    try:
        rows = {
            r["factor"].lower(): int(r["weight"])
            for r in conn.execute("SELECT factor, weight FROM weight_settings").fetchall()
        }
        return [
            rows.get("severity", 45),
            rows.get("people affected", 20),
            rows.get("time sensitivity", 25),
            rows.get("waiting time", 10),
        ]
    finally:
        if owns:
            conn.close()


def load_incidents(conn: sqlite3.Connection | None = None) -> list[dict[str, Any]]:
    owns = conn is None
    if owns:
        conn = get_connection()
    try:
        needs_map: dict[str, dict[str, int]] = {}
        for r in conn.execute(
            "SELECT incident_id, department, units FROM departmental_requests"
        ).fetchall():
            needs_map.setdefault(r["incident_id"], {})[r["department"]] = int(r["units"])

        incidents = []
        for r in conn.execute("SELECT * FROM incidents ORDER BY id").fetchall():
            incidents.append(
                {
                    "id": r["id"],
                    "title": r["title"],
                    "zone": r["zone"],
                    "severity": int(r["severity"]),
                    "people": int(r["people"]),
                    "sensitivity": int(r["sensitivity"]),
                    "created": int(r["created"]),
                    "needs": needs_map.get(r["id"], {}),
                    "critical": bool(r["critical"]),
                    "cap": r["cap"] or "standard",
                    "status": r["status"] or "Open",
                    "details": r["details"] or "",
                }
            )
        return incidents
    finally:
        if owns:
            conn.close()


def load_resources(conn: sqlite3.Connection | None = None) -> list[dict[str, Any]]:
    owns = conn is None
    if owns:
        conn = get_connection()
    try:
        extras = {
            r["resource_id"]: json.loads(r["extra_json"])
            for r in conn.execute("SELECT resource_id, extra_json FROM resources_extra").fetchall()
        }
        resources = []
        for r in conn.execute("SELECT * FROM resources ORDER BY id").fetchall():
            item: dict[str, Any] = {
                "id": r["id"],
                "dept": r["dept"],
                "zone": r["zone"],
                "capacity": int(r["capacity"]),
                "equipment": r["equipment"] or "standard",
                "status": r["status"] or "Available",
                "mission": r["mission"],
                "provider": r["provider"] or "City response",
                "onboard": bool(r["onboard"]),
                "maxKm": float(r["maxKm"]) if r["maxKm"] is not None else 25.0,
                "destination": r["destination"],
            }
            if r["id"] in extras and isinstance(extras[r["id"]], dict):
                for k, v in extras[r["id"]].items():
                    item[k] = v
            resources.append(item)
        return resources
    finally:
        if owns:
            conn.close()


def load_hospitals(conn: sqlite3.Connection | None = None) -> list[dict[str, Any]]:
    owns = conn is None
    if owns:
        conn = get_connection()
    try:
        return [
            {
                "id": r["id"],
                "name": r["name"],
                "zone": r["zone"],
                "capacity": int(r["capacity"]),
                "advanced": bool(r["advanced"]),
                "available": bool(r["available"]),
            }
            for r in conn.execute("SELECT * FROM hospitals ORDER BY id").fetchall()
        ]
    finally:
        if owns:
            conn.close()


def load_plan(conn: sqlite3.Connection | None = None, table: str = "allocation_plan") -> list[dict[str, Any]]:
    if table not in ("allocation_plan", "previous_plan"):
        raise ValueError("Invalid plan table")
    owns = conn is None
    if owns:
        conn = get_connection()
    try:
        return [
            {
                "resource": r["resource"],
                "incident": r["incident"],
                "dept": r["dept"],
                "status": r["status"],
                "eta": int(r["eta"]) if r["eta"] is not None else 0,
                "distance": float(r["distance"]) if r["distance"] is not None else 0.0,
                "hospital": r["hospital"],
            }
            for r in conn.execute(f"SELECT * FROM {table} ORDER BY resource").fetchall()
        ]
    finally:
        if owns:
            conn.close()


def load_audit(conn: sqlite3.Connection | None = None, limit: int = 300) -> list[dict[str, Any]]:
    owns = conn is None
    if owns:
        conn = get_connection()
    try:
        rows = conn.execute(
            "SELECT at, event, detail FROM audit_log ORDER BY rowid DESC LIMIT ?",
            (int(limit),),
        ).fetchall()
        return [{"at": int(r["at"]), "event": r["event"], "detail": r["detail"]} for r in rows]
    finally:
        if owns:
            conn.close()


def append_audit(at: int, event: str, detail: str) -> None:
    with _db_lock:
        conn = get_connection()
        try:
            conn.execute(
                "INSERT INTO audit_log(at, event, detail) VALUES(?,?,?)",
                (int(at), str(event), str(detail)),
            )
            conn.commit()
        finally:
            conn.close()


def load_state() -> dict[str, Any]:
    with _db_lock:
        conn = get_connection()
        try:
            meta = _get_meta(conn)
            incidents = load_incidents(conn)
            max_seq = 110
            for inc in incidents:
                if inc["id"].startswith("INC-"):
                    try:
                        max_seq = max(max_seq, int(inc["id"].split("-")[1]))
                    except Exception:
                        pass

            approvals = [
                {
                    "at": int(r["at"]),
                    "resource": r["resource"],
                    "incident": r["incident"],
                    "decision": r["decision"],
                    "dispatcher": r["dispatcher"] or "Dispatcher",
                    "note": r["note"] or "",
                }
                for r in conn.execute(
                    "SELECT at, resource, incident, decision, dispatcher, note FROM approvals_log ORDER BY id DESC"
                ).fetchall()
            ]
            calls = [
                {
                    "id": r["id"],
                    "lang": r["lang"],
                    "zone": r["zone"],
                    "report": r["report"],
                    "incident": r["incident"],
                }
                for r in conn.execute("SELECT id, lang, zone, report, incident FROM calls_log").fetchall()
            ]
            backup = [
                {
                    "at": int(r["at"]),
                    "inc": r["inc"],
                    "d": r["d"],
                    "zone": r["zone"],
                    "status": r["status"],
                    "note": r["note"],
                }
                for r in conn.execute(
                    "SELECT at, inc, d, zone, status, note FROM backup_requests ORDER BY id DESC"
                ).fetchall()
            ]
            shortages = [
                {
                    "incident": r["incident"],
                    "dept": r["dept"],
                    "needed": int(r["needed"]),
                    "served": int(r["served"]),
                    "missing": int(r["missing"]),
                }
                for r in conn.execute("SELECT * FROM shortages_log").fetchall()
            ]
            ai_predictions = {
                r["incident_id"]: {
                    "urgency_score": float(r["urgency_score"]),
                    "weighted_score": float(r["weighted_score"]),
                    "priority": r["priority"],
                    "safety_override": bool(r["safety_override"]),
                    "source": r["source"],
                    "updated_clock": int(r["updated_clock"]),
                }
                for r in conn.execute("SELECT * FROM ai_predictions").fetchall()
            }

            return {
                "clock": int(_load_meta_value(meta, "clock", 605)),
                "weights": load_weights(conn),
                "incidents": incidents,
                "resources": load_resources(conn),
                "hospitals": load_hospitals(conn),
                "audit": load_audit(conn),
                "calls": calls,
                "approvals": approvals,
                "backup": backup,
                "previous": load_plan(conn, "previous_plan"),
                "plan": load_plan(conn, "allocation_plan"),
                "shortages": shortages,
                "scenario": _load_meta_value(meta, "scenario", "Overview"),
                "seq": int(_load_meta_value(meta, "seq", max_seq)),
                "solver": _load_meta_value(meta, "solver", "Exact min-cost flow (resource assignment)"),
                "lastReason": _load_meta_value(meta, "lastReason", "Loaded from SQLite database"),
                "trackingClock": int(_load_meta_value(meta, "trackingClock", 0)),
                "aiEnabled": bool(_load_meta_value(meta, "aiEnabled", True)),
                "aiPredictions": ai_predictions,
            }
        finally:
            conn.close()


def save_state(state: dict[str, Any]) -> None:
    """Persist full application state transactionally into normalized SQLite tables."""
    with _db_lock:
        conn = get_connection()
        try:
            conn.execute("BEGIN")

            # Meta
            _set_meta(conn, "clock", int(state.get("clock", 605)))
            _set_meta(conn, "scenario", str(state.get("scenario", "Overview")))
            _set_meta(conn, "seq", int(state.get("seq", 110)))
            _set_meta(conn, "solver", str(state.get("solver", "Exact min-cost flow (resource assignment)")))
            _set_meta(conn, "lastReason", str(state.get("lastReason", "")))
            _set_meta(conn, "trackingClock", int(state.get("trackingClock", 0)))
            _set_meta(conn, "aiEnabled", bool(state.get("aiEnabled", True)))

            # Weights
            weights = state.get("weights") or [45, 20, 25, 10]
            if len(weights) == 4:
                conn.execute("DELETE FROM weight_settings")
                for factor, w in zip(WEIGHT_FACTORS, weights):
                    conn.execute(
                        "INSERT INTO weight_settings(factor, weight) VALUES(?,?)",
                        (factor, int(w)),
                    )

            # Incidents + departmental_requests
            conn.execute("DELETE FROM departmental_requests")
            conn.execute("DELETE FROM incidents")
            for inc in state.get("incidents", []):
                conn.execute(
                    """
                    INSERT INTO incidents(id, title, zone, severity, people, sensitivity, created, critical, cap, status, details)
                    VALUES(?,?,?,?,?,?,?,?,?,?,?)
                    """,
                    (
                        str(inc["id"]),
                        str(inc.get("title", "")),
                        str(inc.get("zone", "MVP Colony")),
                        int(inc.get("severity", 50)),
                        int(inc.get("people", 1)),
                        int(inc.get("sensitivity", 50)),
                        int(inc.get("created", 0)),
                        1 if inc.get("critical") else 0,
                        str(inc.get("cap", "standard")),
                        str(inc.get("status", "Open")),
                        str(inc.get("details", "")),
                    ),
                )
                for dept, units in (inc.get("needs") or {}).items():
                    units_int = int(units or 0)
                    if units_int >= 0:
                        conn.execute(
                            "INSERT INTO departmental_requests(incident_id, department, units) VALUES(?,?,?)",
                            (str(inc["id"]), str(dept), units_int),
                        )

            # Resources + extras (tracking, lastPosition, replacement, breakdown)
            conn.execute("DELETE FROM resources_extra")
            conn.execute("DELETE FROM resources")
            core_keys = {
                "id", "dept", "zone", "capacity", "equipment", "status",
                "mission", "provider", "onboard", "maxKm", "destination",
            }
            for r in state.get("resources", []):
                conn.execute(
                    """
                    INSERT INTO resources(id, dept, zone, capacity, equipment, status, mission, provider, onboard, maxKm, destination)
                    VALUES(?,?,?,?,?,?,?,?,?,?,?)
                    """,
                    (
                        str(r["id"]),
                        str(r["dept"]),
                        str(r.get("zone", "MVP Colony")),
                        int(r.get("capacity", 1)),
                        str(r.get("equipment", "standard")),
                        str(r.get("status", "Available")),
                        r.get("mission"),
                        str(r.get("provider", "City response")),
                        1 if r.get("onboard") else 0,
                        float(r.get("maxKm", 25)),
                        r.get("destination"),
                    ),
                )
                extra = {k: v for k, v in r.items() if k not in core_keys}
                if extra:
                    conn.execute(
                        "INSERT INTO resources_extra(resource_id, extra_json) VALUES(?,?)",
                        (str(r["id"]), json.dumps(extra)),
                    )

            # Hospitals
            conn.execute("DELETE FROM hospitals")
            for h in state.get("hospitals", []):
                conn.execute(
                    "INSERT INTO hospitals(id, name, zone, capacity, advanced, available) VALUES(?,?,?,?,?,?)",
                    (
                        str(h["id"]),
                        str(h.get("name", "")),
                        str(h.get("zone", "MVP Colony")),
                        int(h.get("capacity", 0)),
                        1 if h.get("advanced") else 0,
                        1 if h.get("available", True) else 0,
                    ),
                )

            # Allocation plan & previous plan
            for table, key in (("allocation_plan", "plan"), ("previous_plan", "previous")):
                conn.execute(f"DELETE FROM {table}")
                for p in state.get(key, []):
                    conn.execute(
                        f"INSERT OR REPLACE INTO {table}(resource, incident, dept, status, eta, distance, hospital) VALUES(?,?,?,?,?,?,?)",
                        (
                            str(p["resource"]),
                            str(p["incident"]),
                            str(p["dept"]),
                            str(p.get("status", "Recommended")),
                            int(p.get("eta", 0)),
                            float(p.get("distance", 0.0)),
                            p.get("hospital"),
                        ),
                    )

            # Shortages
            conn.execute("DELETE FROM shortages_log")
            for sh in state.get("shortages", []):
                conn.execute(
                    "INSERT OR REPLACE INTO shortages_log(incident, dept, needed, served, missing) VALUES(?,?,?,?,?)",
                    (
                        str(sh["incident"]),
                        str(sh["dept"]),
                        int(sh.get("needed", 0)),
                        int(sh.get("served", 0)),
                        int(sh.get("missing", 0)),
                    ),
                )

            # Audit log (UI stores newest first; DB inserts oldest first so rowid DESC is newest first)
            conn.execute("DELETE FROM audit_log")
            for a in reversed(state.get("audit", [])[:300]):
                conn.execute(
                    "INSERT INTO audit_log(at, event, detail) VALUES(?,?,?)",
                    (int(a.get("at", 0)), str(a.get("event", "")), str(a.get("detail", ""))),
                )

            # Approvals log (UI stores newest first)
            conn.execute("DELETE FROM approvals_log")
            for ap in reversed(state.get("approvals", [])[:200]):
                conn.execute(
                    "INSERT INTO approvals_log(at, resource, incident, decision, dispatcher, note) VALUES(?,?,?,?,?,?)",
                    (
                        int(ap.get("at", 0)),
                        str(ap.get("resource", "")),
                        str(ap.get("incident", "")),
                        str(ap.get("decision", "")),
                        str(ap.get("dispatcher", "Dispatcher")),
                        str(ap.get("note", "")),
                    ),
                )

            # Calls log
            conn.execute("DELETE FROM calls_log")
            for c in state.get("calls", []):
                conn.execute(
                    "INSERT OR REPLACE INTO calls_log(id, lang, zone, report, incident) VALUES(?,?,?,?,?)",
                    (
                        str(c.get("id", "")),
                        str(c.get("lang", "")),
                        str(c.get("zone", "")),
                        str(c.get("report", "")),
                        c.get("incident"),
                    ),
                )

            # Backup requests
            conn.execute("DELETE FROM backup_requests")
            for b in reversed(state.get("backup", [])[:200]):
                conn.execute(
                    "INSERT INTO backup_requests(at, inc, d, zone, status, note) VALUES(?,?,?,?,?,?)",
                    (
                        int(b.get("at", 0)),
                        str(b.get("inc", "")),
                        str(b.get("d", "")),
                        str(b.get("zone", "")),
                        str(b.get("status", "Pending")),
                        str(b.get("note", "")),
                    ),
                )

            # Cached AI predictions (simulation-only)
            conn.execute("DELETE FROM ai_predictions")
            for inc_id, pred in (state.get("aiPredictions") or {}).items():
                if not isinstance(pred, dict) or pred.get("urgency_score") is None:
                    continue
                conn.execute(
                    """
                    INSERT OR REPLACE INTO ai_predictions(
                        incident_id, urgency_score, weighted_score, priority, safety_override, source, updated_clock
                    ) VALUES(?,?,?,?,?,?,?)
                    """,
                    (
                        str(inc_id),
                        float(pred["urgency_score"]),
                        float(pred.get("weighted_score", 0.0)),
                        str(pred.get("priority", "Low")),
                        1 if pred.get("safety_override") else 0,
                        str(pred.get("source", "ai_simulation")),
                        int(pred.get("updated_clock", state.get("clock", 0))),
                    ),
                )

            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()


def upsert_incident(inc: dict[str, Any]) -> None:
    with _db_lock:
        conn = get_connection()
        try:
            conn.execute(
                """
                INSERT INTO incidents(id, title, zone, severity, people, sensitivity, created, critical, cap, status, details)
                VALUES(?,?,?,?,?,?,?,?,?,?,?)
                ON CONFLICT(id) DO UPDATE SET
                    title=excluded.title, zone=excluded.zone, severity=excluded.severity,
                    people=excluded.people, sensitivity=excluded.sensitivity, created=excluded.created,
                    critical=excluded.critical, cap=excluded.cap, status=excluded.status, details=excluded.details
                """,
                (
                    str(inc["id"]), str(inc["title"]), str(inc["zone"]),
                    int(inc["severity"]), int(inc["people"]), int(inc["sensitivity"]),
                    int(inc["created"]), 1 if inc.get("critical") else 0,
                    str(inc.get("cap", "standard")), str(inc.get("status", "Open")),
                    str(inc.get("details", "")),
                ),
            )
            conn.execute("DELETE FROM departmental_requests WHERE incident_id=?", (str(inc["id"]),))
            for dept, units in (inc.get("needs") or {}).items():
                conn.execute(
                    "INSERT INTO departmental_requests(incident_id, department, units) VALUES(?,?,?)",
                    (str(inc["id"]), str(dept), max(0, int(units or 0))),
                )
            conn.commit()
        finally:
            conn.close()


def upsert_resource(r: dict[str, Any]) -> None:
    with _db_lock:
        conn = get_connection()
        try:
            conn.execute(
                """
                INSERT INTO resources(id, dept, zone, capacity, equipment, status, mission, provider, onboard, maxKm, destination)
                VALUES(?,?,?,?,?,?,?,?,?,?,?)
                ON CONFLICT(id) DO UPDATE SET
                    dept=excluded.dept, zone=excluded.zone, capacity=excluded.capacity,
                    equipment=excluded.equipment, status=excluded.status, mission=excluded.mission,
                    provider=excluded.provider, onboard=excluded.onboard, maxKm=excluded.maxKm,
                    destination=excluded.destination
                """,
                (
                    str(r["id"]), str(r["dept"]), str(r["zone"]),
                    int(r.get("capacity", 1)), str(r.get("equipment", "standard")),
                    str(r.get("status", "Available")), r.get("mission"),
                    str(r.get("provider", "City response")), 1 if r.get("onboard") else 0,
                    float(r.get("maxKm", 25.0)), r.get("destination"),
                ),
            )
            conn.commit()
        finally:
            conn.close()


def upsert_hospital(h: dict[str, Any]) -> None:
    with _db_lock:
        conn = get_connection()
        try:
            conn.execute(
                """
                INSERT INTO hospitals(id, name, zone, capacity, advanced, available)
                VALUES(?,?,?,?,?,?)
                ON CONFLICT(id) DO UPDATE SET
                    name=excluded.name, zone=excluded.zone, capacity=excluded.capacity,
                    advanced=excluded.advanced, available=excluded.available
                """,
                (
                    str(h["id"]), str(h["name"]), str(h["zone"]),
                    int(h.get("capacity", 0)), 1 if h.get("advanced") else 0,
                    1 if h.get("available", True) else 0,
                ),
            )
            conn.commit()
        finally:
            conn.close()


def save_weights(weights: list[int]) -> None:
    with _db_lock:
        conn = get_connection()
        try:
            conn.execute("DELETE FROM weight_settings")
            for factor, w in zip(WEIGHT_FACTORS, weights):
                conn.execute(
                    "INSERT INTO weight_settings(factor, weight) VALUES(?,?)",
                    (factor, int(w)),
                )
            conn.commit()
        finally:
            conn.close()
