import uuid
from datetime import datetime, timedelta, timezone

import pytest

from aw_server.workforce.db import MemoryDB
from aw_server.workforce.security import clear_caches

SERVER = "127.0.0.1"
EMP_IP = "192.168.1.23"


@pytest.fixture
def db(app, monkeypatch):
    memory = MemoryDB()
    monkeypatch.setitem(app.config, "WORKFORCE_DB", memory)
    monkeypatch.setitem(app.config, "WORKFORCE_ENFORCE", True)
    clear_caches()
    yield memory
    clear_caches()


def call(client, method, path, ip=SERVER, **kwargs):
    return client.open(path, method=method, environ_base={"REMOTE_ADDR": ip}, **kwargs)


@pytest.fixture
def admin(flask_client, db):
    r = call(flask_client, "POST", "/api/0/auth/setup",
             json={"name": "Head Admin", "username": "admin", "password": "a-strong-password"})
    assert r.status_code == 201, r.json
    return {"X-AW-Session": r.json["token"]}


def register_employee(client, admin, code="EMP-1023", ip=EMP_IP):
    r = call(client, "POST", "/api/0/workforce/employees", headers=admin,
             json={"id": code, "name": "Ravi Kumar", "department": "Sales", "pc_ip": ip})
    assert r.status_code == 201, r.json
    return r.json


def register_pc(client, ip=EMP_IP, guid=None):
    return call(client, "POST", "/api/0/agent/register", ip=ip, json={
        "machine_guid": guid or str(uuid.uuid4()),
        "hostname": "SALES-PC-07",
        "local_ips": [ip],
        "windows_user": "ravi",
    })


def test_first_admin_setup_only_from_server_pc(flask_client, db):
    r = call(flask_client, "POST", "/api/0/auth/setup", ip=EMP_IP,
             json={"name": "X", "username": "admin", "password": "a-strong-password"})
    assert r.status_code == 403


def test_setup_once_then_login(flask_client, db, admin):
    r = call(flask_client, "POST", "/api/0/auth/setup",
             json={"name": "Y", "username": "other", "password": "a-strong-password"})
    assert r.status_code == 409
    r = call(flask_client, "POST", "/api/0/auth/login",
             json={"username": "ADMIN", "password": "wrong-password!!"})
    assert r.status_code == 401
    r = call(flask_client, "POST", "/api/0/auth/login",
             json={"username": "admin", "password": "a-strong-password"})
    assert r.status_code == 200
    status = call(flask_client, "GET", "/api/0/auth/status",
                  headers={"X-AW-Session": r.json["token"]}).json
    assert status["authenticated"] is True and status["user"]["role"] == "admin"


def test_dashboard_api_requires_session(flask_client, db):
    assert call(flask_client, "GET", "/api/0/buckets/").status_code == 401
    assert call(flask_client, "GET", "/api/0/workforce/live").status_code == 401
    assert call(flask_client, "GET", "/api/0/info").status_code == 200


def test_admin_registers_employee_on_their_behalf(flask_client, db, admin):
    employee = register_employee(flask_client, admin)
    assert employee["id"] == "EMP-1023"
    assert employee["registered_by"] == "admin"
    assert employee["pc_ip"] == EMP_IP
    # Same IP cannot be given to a second employee.
    r = call(flask_client, "POST", "/api/0/workforce/employees", headers=admin,
             json={"id": "EMP-2", "name": "Other", "pc_ip": EMP_IP})
    assert r.status_code == 409
    audit = call(flask_client, "GET", "/api/0/workforce/audit", headers=admin).json
    assert any(a["action"] == "employee_registered" and a["actor"] == "admin" for a in audit)


