import logging

from awcommon.watcher import RateLimitedLog, Watcher, parse_args, setup_logging

from .config import load_config
from .rules import VPNRules

NAME = "aw-watcher-vpn"


def main() -> None:
    config = load_config()
    args = parse_args("Detect VPN connections (product, full/split tunnel).",
                      float(config.get("poll_time", 10.0)))
    setup_logging(NAME, args)
    from .probes import VPNProbe

    probe = VPNProbe(config, RateLimitedLog(logging.getLogger(NAME)))
    Watcher(NAME, "vpn", probe, VPNRules(config), args).run()


if __name__ == "__main__":
    main()
