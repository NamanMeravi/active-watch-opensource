"""Meeting decision rules: probe output -> event data. No OS calls here.

Probe output (one poll):
  {"capture": [{"pid": 1, "apps": ["zoom"]}],      active mic sessions
   "render":  [{"pid": 1, "apps": ["zoom"]}],      active speaker sessions
   "windows": [{"pid": 1, "apps": ["zoom"]}],      meeting windows present
   "tabs":    [{"pid": 2, "apps": ["meet"]}],      browser meeting tab active
   "media":   [{"pid": 1, "apps": ["zoom"]}]}      real-time media sockets

Rules (spec):
  desktop:  in_meeting = (mic or speaker) and (window or media)
            (+ mic alone for apps with mic_confirms)
  browser:  in_meeting = tab and (mic or speaker) for that browser; once in a
            browser meeting, the mic session keeps it alive while the user
            looks at another tab
  several apps: prefer the one with an active mic, else config order
  debounce: switch state only after `debounce_polls` polls agree
"""

from typing import Any, Dict, List, Optional

IDLE = {"in_meeting": False, "app": None, "platform": None,
        "mic": False, "speaker": False, "window": False, "media": False}


def _has(probe: Dict[str, Any], kind: str, app: str) -> bool:
    return any(app in item.get("apps", []) for item in probe.get(kind, []))


def signals(probe: Dict[str, Any], app: str) -> Dict[str, bool]:
    return {key: _has(probe, kind, app) for key, kind in (
        ("mic", "capture"), ("speaker", "render"), ("window", "windows"),
        ("media", "media"), ("tab", "tabs"))}


def candidates(probe: Dict[str, Any], apps: Dict[str, Dict], current: Optional[str]) -> List[Dict]:
    found = []
    for app, profile in apps.items():
        s = signals(probe, app)
        audio = s["mic"] or s["speaker"]
        if profile.get("platform") == "browser":
            live = audio and (s["tab"] or (current == app and s["mic"]))
            confirm = s["tab"]
        else:
            live = audio and (s["window"] or s["media"]
                              or (bool(profile.get("mic_confirms")) and s["mic"]))
            confirm = s["window"]
        if live:
            found.append({
                "in_meeting": True,
                "app": app,
                "platform": profile.get("platform", "desktop"),
                "mic": s["mic"],
                "speaker": s["speaker"],
                "window": confirm,
                "media": s["media"],
            })
    return found


def decide(probe: Dict[str, Any], apps: Dict[str, Dict], current: Optional[str]) -> Dict:
    """Undebounced state for one poll."""
    found = candidates(probe, apps, current)
    if not found:
        return dict(IDLE)
    with_mic = [c for c in found if c["mic"]]
    # Stay on the current app when it is still live, so two parallel apps
    # do not flip-flop.
    for c in with_mic or found:
        if c["app"] == current:
            return c
    return (with_mic or found)[0]


class MeetingRules:
    """Stateful wrapper adding the debounce."""

    def __init__(self, config: Dict[str, Any]):
        self.apps: Dict[str, Dict] = dict(config.get("apps", {}))
        self.debounce = max(int(config.get("debounce_polls", 2)), 1)
        self.reported: Dict[str, Any] = dict(IDLE)
        self._pending_key = None
        self._pending_count = 0

    def __call__(self, probe: Dict[str, Any]) -> Dict[str, Any]:
        observed = decide(probe, self.apps, self.reported["app"])
        key = (observed["in_meeting"], observed["app"])
        if key == (self.reported["in_meeting"], self.reported["app"]):
            self._pending_key, self._pending_count = None, 0
            self.reported = observed  # same meeting state; refresh signals
            return dict(self.reported)
        if key == self._pending_key:
            self._pending_count += 1
        else:
            self._pending_key, self._pending_count = key, 1
        if self._pending_count >= self.debounce:
            self.reported = observed
            self._pending_key, self._pending_count = None, 0
        return dict(self.reported)