def test_registrar_can_register_but_not_manage_admins(flask_client, db, admin):
    r = call(flask_client, "POST", "/api/0/workforce/admins", headers=admin,
             json={"name": "HR Sita", "username": "sita", "password": "a-strong-password",
                   "role": "registrar"})
    assert r.status_code == 201
    token = call(flask_client, "POST", "/api/0/auth/login",
                 json={"username": "sita", "password": "a-strong-password"}).json["token"]
    hr = {"X-AW-Session": token}
    employee = register_employee(flask_client, hr, code="EMP-7", ip="192.168.1.50")
    assert employee["registered_by"] == "sita"
    assert call(flask_client, "GET", "/api/0/workforce/admins", headers=hr).status_code == 403


def test_unregistered_pc_is_rejected_and_alerted(flask_client, db, admin):
    r = register_pc(flask_client, ip="192.168.1.99")
    assert r.status_code == 403
    alerts = call(flask_client, "GET", "/api/0/workforce/alerts", headers=admin).json
    assert alerts[0]["kind"] == "unregistered_pc"


def test_pc_registers_by_ip_and_writes_only_own_buckets(flask_client, db, admin):
    register_employee(flask_client, admin)
    r = register_pc(flask_client)
    assert r.status_code == 200, r.json
    assert r.json["status"] == "active"
    assert r.json["employee"]["id"] == "EMP-1023"
    client_id, device = r.json["client_id"], {"Authorization": f"Bearer {r.json['token']}"}

    own = f"aw-watcher-meeting_{client_id}"
    r = call(flask_client, "POST", f"/api/0/buckets/{own}", ip=EMP_IP, headers=device,
             json={"client": "aw-watcher-meeting", "hostname": client_id, "type": "meeting"})
    assert r.status_code in (200, 304)
    now = datetime.now(timezone.utc)
    r = call(flask_client, "POST", f"/api/0/buckets/{own}/heartbeat?pulsetime=6", ip=EMP_IP,
             headers=device, json={"timestamp": now.isoformat(), "duration": 0,
                                   "data": {"in_meeting": True, "app": "zoom"}})
    assert r.status_code == 200

    # Cannot write to someone else's bucket, or read anything.
    other = "aw-watcher-meeting_someoneelse"
    r = call(flask_client, "POST", f"/api/0/buckets/{other}", ip=EMP_IP, headers=device,
             json={"client": "x", "hostname": "x", "type": "meeting"})
    assert r.status_code == 403
    assert call(flask_client, "GET", "/api/0/buckets/", ip=EMP_IP,
                headers=device).status_code == 403

    live = call(flask_client, "GET", "/api/0/workforce/live", headers=admin).json
    row = live["employees"][0]
    assert row["online"] is True
    assert row["meeting"]["app"] == "zoom"
    assert row["device"]["hostname"] == "SALES-PC-07"


def test_data_from_wrong_ip_raises_alert(flask_client, db, admin):
    register_employee(flask_client, admin)
    r = register_pc(flask_client)
    client_id, device = r.json["client_id"], {"Authorization": f"Bearer {r.json['token']}"}
    r = call(flask_client, "POST", f"/api/0/buckets/aw-watcher-afk_{client_id}",
             ip="10.8.0.4", headers=device,
             json={"client": "aw-watcher-afk", "hostname": client_id, "type": "afkstatus"})
    assert r.status_code in (200, 304)
    alerts = call(flask_client, "GET", "/api/0/workforce/alerts", headers=admin).json
    assert any(a["kind"] == "ip_mismatch" and a["details"]["seen_ip"] == "10.8.0.4"
               for a in alerts)


def test_reported_ip_match_needs_approval(flask_client, db, admin):
    register_employee(flask_client, admin)
    r = call(flask_client, "POST", "/api/0/agent/register", ip="10.8.0.4", json={
        "machine_guid": str(uuid.uuid4()), "hostname": "SALES-PC-07",
        "local_ips": [EMP_IP]})
    assert r.json["status"] == "pending"
    client_id, device = r.json["client_id"], {"Authorization": f"Bearer {r.json['token']}"}
    bucket = f"/api/0/buckets/aw-watcher-afk_{client_id}"
    body = {"client": "aw-watcher-afk", "hostname": client_id, "type": "afkstatus"}
    assert call(flask_client, "POST", bucket, ip="10.8.0.4", headers=device,
                json=body).status_code == 403
    call(flask_client, "POST", f"/api/0/workforce/devices/{client_id}/approve", headers=admin)
    assert call(flask_client, "POST", bucket, ip="10.8.0.4", headers=device,
                json=body).status_code in (200, 304)


