"""Windows probes for remote-control detection (read-only, no admin).

* RDP: GetSystemMetrics(SM_REMOTESESSION) + WTSQuerySessionInformation for
  the current session: protocol, connect state, client name and client IP.
  Client name/IP are recorded for RDP only (spec privacy rule).
* Tools: process snapshot matched against config, plus established TCP
  connections and session windows of those processes.
* Injected input: see injected.py.
"""

import ctypes
import socket
from ctypes import wintypes
from typing import Any, Dict, List, Optional

from awcommon import win
from awcommon.watcher import RateLimitedLog, safe_probe

SM_REMOTESESSION = 0x1000
WTS_CURRENT_SESSION = 0xFFFFFFFF
WTS_CONNECT_STATE = 8
WTS_CLIENT_NAME = 10
WTS_CLIENT_ADDRESS = 14
WTS_CLIENT_PROTOCOL_TYPE = 16
AF_INET, AF_INET6 = 2, 23


class _WTS_CLIENT_ADDRESS(ctypes.Structure):
    _fields_ = [("AddressFamily", wintypes.DWORD), ("Address", ctypes.c_ubyte * 20)]


def _wts_query(info_class: int) -> Optional[bytes]:
    wts = ctypes.WinDLL("wtsapi32", use_last_error=True)
    wts.WTSQuerySessionInformationW.argtypes = [
        wintypes.HANDLE, wintypes.DWORD, ctypes.c_int,
        ctypes.POINTER(ctypes.c_void_p), ctypes.POINTER(wintypes.DWORD)]
    wts.WTSQuerySessionInformationW.restype = wintypes.BOOL
    wts.WTSFreeMemory.argtypes = [ctypes.c_void_p]
    buffer, size = ctypes.c_void_p(), wintypes.DWORD()
    if not wts.WTSQuerySessionInformationW(None, WTS_CURRENT_SESSION, info_class,
                                           ctypes.byref(buffer), ctypes.byref(size)):
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        return ctypes.string_at(buffer, size.value) if buffer.value else None
    finally:
        wts.WTSFreeMemory(buffer)


def _client_ip(raw: Optional[bytes]) -> Optional[str]:
    if not raw or len(raw) < ctypes.sizeof(_WTS_CLIENT_ADDRESS):
        return None
    addr = _WTS_CLIENT_ADDRESS.from_buffer_copy(raw[: ctypes.sizeof(_WTS_CLIENT_ADDRESS)])
    data = bytes(addr.Address)
    if addr.AddressFamily == AF_INET:
        return socket.inet_ntop(socket.AF_INET, data[2:6])
    if addr.AddressFamily == AF_INET6:
        return socket.inet_ntop(socket.AF_INET6, data[:16])
    return None


def rdp_state() -> Dict[str, Any]:
    remote = bool(ctypes.windll.user32.GetSystemMetrics(SM_REMOTESESSION))
    protocol_raw = _wts_query(WTS_CLIENT_PROTOCOL_TYPE) or b"\0\0"
    state_raw = _wts_query(WTS_CONNECT_STATE) or b"\0\0\0\0"
    out = {
        "remote_session": remote,
        "protocol": int.from_bytes(protocol_raw[:2], "little"),
        "state": int.from_bytes(state_raw[:4], "little"),
        "client_name": None,
        "client_ip": None,
    }
    if out["protocol"] == 2:  # only RDP sessions have a meaningful client
        name = _wts_query(WTS_CLIENT_NAME)
        out["client_name"] = name.decode("utf-16-le").rstrip("\0") if name else None
        out["client_ip"] = _client_ip(_wts_query(WTS_CLIENT_ADDRESS))
    return out


class RemoteProbe:
    def __init__(self, config: Dict[str, Any], log: RateLimitedLog, counter=None):
        self.tools: Dict[str, Dict] = dict(config.get("tools", {}))
        self.patterns = {k: list(v.get("processes", [])) for k, v in self.tools.items()}
        self.classes = {k: set(v.get("window_classes", [])) for k, v in self.tools.items()}
        self.log = log
        self.counter = counter

    def _tools(self) -> List[Dict[str, Any]]:
        table = win.process_table()
        pids: Dict[str, set] = {}
        for pid in table:
            for tool in win.owner_keys(pid, table, self.patterns):
                pids.setdefault(tool, set()).add(pid)
        if not pids:
            return []

        import psutil

        connections = {tool: 0 for tool in pids}
        for conn in psutil.net_connections(kind="tcp"):
            if conn.status != psutil.CONN_ESTABLISHED or not conn.raddr:
                continue
            for tool, tool_pids in pids.items():
                if conn.pid in tool_pids:
                    connections[tool] += 1
        windows = {tool: False for tool in pids}
        if any(self.classes[t] for t in pids):
            for pid, cls, _ in win.top_level_windows():
                for tool, tool_pids in pids.items():
                    if pid in tool_pids and cls in self.classes[tool]:
                        windows[tool] = True
        return [{"tool": t, "connections": connections[t], "window": windows[t]}
                for t in self.tools if t in pids]

    def __call__(self) -> Dict[str, Any]:
        return {
            "rdp": safe_probe("rdp", rdp_state, self.log, None),
            "tools": safe_probe("tools", self._tools, self.log, []),
            "input": self.counter.snapshot() if self.counter else None,
        }
