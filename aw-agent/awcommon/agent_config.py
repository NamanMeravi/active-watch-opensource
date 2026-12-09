"""The agent's registration file (agent.toml).

Stored in the standard ActivityWatch config directory, e.g.
``%LOCALAPPDATA%\\activitywatch\\activitywatch\\aw-agent\\agent.toml``. It holds
the central server URL, this PC's client ID, its device token and the
employee it is bound to. The token is the only secret.
"""

import os
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import List, Optional

try:
    import tomllib
except ImportError:  # Python < 3.11
    import tomli as tomllib  # type: ignore

AGENT_NAME = "aw-agent"
DEFAULT_WATCHERS = [
    "aw_watcher_afk",
    "aw_watcher_input",
    "aw_watcher_meeting",
    "aw_watcher_rdp",
    "aw_watcher_vpn",
]


def config_dir() -> Path:
    override = os.environ.get("AW_AGENT_CONFIG_DIR")
    if override:
        return Path(override)
    from aw_core.dirs import get_config_dir

    return Path(get_config_dir(AGENT_NAME))


def config_path() -> Path:
    return config_dir() / "agent.toml"


@dataclass
class AgentConfig:
    server: str
    client_id: str = ""
    token: str = ""
    status: str = ""
    employee_id: str = ""
    employee_name: str = ""
    watchers: List[str] = field(default_factory=lambda: list(DEFAULT_WATCHERS))

    @property
    def registered(self) -> bool:
        return bool(self.client_id and self.token)


def _toml_value(value) -> str:
    if isinstance(value, list):
        return "[" + ", ".join(_toml_value(v) for v in value) + "]"
    text = str(value).replace("\\", "\\\\").replace('"', '\\"')
    return f'"{text}"'


def save(config: AgentConfig, path: Optional[Path] = None) -> Path:
    path = path or config_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = ["# Written by aw-agent. Keep this file private: it holds the device token.", ""]
    lines += [f"{k} = {_toml_value(v)}" for k, v in asdict(config).items()]
    tmp = path.with_suffix(".tmp")
    tmp.write_text("\n".join(lines) + "\n", encoding="utf-8")
    os.replace(tmp, path)
    return path


def load(path: Optional[Path] = None) -> Optional[AgentConfig]:
    path = path or config_path()
    if not path.is_file():
        return None
    data = tomllib.loads(path.read_text(encoding="utf-8"))
    known = {k: v for k, v in data.items() if k in AgentConfig.__dataclass_fields__}
    if not known.get("server"):
        return None
    return AgentConfig(**known)


def delete(path: Optional[Path] = None) -> bool:
    path = path or config_path()
    if path.is_file():
        path.unlink()
        return True
    return False