def test_reregistering_same_pc_keeps_client_id_and_rotates_token(flask_client, db, admin):
    register_employee(flask_client, admin)
    first = register_pc(flask_client, guid="machine-guid-0001").json
    second = register_pc(flask_client, guid="machine-guid-0001").json
    assert first["client_id"] == second["client_id"]
    assert first["token"] != second["token"]
    r = call(flask_client, "POST", f"/api/0/buckets/aw-watcher-afk_{first['client_id']}",
             ip=EMP_IP, headers={"Authorization": f"Bearer {first['token']}"},
             json={"client": "aw-watcher-afk", "hostname": "x", "type": "afkstatus"})
    assert r.status_code == 401


def test_revoked_pc_is_blocked(flask_client, db, admin):
    register_employee(flask_client, admin)
    r = register_pc(flask_client).json
    call(flask_client, "POST", f"/api/0/workforce/devices/{r['client_id']}/revoke", headers=admin)
    resp = call(flask_client, "POST", f"/api/0/buckets/aw-watcher-afk_{r['client_id']}",
                ip=EMP_IP, headers={"Authorization": f"Bearer {r['token']}"},
                json={"client": "aw-watcher-afk", "hostname": "x", "type": "afkstatus"})
    assert resp.status_code == 403


def test_employee_report_meeting_time(flask_client, db, admin):
    register_employee(flask_client, admin)
    r = register_pc(flask_client).json
    client_id, device = r["client_id"], {"Authorization": f"Bearer {r['token']}"}
    start = datetime.now(timezone.utc).replace(microsecond=0) - timedelta(hours=2)
    for watcher, kind, events in (
        ("meeting", "meeting", [
            (0, 30, {"in_meeting": True, "app": "zoom"}),
            (30, 30, {"in_meeting": False, "app": None}),
            (60, 20, {"in_meeting": True, "app": "teams"}),
        ]),
        ("afk", "afkstatus", [
            (0, 20, {"status": "not-afk"}),
            (20, 10, {"status": "afk"}),
            (30, 50, {"status": "not-afk"}),
        ]),
    ):
        bucket = f"aw-watcher-{watcher}_{client_id}"
        call(flask_client, "POST", f"/api/0/buckets/{bucket}", ip=EMP_IP, headers=device,
             json={"client": f"aw-watcher-{watcher}", "hostname": client_id, "type": kind})
        payload = [{"timestamp": (start + timedelta(minutes=m)).isoformat(),
                    "duration": d * 60, "data": data} for m, d, data in events]
        r = call(flask_client, "POST", f"/api/0/buckets/{bucket}/events", ip=EMP_IP,
                 headers=device, json=payload)
        assert r.status_code == 200, r.json

    report = call(flask_client, "GET", "/api/0/workforce/employees/emp-1023/report",
                  headers=admin, query_string={
                      "start": start.isoformat(),
                      "end": (start + timedelta(hours=2)).isoformat()}).json
    apps = {a["app"]: a for a in report["meetings"]["apps"]}
    assert apps["zoom"]["total_seconds"] == 30 * 60
    assert apps["zoom"]["active_seconds"] == 20 * 60
    assert apps["zoom"]["idle_seconds"] == 10 * 60
    assert apps["teams"]["total_seconds"] == 20 * 60
    assert report["activity"]["active_seconds"] == 70 * 60

    team = call(flask_client, "GET", "/api/0/workforce/report", headers=admin,
                query_string={"start": start.isoformat(),
                              "end": (start + timedelta(hours=2)).isoformat()}).json
    assert team["employees"][0]["meeting_seconds"] == 50 * 60
