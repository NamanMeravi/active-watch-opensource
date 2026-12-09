"""Default configuration. Edit the copy in
%LOCALAPPDATA%\\activitywatch\\activitywatch\\aw-watcher-rdp\\aw-watcher-rdp.toml
to add remote-control tools without a new release.

Per-tool keys:
  processes          exe names (wildcards allowed); child processes count too
  window_classes     classes of the tool's *session* window (verify per version)
  idle_connections   established TCP connections the tool keeps while idle
                     (to its broker); more than this means a live session
  active_when_running  the tool only runs during a session (e.g. Quick Assist)
"""

DEFAULT_CONFIG = r"""
[aw-watcher-rdp]
poll_time = 5.0
# Injected-input evidence: share of injected events over this window that
# raises a tool session from "likely" to "confirmed".
injected_window_seconds = 30
injected_threshold = 0.2
injected_min_events = 20
# Set to false if endpoint security objects to low-level input hooks.
injected_input = true

[aw-watcher-rdp.tools.teamviewer]
processes = ["TeamViewer.exe", "TeamViewer_Desktop.exe", "tv_w32.exe", "tv_x64.exe"]
window_classes = []
idle_connections = 1

[aw-watcher-rdp.tools.anydesk]
processes = ["AnyDesk.exe"]
window_classes = []
idle_connections = 1

[aw-watcher-rdp.tools.chrome-remote-desktop]
processes = ["remoting_host.exe", "remoting_desktop.exe"]
window_classes = []
idle_connections = 1

[aw-watcher-rdp.tools.quick-assist]
processes = ["QuickAssist.exe"]
window_classes = []
idle_connections = 0
active_when_running = true

[aw-watcher-rdp.tools.screenconnect]
processes = ["ScreenConnect.ClientService.exe", "ScreenConnect.WindowsClient.exe"]
window_classes = []
idle_connections = 1

[aw-watcher-rdp.tools.rustdesk]
processes = ["rustdesk.exe"]
window_classes = []
idle_connections = 1

[aw-watcher-rdp.tools.splashtop]
processes = ["Splashtop*", "SRServer.exe", "SRFeature.exe"]
window_classes = []
idle_connections = 1

[aw-watcher-rdp.tools.logmein]
processes = ["LogMeIn*", "LMIGuardianSvc.exe"]
window_classes = []
idle_connections = 1
"""


def load_config():
    from awcommon.watcher import load_toml_config

    return load_toml_config("aw-watcher-rdp", DEFAULT_CONFIG)["aw-watcher-rdp"]
