"""REST endpoints for the multi-user workforce server.

/api/0/auth/*        admin sign-in (first admin is created from the server PC)
/api/0/agent/*       employee PC registration, matched by the PC's IP address
/api/0/workforce/*   admin dashboard: employees, devices, live status, reports,
                     alerts and the audit log
"""

import logging
import re
import uuid
from datetime import datetime, timedelta, timezone
from functools import wraps
from typing import Any, Dict, List, Optional

from flask import Blueprint, current_app, g, jsonify, request
from werkzeug.security import check_password_hash, generate_password_hash

from . import metrics, reachability
from .db import DuplicateKey, NotConfigured, StorageError, get_db, strip_private
from .security import (
    audit,
    client_ip,
    end_session,
    forget_device,
    hash_token,
    is_loopback,
    issue_session,
    new_token,
    normalize_ip,
    now_iso,
    public_admin,
    raise_alert,
    session_admin,
)

logger = logging.getLogger(__name__)

auth_bp = Blueprint("workforce_auth", __name__, url_prefix="/api/0/auth")
agent_bp = Blueprint("workforce_agent", __name__, url_prefix="/api/0/agent")
admin_bp = Blueprint("workforce_admin", __name__, url_prefix="/api/0/workforce")

ROLES = ("admin", "registrar")
EMPLOYEE_CODE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
USERNAME = re.compile(r"^[A-Za-z0-9._@-]{3,64}$")

# Bucket ID prefix -> watcher key used by metrics. aw-watcher-rdp reports the
# spec's "remote" schema.
WATCHER_PREFIXES = {
    "aw-watcher-afk_": "afk",
    "aw-watcher-meeting_": "meeting",
    "aw-watcher-rdp_": "remote",
    "aw-watcher-remote_": "remote",
    "aw-watcher-vpn_": "vpn",
    "aw-watcher-input_": "input",
}


def _err(message: str, status: int = 400):
    return jsonify(error=message), status


def _storage_errors(f):
    @wraps(f)
    def wrapper(*args, **kwargs):
        try:
            return f(*args, **kwargs)
        except NotConfigured:
            return _err("MongoDB is not configured on aw-server.", 503)
        except StorageError:
            logger.exception("Workforce storage error")
            return _err("Could not reach the workforce database.", 503)

    return wrapper


def require_admin(*roles: str):
    """Require a signed-in admin; optionally restrict to some roles."""

    def decorator(f):
        @wraps(f)
        @_storage_errors
        def wrapper(*args, **kwargs):
            admin = getattr(g, "admin", None) or session_admin(get_db())
            if admin is None:
                return _err("Sign in to access ActivityWatch data.", 401)
            if roles and admin.get("role", "admin") not in roles:
                return _err("Your role is not allowed to do this.", 403)
            g.admin = admin
            return f(*args, **kwargs)

        return wrapper

    return decorator


def _json() -> Dict[str, Any]:
    data = request.get_json(silent=True)
    return data if isinstance(data, dict) else {}


def _text(data: Dict, key: str, max_len: int, required: bool = True) -> Optional[str]:
    value = data.get(key)
    if value is None and not required:
        return None
    if not isinstance(value, str) or not value.strip() or len(value.strip()) > max_len:
        raise ValueError(f"{key} must contain 1 to {max_len} characters.")
    return value.strip()


def _password(data: Dict) -> str:
    password = data.get("password")
    if not isinstance(password, str) or not 10 <= len(password) <= 256:
        raise ValueError("Password must contain 10 to 256 characters.")
    return password


# --- auth -------------------------------------------------------------------


@auth_bp.route("/status", methods=["GET"])
@_storage_errors
def auth_status():
    db = get_db()
    admin = session_admin(db)
    return jsonify(
        configured=db["admins"].count_documents({}) > 0,
        authenticated=admin is not None,
        user=public_admin(admin) if admin else None,
    )


