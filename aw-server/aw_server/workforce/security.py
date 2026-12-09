"""Who may call which /api/0 endpoint on the central server.

Three kinds of caller:

* **Public** - ``GET /api/0/info``, ``/api/0/auth/*`` (admin login) and
  ``POST /api/0/agent/register`` (employee PC enrolment, checked by IP).
* **Device** - an employee PC's agent/watchers, sending
  ``Authorization: Bearer <device token>``. A device may only create and write
  to its own buckets, whose IDs end with ``_<client_id>``.
* **Admin** - the dashboard, sending ``X-AW-Session: <session token>``. Admins
  can read everything.

Every device request is also checked against the employee's registered PC IP;
a mismatch is stored and raises an ``ip_mismatch`` alert.
"""

import hashlib
import ipaddress
import logging
import secrets
import threading
import time
from datetime import datetime, timezone
from typing import Any, Dict, Optional, Tuple

from flask import Flask, g, jsonify, request

from .db import DuplicateKey, NotConfigured, StorageError, get_db

logger = logging.getLogger(__name__)

SESSION_SECONDS = 12 * 60 * 60
CACHE_SECONDS = 30
SEEN_WRITE_SECONDS = 30

_cache_lock = threading.Lock()
_device_cache: Dict[str, Tuple[float, Dict[str, Any]]] = {}
_last_seen_write: Dict[str, float] = {}


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def new_token() -> str:
    return secrets.token_urlsafe(32)


def client_ip() -> str:
    """IP address of the caller as seen by the server."""
    return request.remote_addr or ""


def is_loopback(ip: str) -> bool:
    try:
        return ipaddress.ip_address(ip).is_loopback
    except ValueError:
        return False


def normalize_ip(value: Any) -> Optional[str]:
    """Return a canonical IP string, or None if value is not an IP address."""
    if not isinstance(value, str):
        return None
    try:
        return str(ipaddress.ip_address(value.strip()))
    except ValueError:
        return None


def clear_caches() -> None:
    with _cache_lock:
        _device_cache.clear()
        _last_seen_write.clear()


def forget_device(token_hash: Optional[str]) -> None:
    if not token_hash:
        return
    with _cache_lock:
        _device_cache.pop(token_hash, None)


# --- audit + alerts ---------------------------------------------------------


def audit(db, action: str, target: str = "", details: Optional[Dict] = None) -> None:
    actor = getattr(g, "admin", None)
    device = getattr(g, "device", None)
    db["audit"].insert_one(
        {
            "at": now_iso(),
            "actor": actor["username"] if actor else None,
            "device": device["_id"] if device else None,
            "action": action,
            "target": target,
            "details": details or {},
            "ip": client_ip() if request else None,
        }
    )


def raise_alert(
    db,
    kind: str,
    message: str,
    *,
    key: str,
    employee_id: Optional[str] = None,
    client_id: Optional[str] = None,
    details: Optional[Dict] = None,
) -> None:
    """Open an alert, or bump the open alert with the same kind and key."""
    existing = db["alerts"].find_one({"kind": kind, "key": key, "resolved": False})
    stamp = now_iso()
    if existing:
        db["alerts"].update_one(
            {"_id": existing["_id"]},
            {
                "$set": {
                    "last_at": stamp,
                    "count": existing.get("count", 1) + 1,
                    "message": message,
                    "details": details or {},
                }
            },
        )
        return
    db["alerts"].insert_one(
        {
            "kind": kind,
            "key": key,
            "message": message,
            "employee_id": employee_id,
            "client_id": client_id,
            "details": details or {},
            "first_at": stamp,
            "last_at": stamp,
            "count": 1,
            "resolved": False,
        }
    )


# --- admin sessions ---------------------------------------------------------


def issue_session(db, admin: Dict[str, Any]) -> str:
    token = new_token()
    db["sessions"].insert_one(
        {
            "token_hash": hash_token(token),
            "admin_id": admin["_id"],
            "expires_at": time.time() + SESSION_SECONDS,
            "created_at": now_iso(),
        }
    )
    return token


def session_admin(db) -> Optional[Dict[str, Any]]:
    token = request.headers.get("X-AW-Session", "").strip()
    if not token:
        return None
    session = db["sessions"].find_one({"token_hash": hash_token(token)})
    if not session or session.get("expires_at", 0) <= time.time():
        return None
    admin = db["admins"].find_one({"_id": session["admin_id"]})
    if not admin or admin.get("status", "active") != "active":
        return None
    return admin


