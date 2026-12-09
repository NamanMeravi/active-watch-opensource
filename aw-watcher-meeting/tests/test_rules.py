"""Meeting rules against recorded probe output (spec acceptance scenarios)."""

import json
from pathlib import Path

import tomlkit

from aw_watcher_meeting.config import DEFAULT_CONFIG
from aw_watcher_meeting.rules import MeetingRules

FIXTURES = Path(__file__).parent / "fixtures"
CONFIG = tomlkit.parse(DEFAULT_CONFIG).unwrap()["aw-watcher-meeting"]


def fx(name):
    return json.loads((FIXTURES / f"{name}.json").read_text())


def run(*names):
    rules = MeetingRules(CONFIG)
    return [rules(fx(n)) for n in names]


def test_zoom_home_screen_is_never_a_meeting():
    out = run(*["zoom_home_idle"] * 5, *["zoom_home_notification"] * 5)
    assert all(e["in_meeting"] is False for e in out)


def test_zoom_call_needs_two_polls_then_stays_one_state():
    out = run("zoom_home_idle", "zoom_call_muted", "zoom_call_muted", "zoom_call_muted")
    assert [e["in_meeting"] for e in out] == [False, False, True, True]
    assert out[-1]["app"] == "zoom" and out[-1]["platform"] == "desktop"
    assert out[-1] == {"in_meeting": True, "app": "zoom", "platform": "desktop",
                       "mic": True, "speaker": True, "window": True, "media": True}


def test_minimised_zoom_call_still_counts_via_media():
    out = run("zoom_call_muted", "zoom_call_muted", "zoom_call_minimised_no_window")
    assert out[-1]["in_meeting"] is True and out[-1]["app"] == "zoom"


def test_short_notification_sound_does_not_create_a_meeting():
    # one poll of Teams capturing the mic, then nothing: debounce suppresses it
    out = run("zoom_home_idle", "teams_call", "zoom_home_idle", "zoom_home_idle")
    assert all(e["in_meeting"] is False for e in out)


def test_teams_desktop_call_and_leave_ends_within_two_polls():
    out = run("teams_call", "teams_call", "teams_call", "zoom_home_idle", "zoom_home_idle")
    assert [e["in_meeting"] for e in out] == [False, True, True, True, False]
    assert out[2]["app"] == "teams"


def test_google_meet_survives_switching_to_another_tab():
    out = run("meet_in_tab", "meet_in_tab", *["meet_other_tab"] * 12)
    assert all(e["in_meeting"] and e["app"] == "meet" for e in out[1:])
    assert out[-1]["platform"] == "browser"


def test_meet_other_tab_without_prior_meeting_does_not_count():
    out = run(*["meet_other_tab"] * 4)
    assert all(e["in_meeting"] is False for e in out)


def test_youtube_is_not_a_meeting():
    out = run(*["youtube"] * 6)
    assert all(e["in_meeting"] is False for e in out)


def test_app_with_active_mic_wins():
    out = run("zoom_and_teams_teams_mic", "zoom_and_teams_teams_mic")
    assert out[-1]["app"] == "teams"