@auth_bp.route("/setup", methods=["POST"])
@_storage_errors
def auth_setup():
    """Create the first admin. Only allowed from the server PC itself."""
    if not is_loopback(client_ip()):
        return _err("First-time setup must be done on the server PC.", 403)
    db = get_db()
    if db["admins"].count_documents({}) > 0:
        return _err("Setup is already complete. Sign in instead.", 409)
    data = _json()
    try:
        name = _text(data, "name", 120)
        username = _text(data, "username", 64)
        password = _password(data)
    except ValueError as e:
        return _err(str(e))
    if not USERNAME.match(username):
        return _err("Username may use letters, digits and . _ @ - (3-64 chars).")
    admin = {
        "_id": uuid.uuid4().hex,
        "username": username.lower(),
        "name": name,
        "role": "admin",
        "status": "active",
        "password_hash": generate_password_hash(password),
        "created_at": now_iso(),
        "created_by": None,
    }
    try:
        db["admins"].insert_one(admin)
    except DuplicateKey:
        return _err("Setup is already complete. Sign in instead.", 409)
    g.admin = admin
    audit(db, "admin_created", admin["username"], {"role": "admin", "setup": True})
    return jsonify(token=issue_session(db, admin), user=public_admin(admin)), 201


@auth_bp.route("/login", methods=["POST"])
@_storage_errors
def auth_login():
    data = _json()
    username = data.get("username")
    password = data.get("password")
    if not isinstance(username, str) or not isinstance(password, str):
        return _err("Username and password are required.")
    db = get_db()
    admin = db["admins"].find_one({"username": username.strip().lower()})
    if (
        not admin
        or admin.get("status", "active") != "active"
        or not check_password_hash(admin["password_hash"], password)
    ):
        return _err("The username or password is incorrect.", 401)
    g.admin = admin
    audit(db, "admin_login", admin["username"])
    return jsonify(token=issue_session(db, admin), user=public_admin(admin))


@auth_bp.route("/logout", methods=["POST"])
@_storage_errors
def auth_logout():
    end_session(get_db())
    return jsonify(ok=True)


# --- agent registration -----------------------------------------------------


@agent_bp.route("/register", methods=["POST"])
@_storage_errors
def agent_register():
    """Bind an employee PC to the employee registered with its IP address.

    Body: {"machine_guid", "hostname", "local_ips": [...], "windows_user"}

    The IP the server sees must equal the employee's registered PC IP. If only
    an IP the agent reports matches (e.g. traffic arrives through a VPN or
    NAT), the PC is created as "pending" until an admin approves it.
    """
    data = _json()
    machine_guid = data.get("machine_guid")
    hostname = data.get("hostname")
    if not isinstance(machine_guid, str) or not 8 <= len(machine_guid) <= 128:
        return _err("machine_guid is required.")
    if not isinstance(hostname, str) or not hostname.strip() or len(hostname) > 255:
        return _err("hostname is required.")
    reported = data.get("local_ips") if isinstance(data.get("local_ips"), list) else []
    local_ips = [ip for ip in (normalize_ip(v) for v in reported[:16]) if ip]
    windows_user = data.get("windows_user")
    windows_user = windows_user[:256] if isinstance(windows_user, str) else None

    db = get_db()
    source_ip = normalize_ip(client_ip()) or client_ip()
    employee = db["employees"].find_one({"pc_ip": source_ip})
    matched_by = "source_ip"
    if employee is None:
        matched_by = "reported_ip"
        for ip in local_ips:
            employee = db["employees"].find_one({"pc_ip": ip})
            if employee:
                break

    if employee is None or employee.get("status", "active") != "active":
        raise_alert(
            db,
            "unregistered_pc",
            f"Unregistered PC {hostname} ({source_ip}) tried to connect",
            key=machine_guid,
            details={
                "hostname": hostname,
                "source_ip": source_ip,
                "local_ips": local_ips,
                "windows_user": windows_user,
            },
        )
        if employee is not None:
            return _err(f"Employee {employee['_id']} is disabled.", 403)
        return _err(
            f"This PC ({source_ip}) is not registered. Ask your admin to add "
            "your employee record with this PC's IP address.",
            403,
        )

    device = db["devices"].find_one({"machine_guid": machine_guid})
    token = new_token()
    status = "active" if matched_by == "source_ip" else "pending"
    stamp = now_iso()
    fields = {
        "employee_id": employee["_id"],
        "hostname": hostname.strip(),
        "local_ips": local_ips,
        "windows_user": windows_user,
        "last_ip": source_ip,
        "token_hash": hash_token(token),
        "registered_at": stamp,
        "matched_by": matched_by,
    }
    if device is None:
        client_id = uuid.uuid4().hex[:16]
        db["devices"].insert_one(
            {
                "_id": client_id,
                "machine_guid": machine_guid,
                "status": status,
                "first_seen": stamp,
                "last_seen": None,
                **fields,
            }
        )
    else:
        client_id = device["_id"]
        forget_device(device.get("token_hash"))
        if device.get("status") == "revoked":
            status = "revoked"
        elif device.get("status") == "active" and device.get("employee_id") == employee["_id"]:
            status = "active"
        if device.get("employee_id") != employee["_id"]:
            raise_alert(
                db,
                "device_reassigned",
                f"PC {hostname} moved from {device.get('employee_id')} to "
                f"{employee['_id']}",
                key=client_id,
                employee_id=employee["_id"],
                client_id=client_id,
            )
        db["devices"].update_one({"_id": client_id}, {"$set": {"status": status, **fields}})

    if status == "pending":
        raise_alert(
            db,
            "device_pending",
            f"PC {hostname} for {employee['_id']} connected from {source_ip}, "
            f"not the registered IP {employee.get('pc_ip')}: approval needed",
            key=client_id,
            employee_id=employee["_id"],
            client_id=client_id,
        )
    audit(
        db,
        "device_registered",
        client_id,
        {"employee_id": employee["_id"], "hostname": hostname, "status": status},
    )
    if status == "revoked":
        return _err("This PC has been revoked by an admin.", 403)
    return jsonify(
        client_id=client_id,
        token=token,
        status=status,
        employee={"id": employee["_id"], "name": employee.get("name")},
    )


