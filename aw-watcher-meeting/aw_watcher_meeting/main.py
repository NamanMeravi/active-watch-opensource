import logging

from awcommon.watcher import RateLimitedLog, Watcher, parse_args, setup_logging

from .config import load_config
from .rules import MeetingRules

NAME = "aw-watcher-meeting"


def main() -> None:
    config = load_config()
    args = parse_args("Detect time in meetings (Zoom, Teams, Webex, Meet).",
                      float(config.get("poll_time", 5.0)))
    setup_logging(NAME, args)
    from .probes import MeetingProbe

    probe = MeetingProbe(config, RateLimitedLog(logging.getLogger(NAME)))
    Watcher(NAME, "meeting", probe, MeetingRules(config), args).run()


if __name__ == "__main__":
    main()
