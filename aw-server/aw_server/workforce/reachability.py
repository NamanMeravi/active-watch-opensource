"""Is the employee's PC switched on? (ping of the registered PC IP)

Only PCs whose agent has gone silent are pinged, once a minute, so the
dashboard can tell "PC off" from "PC on but agent not running". Results live
in memory; nothing is stored.
"""

import logging
import platform
import subprocess
import threading
import time
from datetime import datetime, timezone
from typing import Dict, Optional, Tuple

logger = logging.getLogger(__name__)

INTERVAL = 60.0
AGENT_SILENT_ALERT_SECONDS = 300

_lock = threading.Lock()
_results: Dict[str, Tuple[bool, float]] = {}  # ip -> (reachable, checked monotonic)
_silent_since: Dict[str, float] = {}


def ping(ip: str, timeout_ms: int = 1000) -> bool:
    if platform.system() == "Windows":
        cmd = ["ping", "-n", "1", "-w", str(timeout_ms), ip]
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    else:
        cmd = ["ping", "-c", "1", "-W", str(max(timeout_ms // 1000, 1)), ip]
        flags = 0
    try:
        out = subprocess.run(cmd, capture_output=True, text=True, timeout=5,
                             creationflags=flags)
    except (OSError, subprocess.TimeoutExpired):
        return False
    # Windows ping exits 0 for "Destination host unreachable"; require a reply.
    return out.returncode == 0 and "ttl=" in out.stdout.lower()


def reachable(ip: Optional[str]) -> Optional[bool]:
    """Last ping result for ip (None if never checked or stale)."""
    if not ip:
        return None
    with _lock:
        result = _results.get(ip)
    if result is None or time.monotonic() - result[1] > 3 * INTERVAL:
        return None
    return result[0]


def _check_once(app) -> None:
    from . import metrics
    from .api import _device_buckets, _events
    from .db import get_db
    from .security import raise_alert

    with app.app_context():
        db = get_db()
        now = datetime.now(timezone.utc)
        devices = db["devices"].find({"status": "active"})
        for employee in db["employees"].find({"status": "active"}):
            ip = employee.get("pc_ip")
            mine = [d for d in devices if d.get("employee_id") == employee["_id"]]
            online = False
            for device in mine:
                latest = {w: _events(ids, limit=1)
                          for w, ids in _device_buckets(device["_id"]).items()}
                if metrics.live_status(latest, now)["online"]:
                    online = True
                    break
            if online or not ip:
                _silent_since.pop(employee["_id"], None)
                continue
            is_up = ping(ip)
            with _lock:
                _results[ip] = (is_up, time.monotonic())
            if not is_up:
                _silent_since.pop(employee["_id"], None)
                continue
            since = _silent_since.setdefault(employee["_id"], time.monotonic())
            if mine and time.monotonic() - since >= AGENT_SILENT_ALERT_SECONDS:
                raise_alert(
                    db, "agent_not_running",
                    f"{employee['_id']} {employee.get('name', '')}: PC {ip} is on but "
                    "the agent is not sending data",
                    key=f"{employee['_id']}:{now.date().isoformat()}",
                    employee_id=employee["_id"],
                )


def start(app) -> threading.Thread:
    def loop():
        while True:
            try:
                _check_once(app)
            except Exception:
                logger.exception("Reachability check failed")
            time.sleep(INTERVAL)

    thread = threading.Thread(target=loop, name="workforce-reachability", daemon=True)
    thread.start()
    return thread