# --- admins -----------------------------------------------------------------


@admin_bp.route("/admins", methods=["GET"])
@require_admin("admin")
def list_admins():
    admins = get_db()["admins"].find({})
    return jsonify(
        [
            {**public_admin(a), "status": a.get("status", "active"),
             "created_at": a.get("created_at"), "created_by": a.get("created_by")}
            for a in sorted(admins, key=lambda a: a["username"])
        ]
    )


@admin_bp.route("/admins", methods=["POST"])
@require_admin("admin")
def create_admin():
    data = _json()
    try:
        name = _text(data, "name", 120)
        username = _text(data, "username", 64)
        password = _password(data)
    except ValueError as e:
        return _err(str(e))
    role = data.get("role", "registrar")
    if role not in ROLES:
        return _err(f"role must be one of {', '.join(ROLES)}.")
    if not USERNAME.match(username):
        return _err("Username may use letters, digits and . _ @ - (3-64 chars).")
    db = get_db()
    admin = {
        "_id": uuid.uuid4().hex,
        "username": username.lower(),
        "name": name,
        "role": role,
        "status": "active",
        "password_hash": generate_password_hash(password),
        "created_at": now_iso(),
        "created_by": g.admin["username"],
    }
    try:
        db["admins"].insert_one(admin)
    except DuplicateKey:
        return _err("That username is already taken.", 409)
    audit(db, "admin_created", admin["username"], {"role": role})
    return jsonify(public_admin(admin)), 201


# --- employees --------------------------------------------------------------


def _employee_out(emp: Dict[str, Any], devices: List[Dict]) -> Dict[str, Any]:
    return {
        "id": emp["_id"],
        "name": emp.get("name"),
        "department": emp.get("department"),
        "pc_ip": emp.get("pc_ip"),
        "pc_name": emp.get("pc_name"),
        "status": emp.get("status", "active"),
        "registered_by": emp.get("registered_by"),
        "registered_at": emp.get("registered_at"),
        "updated_at": emp.get("updated_at"),
        "devices": [_device_out(d) for d in devices],
    }


