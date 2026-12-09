# aw-watcher-rdp

Reports active inbound Windows Remote Desktop sessions and outbound `mstsc.exe`
connections to ActivityWatch. Events contain session counts and status only; they
do not include usernames, client names, or remote addresses.

From this directory, install and start it with:

```powershell
python -m pip install -e .
python -m aw_watcher_rdp --host 127.0.0.1 --port 5666
```

The host and port can be changed to match the ActivityWatch server. Polling
defaults to every five seconds.

Session detection is Windows-only. On other platforms the watcher reports an
unknown status rather than claiming that there are no sessions.