def end_session(db) -> None:
    token = request.headers.get("X-AW-Session", "").strip()
    if token:
        db["sessions"].delete_one({"token_hash": hash_token(token)})


def public_admin(admin: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "id": admin["_id"],
        "username": admin["username"],
        "name": admin.get("name", admin["username"]),
        "role": admin.get("role", "admin"),
    }


# --- devices ----------------------------------------------------------------


def device_for_token(db, token: str) -> Optional[Dict[str, Any]]:
    token_hash = hash_token(token)
    now = time.time()
    with _cache_lock:
        cached = _device_cache.get(token_hash)
        if cached and cached[0] > now:
            return cached[1]
    device = db["devices"].find_one({"token_hash": token_hash})
    if device:
        with _cache_lock:
            _device_cache[token_hash] = (now + CACHE_SECONDS, device)
    return device


def _note_device_seen(db, device: Dict[str, Any], ip: str) -> None:
    """Throttled last_seen/IP update plus the registered-IP check."""
    now = time.time()
    client_id = device["_id"]
    with _cache_lock:
        if now - _last_seen_write.get(client_id, 0) < SEEN_WRITE_SECONDS:
            return
        _last_seen_write[client_id] = now

    update = {"last_seen": now_iso(), "last_ip": ip}
    db["devices"].update_one({"_id": client_id}, {"$set": update})

    employee = db["employees"].find_one({"_id": device.get("employee_id")})
    registered = employee.get("pc_ip") if employee else None
    if registered and ip and normalize_ip(ip) != normalize_ip(registered):
        raise_alert(
            db,
            "ip_mismatch",
            f"{employee['_id']} {employee.get('name', '')}: data from {ip}, "
            f"registered PC IP is {registered}",
            key=client_id,
            employee_id=employee["_id"],
            client_id=client_id,
            details={"seen_ip": ip, "registered_ip": registered},
        )


_DEVICE_WRITE_SUFFIXES = ((), ("heartbeat",), ("events",))


def _device_may(device: Dict[str, Any], segments, method: str) -> bool:
    # segments look like ["api", "0", "buckets", "<bucket_id>", ...]
    if method != "POST" or len(segments) < 4 or segments[2] != "buckets":
        return False
    if tuple(segments[4:]) not in _DEVICE_WRITE_SUFFIXES:
        return False
    return segments[3].endswith("_" + device["_id"])


def _is_public(segments, method: str) -> bool:
    if segments == ["api", "0", "info"] and method == "GET":
        return True
    if segments[:3] == ["api", "0", "auth"]:
        return True
    if segments == ["api", "0", "agent", "register"] and method == "POST":
        return True
    return False


def _error(message: str, status: int):
    return jsonify(error=message), status


def register_gate(app: Flask) -> None:
    @app.before_request
    def workforce_gate():
        if not app.config.get("WORKFORCE_ENFORCE", not app.testing):
            return None
        if request.method == "OPTIONS":
            return None
        segments = [s for s in request.path.split("/") if s]
        if not segments or segments[0] != "api":
            return None
        if _is_public(segments, request.method):
            return None

        try:
            db = get_db()
            scheme, _, token = request.headers.get("Authorization", "").partition(" ")
            if scheme.lower() == "bearer" and token:
                device = device_for_token(db, token.strip())
                if device is None:
                    return _error("Unknown device token. Re-register this PC.", 401)
                if device.get("status") != "active":
                    return _error(
                        f"This PC is {device.get('status', 'not active')}. "
                        "Ask your admin to approve it.",
                        403,
                    )
                if not _device_may(device, segments, request.method):
                    return _error("Devices may only write to their own buckets.", 403)
                g.device = device
                _note_device_seen(db, device, client_ip())
                return None

            admin = session_admin(db)
            if admin is not None:
                g.admin = admin
                return None
        except NotConfigured:
            return _error("MongoDB is not configured on aw-server.", 503)
        except (StorageError, DuplicateKey):
            logger.exception("Workforce storage error")
            return _error("Could not reach the workforce database.", 503)

        return _error("Sign in to access ActivityWatch data.", 401)