def _device_out(device: Dict[str, Any]) -> Dict[str, Any]:
    return {**strip_private(device, ("token_hash", "_id")), "client_id": device["_id"]}


def _validate_employee(data: Dict, partial: bool) -> Dict[str, Any]:
    out: Dict[str, Any] = {}
    if not partial or "name" in data:
        out["name"] = _text(data, "name", 120)
    if not partial or "pc_ip" in data:
        ip = normalize_ip(data.get("pc_ip"))
        if ip is None:
            raise ValueError("pc_ip must be a valid IP address, e.g. 192.168.1.23.")
        out["pc_ip"] = ip
    for key, limit in (("department", 120), ("pc_name", 255)):
        if key in data:
            value = data.get(key)
            out[key] = value.strip()[:limit] if isinstance(value, str) and value.strip() else None
    if partial and "status" in data:
        if data["status"] not in ("active", "disabled"):
            raise ValueError("status must be active or disabled.")
        out["status"] = data["status"]
    return out


@admin_bp.route("/employees", methods=["GET"])
@require_admin()
def list_employees():
    db = get_db()
    devices = db["devices"].find({})
    employees = sorted(db["employees"].find({}), key=lambda e: e["_id"])
    return jsonify(
        [
            _employee_out(e, [d for d in devices if d.get("employee_id") == e["_id"]])
            for e in employees
        ]
    )


@admin_bp.route("/employees", methods=["POST"])
@require_admin()
def create_employee():
    """Register an employee (on their behalf) with their PC's IP address."""
    data = _json()
    code = data.get("id")
    if not isinstance(code, str) or not EMPLOYEE_CODE.match(code.strip()):
        return _err("id (employee ID) may use letters, digits and . _ - (max 64).")
    try:
        fields = _validate_employee(data, partial=False)
    except ValueError as e:
        return _err(str(e))
    stamp = now_iso()
    employee = {
        "_id": code.strip().upper(),
        **fields,
        "status": "active",
        "registered_by": g.admin["username"],
        "registered_at": stamp,
        "updated_at": stamp,
    }
    db = get_db()
    try:
        db["employees"].insert_one(employee)
    except DuplicateKey as e:
        if e.field == "pc_ip":
            return _err(f"PC IP {fields['pc_ip']} is already assigned to another employee.", 409)
        return _err(f"Employee ID {employee['_id']} already exists.", 409)
    audit(db, "employee_registered", employee["_id"],
          {"name": employee["name"], "pc_ip": employee["pc_ip"]})
    return jsonify(_employee_out(employee, [])), 201


@admin_bp.route("/employees/<string:code>", methods=["GET"])
@require_admin()
def get_employee(code: str):
    db = get_db()
    employee = db["employees"].find_one({"_id": code.upper()})
    if not employee:
        return _err("Employee not found.", 404)
    return jsonify(_employee_out(employee, db["devices"].find({"employee_id": employee["_id"]})))


@admin_bp.route("/employees/<string:code>", methods=["PATCH"])
@require_admin()
def update_employee(code: str):
    db = get_db()
    employee = db["employees"].find_one({"_id": code.upper()})
    if not employee:
        return _err("Employee not found.", 404)
    try:
        fields = _validate_employee(_json(), partial=True)
    except ValueError as e:
        return _err(str(e))
    if not fields:
        return _err("Nothing to update.")
    fields["updated_at"] = now_iso()
    try:
        db["employees"].update_one({"_id": employee["_id"]}, {"$set": fields})
    except DuplicateKey:
        return _err(f"PC IP {fields.get('pc_ip')} is already assigned to another employee.", 409)
    changes = {k: {"from": employee.get(k), "to": v} for k, v in fields.items()
               if k != "updated_at" and employee.get(k) != v}
    audit(db, "employee_updated", employee["_id"], changes)
    updated = db["employees"].find_one({"_id": employee["_id"]})
    return jsonify(_employee_out(updated, db["devices"].find({"employee_id": employee["_id"]})))


# --- devices ----------------------------------------------------------------


