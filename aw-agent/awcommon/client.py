"""ActivityWatch client factory shared by all watchers.

``make_client()`` is a drop-in replacement for ``ActivityWatchClient(...)``.
When this PC is registered with a central server (agent.toml exists), the
client is pointed at that server, authenticates with the device token and
uses the PC's client ID as its hostname. Watchers name their buckets
``f"{client.client_name}_{client.client_hostname}"``, so every bucket becomes
``aw-watcher-<name>_<client_id>`` - unique per employee PC.

Without agent.toml the plain local client is returned unchanged, so the
watchers still work with a local aw-server.
"""

import logging
import os
from typing import Optional

from aw_client import ActivityWatchClient

from . import agent_config

logger = logging.getLogger(__name__)


class AWClientTooOld(RuntimeError):
    pass


def apply_agent(client: ActivityWatchClient, config: agent_config.AgentConfig) -> None:
    if not hasattr(client, "server_api_key"):
        # The PyPI aw-client 0.5.15 sends no Authorization header, so the
        # central server would reject every heartbeat.
        raise AWClientTooOld(
            "This aw-client cannot send the device token. Install the aw-client "
            "from this repository (pip install -e aw-client)."
        )
    client.server_address = config.server.rstrip("/")
    client.server_api_key = config.token
    client.client_hostname = config.client_id
    # Remote server: honour system proxy settings like aw-client does.
    client._proxies = None


def make_client(
    client_name: str,
    host: Optional[str] = None,
    port: Optional[int] = None,
    testing: bool = False,
) -> ActivityWatchClient:
    client = ActivityWatchClient(client_name, host=host, port=port, testing=testing)
    if os.environ.get("AW_AGENT_DISABLE"):
        return client
    try:
        config = agent_config.load()
    except Exception:
        logger.exception("Could not read agent.toml; reporting to the local server")
        return client
    if config is None or not config.registered:
        return client
    apply_agent(client, config)
    logger.info(
        "Reporting to central server %s as client %s (employee %s)",
        client.server_address,
        config.client_id,
        config.employee_id or "?",
    )
    return client
