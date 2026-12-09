"""Shared run loop for the spec watchers (meeting, rdp/remote, vpn).

Each watcher is three layers:

* probe  - reads OS state and returns plain JSON-serialisable data
* rules  - pure function: (probe data, config, state) -> event data
* runner - this module: polls, records, prints or sends heartbeats

Command-line flags shared by all watchers:

  --dry-run          print events instead of sending them
  --record FILE      append raw probe output (JSON lines) for fixtures
  --poll-time SEC    seconds between polls
  --host/--port      local aw-server (ignored when agent.toml exists)
  --testing          use the testing profile
"""

import argparse
import json
import logging
import sys
import threading
import time
from datetime import datetime, timezone
from typing import Any, Callable, Dict, Optional

from aw_core.models import Event

from .client import make_client

logger = logging.getLogger(__name__)


class RateLimitedLog:
    """Log each probe failure at most once per interval, then keep going."""

    def __init__(self, log: logging.Logger, interval: float = 3600.0):
        self._log = log
        self._interval = interval
        self._last: Dict[str, float] = {}

    def failure(self, probe: str, exc: BaseException) -> None:
        now = time.monotonic()
        if now - self._last.get(probe, -self._interval) >= self._interval:
            self._last[probe] = now
            self._log.warning("Probe %s failed (repeats suppressed for 1h): %s", probe, exc)


def safe_probe(name: str, fn: Callable[[], Any], log: RateLimitedLog, default: Any) -> Any:
    try:
        return fn()
    except Exception as exc:  # noqa: BLE001 - one broken probe must not stop the watcher
        log.failure(name, exc)
        return default


def parse_args(description: str, default_poll: float) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument("--host")
    parser.add_argument("--port", type=int)
    parser.add_argument("--testing", action="store_true", help="use the testing profile")
    parser.add_argument("--verbose", action="store_true", help="enable debug logging")
    parser.add_argument("--poll-time", type=float, default=default_poll,
                        help=f"seconds between polls (default {default_poll})")
    parser.add_argument("--dry-run", action="store_true",
                        help="print events instead of sending them")
    parser.add_argument("--record", metavar="FILE",
                        help="append raw probe output to FILE (JSON lines)")
    args = parser.parse_args()
    if args.poll_time <= 0:
        parser.error("--poll-time must be greater than zero")
    return args


class Watcher:
    def __init__(
        self,
        name: str,
        event_type: str,
        probe: Callable[[], Dict[str, Any]],
        rule: Callable[[Dict[str, Any]], Dict[str, Any]],
        args: argparse.Namespace,
        client=None,
    ):
        self.name = name
        self.event_type = event_type
        self.probe = probe
        self.rule = rule
        self.poll_time = args.poll_time
        self.dry_run = args.dry_run
        self.record_path: Optional[str] = args.record
        self._stop = threading.Event()
        self._wake = threading.Event()
        self.client = None
        if not self.dry_run:
            self.client = client or make_client(
                name, host=args.host, port=args.port, testing=args.testing
            )
            self.bucket = f"{self.client.client_name}_{self.client.client_hostname}"
            self.client.create_bucket(self.bucket, event_type, queued=True)

    def stop(self) -> None:
        self._stop.set()
        self._wake.set()

    def wake(self) -> None:
        """Poll now instead of waiting for the next interval (OS callbacks)."""
        self._wake.set()

    def poll_once(self) -> Dict[str, Any]:
        raw = self.probe()
        now = datetime.now(timezone.utc)
        if self.record_path:
            with open(self.record_path, "a", encoding="utf-8") as f:
                f.write(json.dumps({"timestamp": now.isoformat(), "probe": raw}) + "\n")
        data = self.rule(raw)
        if self.dry_run:
            print(json.dumps({"timestamp": now.isoformat(), "data": data}), flush=True)
        else:
            self.client.heartbeat(
                self.bucket,
                Event(timestamp=now, duration=0, data=data),
                pulsetime=self.poll_time + 1.0,
                queued=True,
            )
        return data

    def _loop(self) -> None:
        while not self._stop.is_set():
            started = time.monotonic()
            try:
                self.poll_once()
            except Exception:
                logger.exception("%s: poll failed", self.name)
            remaining = max(self.poll_time - (time.monotonic() - started), 0.1)
            self._wake.wait(remaining)
            self._wake.clear()

    def run(self) -> None:
        logger.info("%s started (poll every %ss)", self.name, self.poll_time)
        try:
            if self.client is None:
                self._loop()
            else:
                with self.client:
                    self._loop()
        except KeyboardInterrupt:
            pass
        logger.info("%s stopped", self.name)


def setup_logging(name: str, args: argparse.Namespace) -> None:
    try:
        from aw_core.log import setup_logging as aw_setup

        aw_setup(name, testing=args.testing, verbose=args.verbose,
                 log_stderr=True, log_file=not args.dry_run)
    except Exception:  # pragma: no cover - aw_core logging unavailable
        logging.basicConfig(level=logging.DEBUG if args.verbose else logging.INFO,
                            stream=sys.stderr)


def load_toml_config(name: str, default: str) -> Dict[str, Any]:
    """Load ``<config dir>/<name>/<name>.toml``, writing the default if missing."""
    from aw_core.config import load_config_toml

    doc = load_config_toml(name, default)
    return json.loads(json.dumps(doc.unwrap() if hasattr(doc, "unwrap") else dict(doc)))
