"""Server-side salted PBKDF2 authentication & session management for RescueSync AI."""
from __future__ import annotations

import hashlib
import hmac
import os
import secrets
import threading
import time
from typing import Optional

from fastapi import Depends, HTTPException, Request

try:
    from .db import get_connection
except ImportError:
    from db import get_connection

SESSION_COOKIE = "rs_session"
SESSION_TTL_SECONDS = 12 * 3600
PBKDF2_ITERATIONS = 200_000

# Default demo passwords are read from environment variables if set;
# they are hashed with per-role random salt into SQLite and never sent to the browser.
_DEFAULT_PASSWORDS = {
    "Central": os.environ.get("RESCUESYNC_CENTRAL_PASSWORD", "Demo@2026"),
    "Medical": os.environ.get("RESCUESYNC_MEDICAL_PASSWORD", "Medical@2026"),
    "Fire": os.environ.get("RESCUESYNC_FIRE_PASSWORD", "Fire@2026"),
    "Police": os.environ.get("RESCUESYNC_POLICE_PASSWORD", "Police@2026"),
    "Rescue": os.environ.get("RESCUESYNC_RESCUE_PASSWORD", "Rescue@2026"),
}

_rate_lock = threading.Lock()
_failed_attempts: dict[str, list[float]] = {}
MAX_FAILED_PER_MINUTE = 10


def _hash_password(password: str, salt_hex: str, iterations: int = PBKDF2_ITERATIONS) -> str:
    dk = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        bytes.fromhex(salt_hex),
        iterations,
    )
    return dk.hex()


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def seed_credentials() -> None:
    """Seed hashed dispatcher credentials in SQLite if not already present."""
    conn = get_connection()
    try:
        existing = {
            r["role"] for r in conn.execute("SELECT role FROM dispatcher_credentials").fetchall()
        }
        now = time.time()
        for role, pwd in _DEFAULT_PASSWORDS.items():
            if role in existing:
                continue
            salt = secrets.token_hex(16)
            pwd_hash = _hash_password(pwd, salt, PBKDF2_ITERATIONS)
            conn.execute(
                "INSERT INTO dispatcher_credentials(role, password_hash, salt, iterations, updated_at) "
                "VALUES(?,?,?,?,?)",
                (role, pwd_hash, salt, PBKDF2_ITERATIONS, now),
            )
        conn.commit()
    finally:
        conn.close()


def _check_rate_limit(client_key: str) -> None:
    now = time.time()
    with _rate_lock:
        recent = [t for t in _failed_attempts.get(client_key, []) if now - t < 60.0]
        _failed_attempts[client_key] = recent
        if len(recent) >= MAX_FAILED_PER_MINUTE:
            raise HTTPException(
                status_code=429,
                detail="Too many failed sign-in attempts. Please wait a minute and try again.",
            )


def _record_failure(client_key: str) -> None:
    now = time.time()
    with _rate_lock:
        recent = [t for t in _failed_attempts.get(client_key, []) if now - t < 60.0]
        recent.append(now)
        _failed_attempts[client_key] = recent


def _clear_failures(client_key: str) -> None:
    with _rate_lock:
        _failed_attempts.pop(client_key, None)


def authenticate_password(password: str, client_key: str = "local") -> Optional[dict]:
    """Verify password against salted PBKDF2 hashes in SQLite (constant-time compare)."""
    _check_rate_limit(client_key)
    conn = get_connection()
    try:
        rows = conn.execute(
            """
            SELECT c.role, c.password_hash, c.salt, c.iterations, a.email, a.access
            FROM dispatcher_credentials c
            LEFT JOIN dispatcher_accounts a ON a.role = c.role
            """
        ).fetchall()
    finally:
        conn.close()

    matched = None
    for row in rows:
        candidate_hash = _hash_password(password, row["salt"], int(row["iterations"]))
        if hmac.compare_digest(candidate_hash, row["password_hash"]):
            matched = {
                "role": row["role"],
                "email": row["email"] or f"{row['role'].lower()}@rescuesync.demo",
                "access": row["access"] or f"{row['role']} approvals",
            }
    if matched is None:
        _record_failure(client_key)
        return None
    _clear_failures(client_key)
    return matched


def create_session(role: str) -> tuple[str, float]:
    token = secrets.token_urlsafe(32)
    token_hash = _hash_token(token)
    now = time.time()
    expires_at = now + SESSION_TTL_SECONDS
    conn = get_connection()
    try:
        conn.execute("DELETE FROM sessions WHERE expires_at < ?", (now,))
        conn.execute(
            "INSERT INTO sessions(token_hash, role, created_at, expires_at) VALUES(?,?,?,?)",
            (token_hash, role, now, expires_at),
        )
        conn.commit()
    finally:
        conn.close()
    return token, expires_at


def extract_token(request: Request) -> Optional[str]:
    auth_header = request.headers.get("Authorization", "")
    if auth_header.lower().startswith("bearer "):
        return auth_header[7:].strip()
    return request.cookies.get(SESSION_COOKIE)


def get_session(request: Request) -> Optional[dict]:
    token = extract_token(request)
    if not token:
        return None
    token_hash = _hash_token(token)
    now = time.time()
    conn = get_connection()
    try:
        row = conn.execute(
            """
            SELECT s.role, s.expires_at, a.email, a.access
            FROM sessions s
            LEFT JOIN dispatcher_accounts a ON a.role = s.role
            WHERE s.token_hash = ? AND s.expires_at > ?
            """,
            (token_hash, now),
        ).fetchone()
    finally:
        conn.close()
    if not row:
        return None
    return {
        "role": row["role"],
        "email": row["email"] or f"{row['role'].lower()}@rescuesync.demo",
        "access": row["access"] or f"{row['role']} approvals",
        "expires_at": float(row["expires_at"]),
    }


def delete_session(request: Request) -> None:
    token = extract_token(request)
    if not token:
        return
    token_hash = _hash_token(token)
    conn = get_connection()
    try:
        conn.execute("DELETE FROM sessions WHERE token_hash = ?", (token_hash,))
        conn.commit()
    finally:
        conn.close()


def require_user(request: Request) -> dict:
    session = get_session(request)
    if not session:
        raise HTTPException(status_code=401, detail="Authentication required. Please sign in.")
    return session


def can_access_dept(role: str, dept: str) -> bool:
    return role == "Central" or role.lower() == dept.lower()