@admin_bp.route("/devices", methods=["GET"])
@require_admin()
def list_devices():
    devices = get_db()["devices"].find({})
    return jsonify([_device_out(d) for d in sorted(devices, key=lambda d: d.get("hostname", ""))])


def _set_device_status(client_id: str, status: str, action: str):
    db = get_db()
    device = db["devices"].find_one({"_id": client_id})
    if not device:
        return _err("Device not found.", 404)
    db["devices"].update_one({"_id": client_id}, {"$set": {"status": status}})
    forget_device(device.get("token_hash"))
    audit(db, action, client_id, {"employee_id": device.get("employee_id")})
    return jsonify(_device_out(db["devices"].find_one({"_id": client_id})))


@admin_bp.route("/devices/<string:client_id>/approve", methods=["POST"])
@require_admin()
def approve_device(client_id: str):
    return _set_device_status(client_id, "active", "device_approved")


@admin_bp.route("/devices/<string:client_id>/revoke", methods=["POST"])
@require_admin()
def revoke_device(client_id: str):
    return _set_device_status(client_id, "revoked", "device_revoked")


# --- alerts + audit ---------------------------------------------------------


@admin_bp.route("/alerts", methods=["GET"])
@require_admin()
def list_alerts():
    query = {} if request.args.get("all") else {"resolved": False}
    alerts = get_db()["alerts"].find(query)
    alerts.sort(key=lambda a: a.get("last_at", ""), reverse=True)
    return jsonify([{**strip_private(a, ("_id",)), "id": str(a["_id"])} for a in alerts[:500]])


@admin_bp.route("/alerts/<string:alert_id>/resolve", methods=["POST"])
@require_admin()
def resolve_alert(alert_id: str):
    db = get_db()
    alert = next((a for a in db["alerts"].find({}) if str(a["_id"]) == alert_id), None)
    if not alert:
        return _err("Alert not found.", 404)
    db["alerts"].update_one(
        {"_id": alert["_id"]},
        {"$set": {"resolved": True, "resolved_by": g.admin["username"], "resolved_at": now_iso()}},
    )
    audit(db, "alert_resolved", alert_id, {"kind": alert.get("kind")})
    return jsonify(ok=True)


@admin_bp.route("/audit", methods=["GET"])
@require_admin("admin")
def list_audit():
    entries = get_db()["audit"].find({})
    entries.sort(key=lambda a: a.get("at", ""), reverse=True)
    return jsonify([strip_private(a, ("_id",)) for a in entries[:500]])


# --- live status + reports --------------------------------------------------


def _device_buckets(client_id: str) -> Dict[str, List[str]]:
    by_watcher: Dict[str, List[str]] = {}
    suffix = "_" + client_id
    for bucket_id in current_app.api.get_buckets():
        if not bucket_id.endswith(suffix):
            continue
        for prefix, watcher in WATCHER_PREFIXES.items():
            if bucket_id.startswith(prefix):
                by_watcher.setdefault(watcher, []).append(bucket_id)
    return by_watcher


def _events(bucket_ids: List[str], limit: int = -1, start=None, end=None) -> List[Dict]:
    events: List[Dict] = []
    for bucket_id in bucket_ids:
        events.extend(current_app.api.get_events(bucket_id, limit=limit, start=start, end=end))
    return events


