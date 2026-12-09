from datetime import datetime, timedelta, timezone

from aw_server.workforce import metrics

T0 = datetime(2026, 12, 9, 9, 0, tzinfo=timezone.utc)


def ev(minute: float, minutes: float, **data):
    return {
        "timestamp": (T0 + timedelta(minutes=minute)).isoformat(),
        "duration": minutes * 60,
        "data": data,
    }


DAY = (T0 - timedelta(hours=9), T0 + timedelta(hours=15))


def test_meeting_time_per_app_with_active_and_idle_split():
    meetings = [
        ev(0, 1, in_meeting=False, app=None),
        ev(1, 47.5, in_meeting=True, app="zoom", platform="desktop"),
        ev(48.5, 41.5, in_meeting=False, app=None),
        ev(90, 30, in_meeting=True, app="teams", platform="desktop"),
    ]
    afk = [
        ev(0, 40, status="not-afk"),
        ev(40, 8.5, status="afk"),  # idle for the last 8.5 min of the Zoom call
        ev(48.5, 71.5, status="not-afk"),
    ]
    report = metrics.meeting_report(meetings, afk, *DAY)

    by_app = {a["app"]: a for a in report["apps"]}
    assert by_app["zoom"]["total_seconds"] == 47.5 * 60
    assert by_app["zoom"]["active_seconds"] == 39 * 60
    assert by_app["zoom"]["idle_seconds"] == 8.5 * 60
    assert by_app["zoom"]["meetings"] == 1
    assert by_app["teams"]["total_seconds"] == 30 * 60
    assert by_app["teams"]["active_seconds"] == 30 * 60
    assert report["total_seconds"] == 77.5 * 60
    assert report["meetings"] == 2
    # Apps are ordered by time spent.
    assert [a["app"] for a in report["apps"]] == ["zoom", "teams"]


def test_short_dropout_is_one_meeting_but_gap_is_not_counted():
    meetings = [
        ev(0, 10, in_meeting=True, app="zoom"),
        ev(11, 10, in_meeting=True, app="zoom"),  # 1 min gap: same meeting
        ev(40, 5, in_meeting=True, app="zoom"),  # 19 min gap: new meeting
    ]
    report = metrics.meeting_report(meetings, [], *DAY)
    zoom = report["apps"][0]
    assert zoom["meetings"] == 2
    assert zoom["total_seconds"] == 25 * 60
    assert zoom["active_seconds"] == 0


def test_meeting_crossing_report_boundary_is_clipped():
    meetings = [ev(-30, 60, in_meeting=True, app="teams")]
    report = metrics.meeting_report(meetings, [], T0, T0 + timedelta(hours=1))
    assert report["total_seconds"] == 30 * 60


def test_remote_control_time_per_tool_and_sessions():
    remote = [
        ev(0, 20, remote=True, type="rdp", tool=None, client_name="LAPTOP-XYZ",
           client_ip="10.0.0.5", confidence="exact"),
        ev(20, 10, remote=False, type=None),
        ev(30, 5, remote=True, type="tool", tool="anydesk", client_name=None,
           client_ip=None, confidence="likely"),
    ]
    report = metrics.remote_report(remote, *DAY)
    assert report["total_seconds"] == 25 * 60
    assert report["tools"]["rdp"]["total_seconds"] == 20 * 60
    assert report["tools"]["anydesk"]["sessions"] == 1
    assert report["sessions"][0]["client_ip"] == "10.0.0.5"


def test_activity_and_vpn_reports():
    afk = [ev(0, 30, status="not-afk"), ev(30, 10, status="afk")]
    vpn = [ev(0, 20, vpn=True, approved=True), ev(20, 10, vpn=True, approved=False)]
    assert metrics.activity_report(afk, *DAY) == {
        "active_seconds": 1800.0,
        "afk_seconds": 600.0,
    }
    assert metrics.vpn_report(vpn, *DAY) == {
        "total_seconds": 1800.0,
        "approved_seconds": 1200.0,
        "other_seconds": 600.0,
    }


def test_live_status_in_meeting_and_remote():
    now = T0 + timedelta(minutes=30)
    latest = {
        "afk": [ev(0, 29.9, status="not-afk")],
        "meeting": [ev(5, 24.95, in_meeting=True, app="zoom", platform="desktop")],
        "remote": [ev(10, 19.95, remote=True, type="tool", tool="teamviewer",
                      confidence="confirmed")],
        "vpn": [ev(0, 29.9, vpn=False)],
    }
    status = metrics.live_status(latest, now)
    assert status["online"] is True
    assert status["activity"] == "active"
    assert status["meeting"]["app"] == "zoom"
    assert status["meeting"]["seconds"] == 25 * 60
    assert status["remote"]["tool"] == "teamviewer"
    assert status["vpn"] is None


def test_live_status_offline_when_watchers_stopped():
    now = T0 + timedelta(minutes=30)
    latest = {"afk": [ev(0, 10, status="not-afk")]}
    status = metrics.live_status(latest, now)
    assert status["online"] is False
    assert status["activity"] == "offline"
    assert status["meeting"] is None


def test_finished_meeting_is_not_live():
    now = T0 + timedelta(minutes=30)
    latest = {
        "afk": [ev(0, 29.9, status="not-afk")],
        "meeting": [ev(0, 10, in_meeting=True, app="zoom")],  # ended 20 min ago
    }
    assert metrics.live_status(latest, now)["meeting"] is None


def test_ping_requires_a_reply(monkeypatch):
    from aw_server.workforce import reachability

    class Out:
        def __init__(self, code, text):
            self.returncode, self.stdout = code, text

    monkeypatch.setattr(reachability.subprocess, "run",
                        lambda *a, **k: Out(0, "Reply from 10.0.0.9: Destination host unreachable."))
    assert reachability.ping("10.0.0.9") is False
    monkeypatch.setattr(reachability.subprocess, "run",
                        lambda *a, **k: Out(0, "Reply from 10.0.0.9: bytes=32 time<1ms TTL=128"))
    assert reachability.ping("10.0.0.9") is True


def test_active_user_reading_without_input_is_still_active():
    # aw-watcher-afk: the not-afk event ends at the last input (2.5 min ago),
    # while the other watchers keep the device online.
    now = T0 + timedelta(minutes=30)
    latest = {
        "afk": [ev(0, 27.5, status="not-afk")],
        "vpn": [ev(0, 29.95, vpn=False)],
    }
    status = metrics.live_status(latest, now)
    assert status["online"] is True
    assert status["activity"] == "active"


def test_remote_sessions_merge_short_gaps_and_keep_highest_confidence():
    def remote(start, minutes, **data):
        return ev(start, minutes, remote=True, type="tool", tool="anydesk",
                  client_name=None, client_ip=None, **data)

    events = [
        remote(0, 5, confidence="likely"),
        remote(5.2, 3, confidence="confirmed"),  # 12 s gap: same session
        remote(30, 4, confidence="likely"),       # 22 min later: new session
    ]
    report = metrics.remote_report(events, T0, T0 + timedelta(hours=1))
    assert [s["confidence"] for s in report["sessions"]] == ["confirmed", "likely"]
    assert report["sessions"][0]["seconds"] == 8 * 60
    assert report["total_seconds"] == 12 * 60
