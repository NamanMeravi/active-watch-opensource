import logging

from awcommon.watcher import RateLimitedLog, Watcher, parse_args, setup_logging

from .config import load_config
from .rules import RemoteRules

NAME = "aw-watcher-rdp"


def main() -> None:
    config = load_config()
    args = parse_args("Detect remote control of this PC (RDP and remote-support tools).",
                      float(config.get("poll_time", 5.0)))
    setup_logging(NAME, args)
    from .injected import InjectedInputCounter
    from .probes import RemoteProbe

    counter = None
    if config.get("injected_input", True):
        counter = InjectedInputCounter(int(config.get("injected_window_seconds", 30)))
        counter.start()
    probe = RemoteProbe(config, RateLimitedLog(logging.getLogger(NAME)), counter)
    try:
        Watcher(NAME, "remote", probe, RemoteRules(config), args).run()
    finally:
        if counter:
            counter.stop()


if __name__ == "__main__":
    main()
