"""Remote-control rules against recorded probe output (spec scenarios)."""

import tomlkit

from aw_watcher_rdp.config import DEFAULT_CONFIG
from aw_watcher_rdp.probes import _client_ip
from aw_watcher_rdp.rules import RemoteRules

CONFIG = tomlkit.parse(DEFAULT_CONFIG).unwrap()["aw-watcher-rdp"]
rules = RemoteRules(CONFIG)
CONSOLE = {"remote_session": False, "protocol": 0, "state": 0,
           "client_name": None, "client_ip": None}


def test_console_session_without_tools_is_not_remote():
    assert rules({"rdp": CONSOLE, "tools": [], "input": None})["remote"] is False


def test_rdp_session_is_exact_with_client_name_and_ip():
    probe = {"rdp": {"remote_session": True, "protocol": 2, "state": 0,
                     "client_name": "LAPTOP-XYZ", "client_ip": "10.0.0.5"},
             "tools": [], "input": {"injected": 0, "total": 300}}
    assert rules(probe) == {"remote": True, "type": "rdp", "tool": None,
                            "client_name": "LAPTOP-XYZ", "client_ip": "10.0.0.5",
                            "confidence": "exact", "injected_ratio": None}


def test_disconnected_rdp_session_ends_the_event():
    probe = {"rdp": {"remote_session": True, "protocol": 2, "state": 4,
                     "client_name": "LAPTOP-XYZ", "client_ip": "10.0.0.5"},
             "tools": [], "input": None}
    assert rules(probe)["remote"] is False


def test_teamviewer_installed_and_idle_is_not_remote():
    probe = {"rdp": CONSOLE, "tools": [{"tool": "teamviewer", "connections": 1,
                                        "window": False}],
             "input": {"injected": 0, "total": 50}}
    assert rules(probe)["remote"] is False


def test_incoming_session_is_likely_then_confirmed_by_injected_input():
    session = {"tool": "anydesk", "connections": 3, "window": False}
    likely = rules({"rdp": CONSOLE, "tools": [session], "input": {"injected": 1, "total": 100}})
    assert likely["remote"] is True and likely["type"] == "tool"
    assert likely["tool"] == "anydesk" and likely["confidence"] == "likely"
    confirmed = rules({"rdp": CONSOLE, "tools": [session],
                       "input": {"injected": 86, "total": 100}})
    assert confirmed["confidence"] == "confirmed" and confirmed["injected_ratio"] == 0.9
    assert confirmed["client_name"] is None and confirmed["client_ip"] is None


def test_too_few_input_events_give_no_ratio():
    session = {"tool": "teamviewer", "connections": 2, "window": False}
    out = rules({"rdp": CONSOLE, "tools": [session], "input": {"injected": 3, "total": 3}})
    assert out["confidence"] == "likely" and out["injected_ratio"] is None


def test_quick_assist_running_is_a_session():
    out = rules({"rdp": CONSOLE, "tools": [{"tool": "quick-assist", "connections": 0,
                                            "window": False}], "input": None})
    assert out["remote"] is True and out["tool"] == "quick-assist"


def test_client_ip_parsing():
    import struct
    raw = struct.pack("<I", 2) + bytes([0, 0, 10, 0, 0, 5]) + bytes(14)
    assert _client_ip(raw) == "10.0.0.5"
