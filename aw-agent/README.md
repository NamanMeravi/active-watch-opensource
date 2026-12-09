# aw-agent

Runs on each employee's Windows PC. It registers the PC with the central
aw-server and starts the watchers (afk, input, meeting, rdp, vpn), which then
report to the server under this PC's client ID.

Before installing, an admin must add the employee in the dashboard with this
PC's (fixed) IP address. No employee login is needed: the server recognises
the PC by its IP.

```powershell
# from the activitywatch folder, one environment for the agent + watchers
py -3.12 -m venv .venv-agent
.venv-agent\Scripts\python -m pip install -e aw-core -e aw-client -e aw-agent `
    -e aw-watcher-afk -e aw-watcher-meeting -e aw-watcher-rdp -e aw-watcher-vpn
.venv-agent\Scripts\python -m pip install --no-deps -e aw-watcher-input

aw-agent run --server http://192.168.1.10:5600   # register + run all watchers
aw-agent status                                  # show this PC's registration
```

The repository's `aw-client` is required: the PyPI release cannot send the
device token.

`agent.toml` (in `%LOCALAPPDATA%\activitywatch\activitywatch\aw-agent\`) holds
the server URL, client ID, employee ID and the device token. Each watcher
calls `awcommon.make_client()`, which points it at the server and names its
bucket `aw-watcher-<name>_<client_id>`. Without `agent.toml` (or with
`AW_AGENT_DISABLE=1`) the watchers report to a local aw-server as before.

If the PC reaches the server from an IP other than the registered one, the
server raises an alert; if only the IP the agent reports matches, the PC
waits for admin approval and its data stays queued until then.

## Packaging and installing on employee PCs

`scripts\build-agent.ps1` builds `dist\aw-agent\aw-agent.exe` with PyInstaller
(install it into `.venv-agent` first; it is not a default dependency). The exe
contains the agent and all five watchers: the agent starts each watcher as
`aw-agent.exe watcher <module>`. Watchers run inside a Windows job object, so
they stop when the agent stops, even if it is killed.

`scripts\install-agent.ps1 -Server http://<hub>:5600` installs for the signed-in
user with no admin rights: it copies the build to
`%LOCALAPPDATA%\Programs\aw-agent`, registers the PC, adds a shortcut to the
user's Startup folder and starts the agent. `-Uninstall` removes all of it.
