"""Default configuration. Edit the copy in
%LOCALAPPDATA%\\activitywatch\\activitywatch\\aw-watcher-meeting\\aw-watcher-meeting.toml
to add apps or adjust detection without a new release.

Per-app profile keys:
  platform        "desktop" or "browser"
  processes       exe names (wildcards allowed); child processes count too
  window_classes  meeting window classes (desktop apps). The home/main window
                  must NOT be listed (e.g. Zoom's ZPPTMainFrmWndClassEx)
  window_titles   regexes matched against window titles of the app's own
                  windows (browsers: the active tab). Titles are only matched,
                  never stored or recorded.
  udp_ports       remote media port ranges, used when Windows reports a remote
                  address for the socket
  min_udp_sockets UDP sockets the app must hold to count as "media flowing"
                  (0 = off). Windows does not report remote addresses for most
                  UDP sockets, so this is the practical media signal.
  mic_confirms    an active microphone capture alone confirms a call (for apps
                  that capture the mic only during calls, like Teams)
"""

DEFAULT_CONFIG = r"""
[aw-watcher-meeting]
poll_time = 5.0
# A state change is reported only after this many consecutive polls agree
# (about 10 s), so notification sounds do not create meetings.
debounce_polls = 2

[aw-watcher-meeting.apps.zoom]
platform = "desktop"
processes = ["Zoom.exe", "CptHost.exe", "zWebview2Agent.exe"]
window_classes = ["ZPContentViewWndClass", "ConfMultiTabContentWndClass"]
window_titles = []
udp_ports = ["8801-8810"]
min_udp_sockets = 3
mic_confirms = false

[aw-watcher-meeting.apps.teams]
platform = "desktop"
processes = ["ms-teams.exe", "Teams.exe", "msteams.exe"]
window_classes = []
window_titles = []
udp_ports = ["3478-3481", "50000-50059"]
min_udp_sockets = 3
mic_confirms = true

[aw-watcher-meeting.apps.webex]
platform = "desktop"
processes = ["CiscoCollabHost.exe", "webexmta.exe", "atmgr.exe", "CiscoWebexStart.exe"]
window_classes = []
window_titles = []
udp_ports = ["9000"]
min_udp_sockets = 3
mic_confirms = true

[aw-watcher-meeting.apps.meet]
platform = "browser"
processes = ["chrome.exe", "msedge.exe", "firefox.exe", "brave.exe", "opera.exe"]
# Active call tab: "Meet - abc-defg-hij". The bare landing page does not count.
window_titles = ['^Meet\s*[-–—]\s*[a-z]{3}-[a-z]{4}-[a-z]{3}\b']

[aw-watcher-meeting.apps.zoom-web]
platform = "browser"
processes = ["chrome.exe", "msedge.exe", "firefox.exe", "brave.exe", "opera.exe"]
window_titles = ['^Zoom Meeting\b', '^Zoom Webinar\b']

[aw-watcher-meeting.apps.teams-web]
platform = "browser"
processes = ["chrome.exe", "msedge.exe", "firefox.exe", "brave.exe", "opera.exe"]
window_titles = ['^(Meeting|Call) .*\|\s*Microsoft Teams', 'Meet now.*\|\s*Microsoft Teams']
"""


def load_config():
    from awcommon.watcher import load_toml_config

    return load_toml_config("aw-watcher-meeting", DEFAULT_CONFIG)["aw-watcher-meeting"]
