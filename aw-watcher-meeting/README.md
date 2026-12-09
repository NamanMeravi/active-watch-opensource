# aw-watcher-meeting

Reports when the Microsoft Teams or Zoom desktop app is running on Windows.
It stores only the app names and status, never the window title, account name,
or meeting details. App presence does not indicate that a call is in progress.
Google Meet in a browser is not detected.

From this directory, install and run it with:

```powershell
python -m pip install -e .
python -m aw_watcher_meeting --host 127.0.0.1 --port 5666
```

Detection is Windows-only. Polling defaults to every five seconds.