def _employee_live(employee: Dict, devices: List[Dict], now: datetime, db) -> Dict:
    best: Optional[Dict] = None
    best_device: Optional[Dict] = None
    for device in devices:
        if device.get("status") != "active":
            continue
        buckets = _device_buckets(device["_id"])
        latest = {w: _events(ids, limit=3) for w, ids in buckets.items()}
        status = metrics.live_status(latest, now)
        if best is None or (status["last_seen"] or "") > (best["last_seen"] or ""):
            best, best_device = status, device
    status = best or metrics.live_status({}, now)
    if best_device and status.get("meeting") and status.get("remote"):
        raise_alert(
            db,
            "remote_during_meeting",
            f"{employee['_id']} {employee.get('name', '')}: in "
            f"{status['meeting'].get('app')} meeting while the PC is remote-controlled "
            f"({status['remote'].get('tool')} from "
            f"{status['remote'].get('client_name') or status['remote'].get('client_ip') or 'unknown'})",
            key=f"{best_device['_id']}:{now.date().isoformat()}",
            employee_id=employee["_id"],
            client_id=best_device["_id"],
            details={"meeting": status["meeting"], "remote": status["remote"]},
        )
    return {
        "employee": {
            "id": employee["_id"],
            "name": employee.get("name"),
            "department": employee.get("department"),
            "pc_ip": employee.get("pc_ip"),
            "pc_name": employee.get("pc_name"),
            "status": employee.get("status", "active"),
        },
        "device": (
            {"client_id": best_device["_id"], "hostname": best_device.get("hostname"),
             "last_ip": best_device.get("last_ip"),
             "windows_user": best_device.get("windows_user")}
            if best_device else None
        ),
        "registered_devices": len(devices),
        # Only meaningful while the agent is silent: True = PC on, agent not
        # running; False = PC off/unreachable; None = not checked yet.
        "pc_reachable": None if status["online"] else reachability.reachable(employee.get("pc_ip")),
        **status,
    }


@admin_bp.route("/live", methods=["GET"])
@require_admin()
def live():
    db = get_db()
    now = datetime.now(timezone.utc)
    devices = db["devices"].find({})
    rows = [
        _employee_live(e, [d for d in devices if d.get("employee_id") == e["_id"]], now, db)
        for e in sorted(db["employees"].find({}), key=lambda e: e["_id"])
    ]
    return jsonify(now=now.isoformat(), employees=rows)


def _range() -> tuple:
    """Report range from ?start=&end= (ISO 8601); defaults to the last 24 hours."""
    end_arg, start_arg = request.args.get("end"), request.args.get("start")
    end = metrics.parse_ts(end_arg) if end_arg else datetime.now(timezone.utc)
    start = metrics.parse_ts(start_arg) if start_arg else end - timedelta(days=1)
    if end <= start or end - start > timedelta(days=93):
        raise ValueError("start must be before end, and the range at most 93 days.")
    return start, end


def _employee_report(employee_id: str, start: datetime, end: datetime, db) -> Dict:
    events: Dict[str, List[Dict]] = {}
    for device in db["devices"].find({"employee_id": employee_id}):
        for watcher, ids in _device_buckets(device["_id"]).items():
            events.setdefault(watcher, []).extend(_events(ids, start=start, end=end))
    return metrics.day_report(events, start, end)


@admin_bp.route("/employees/<string:code>/report", methods=["GET"])
@require_admin()
def employee_report(code: str):
    db = get_db()
    employee = db["employees"].find_one({"_id": code.upper()})
    if not employee:
        return _err("Employee not found.", 404)
    try:
        start, end = _range()
    except ValueError as e:
        return _err(str(e))
    report = _employee_report(employee["_id"], start, end, db)
    return jsonify(employee={"id": employee["_id"], "name": employee.get("name")}, **report)


@admin_bp.route("/report", methods=["GET"])
@require_admin()
def team_report():
    db = get_db()
    try:
        start, end = _range()
    except ValueError as e:
        return _err(str(e))
    rows = []
    for employee in sorted(db["employees"].find({}), key=lambda e: e["_id"]):
        report = _employee_report(employee["_id"], start, end, db)
        rows.append(
            {
                "employee": {"id": employee["_id"], "name": employee.get("name"),
                             "department": employee.get("department")},
                "active_seconds": report["activity"]["active_seconds"],
                "afk_seconds": report["activity"]["afk_seconds"],
                "meeting_seconds": report["meetings"]["total_seconds"],
                "meeting_active_seconds": report["meetings"]["active_seconds"],
                "meetings": report["meetings"]["meetings"],
                "meeting_apps": {a["app"]: a["total_seconds"] for a in report["meetings"]["apps"]},
                "remote_seconds": report["remote"]["total_seconds"],
                "vpn_seconds": report["vpn"]["total_seconds"],
            }
        )
    return jsonify(start=start.isoformat(), end=end.isoformat(), employees=rows)
