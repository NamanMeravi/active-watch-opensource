"""Remote-control rules: probe output -> event data. No OS calls here.

Probe output:
  {"rdp": {"remote_session": bool, "protocol": int, "state": int,
           "client_name": str|None, "client_ip": str|None} | None,
   "tools": [{"tool": "teamviewer", "connections": 3, "window": false}],
   "input": {"injected": int, "total": int} | None}

Rule (spec): remote = true when RDP is detected (confidence "exact"), or a known
tool has an active session (confidence "likely", raised to "confirmed" when
more than 20% of input events in the window are injected).
"""

from typing import Any, Dict, Optional

WTS_PROTOCOL_RDP = 2
WTS_ACTIVE = 0

IDLE = {"remote": False, "type": None, "tool": None, "client_name": None,
        "client_ip": None, "confidence": None, "injected_ratio": None}


def injected_ratio(inp: Optional[Dict[str, int]], min_events: int) -> Optional[float]:
    if not inp or inp.get("total", 0) < max(min_events, 1):
        return None
    # One decimal: keeps identical heartbeats mergeable into one event.
    return round(inp["injected"] / inp["total"], 1)


def tool_active(tool: Dict[str, Any], profile: Dict[str, Any]) -> bool:
    if profile.get("active_when_running"):
        return True
    if tool.get("window"):
        return True
    return tool.get("connections", 0) > int(profile.get("idle_connections", 1))


def decide(probe: Dict[str, Any], config: Dict[str, Any]) -> Dict[str, Any]:
    rdp = probe.get("rdp") or {}
    if (rdp.get("remote_session") and rdp.get("protocol") == WTS_PROTOCOL_RDP
            and rdp.get("state") == WTS_ACTIVE):
        return {**IDLE, "remote": True, "type": "rdp",
                "client_name": rdp.get("client_name") or None,
                "client_ip": rdp.get("client_ip") or None, "confidence": "exact"}

    profiles = config.get("tools", {})
    for tool in probe.get("tools", []):
        profile = profiles.get(tool.get("tool"), {})
        if not tool_active(tool, profile):
            continue
        ratio = injected_ratio(probe.get("input"), int(config.get("injected_min_events", 20)))
        threshold = float(config.get("injected_threshold", 0.2))
        confirmed = ratio is not None and ratio > threshold
        return {**IDLE, "remote": True, "type": "tool", "tool": tool["tool"],
                "confidence": "confirmed" if confirmed else "likely",
                "injected_ratio": ratio}
    return dict(IDLE)


class RemoteRules:
    def __init__(self, config: Dict[str, Any]):
        self.config = config

    def __call__(self, probe: Dict[str, Any]) -> Dict[str, Any]:
        return decide(probe, self.config)
