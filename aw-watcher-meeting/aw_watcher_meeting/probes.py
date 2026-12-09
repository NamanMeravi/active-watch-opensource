"""Windows probes for meeting detection. Read-only; nothing is recorded but
process IDs and the app keys they belong to.

* Core Audio: active capture (mic) and render (speaker) sessions on every
  active endpoint, not only the default device.
* EnumWindows: meeting window classes; for browsers and title-configured
  apps the window title is matched against regexes inside this module and
  only the matching app key leaves it.
* psutil: UDP/TCP sockets per process for the media signal.
"""

import re
from ctypes import HRESULT, POINTER, c_int, c_uint, c_void_p
from ctypes.wintypes import BOOL, DWORD, LPCWSTR, LPWSTR
from typing import Any, Dict, List, Tuple

from awcommon import win
from awcommon.watcher import RateLimitedLog, safe_probe

# --- Core Audio COM interfaces (mmdeviceapi.h / audiopolicy.h) -------------

import comtypes
from comtypes import COMMETHOD, GUID, IUnknown

E_RENDER, E_CAPTURE = 0, 1
DEVICE_STATE_ACTIVE = 0x1
AUDIO_SESSION_STATE_ACTIVE = 1


class IAudioSessionControl(IUnknown):
    _iid_ = GUID("{F4B1A599-7266-4319-A8CA-E70ACB11E8CD}")
    _methods_ = (
        COMMETHOD([], HRESULT, "GetState", (["out"], POINTER(c_int), "pRetVal")),
        COMMETHOD([], HRESULT, "GetDisplayName", (["out"], POINTER(LPWSTR), "pRetVal")),
        COMMETHOD([], HRESULT, "SetDisplayName", (["in"], LPCWSTR, "Value"),
                  (["in"], POINTER(GUID), "EventContext")),
        COMMETHOD([], HRESULT, "GetIconPath", (["out"], POINTER(LPWSTR), "pRetVal")),
        COMMETHOD([], HRESULT, "SetIconPath", (["in"], LPCWSTR, "Value"),
                  (["in"], POINTER(GUID), "EventContext")),
        COMMETHOD([], HRESULT, "GetGroupingParam", (["out"], POINTER(GUID), "pRetVal")),
        COMMETHOD([], HRESULT, "SetGroupingParam", (["in"], POINTER(GUID), "Override"),
                  (["in"], POINTER(GUID), "EventContext")),
        COMMETHOD([], HRESULT, "RegisterAudioSessionNotification",
                  (["in"], POINTER(IUnknown), "NewNotifications")),
        COMMETHOD([], HRESULT, "UnregisterAudioSessionNotification",
                  (["in"], POINTER(IUnknown), "NewNotifications")),
    )


class IAudioSessionControl2(IAudioSessionControl):
    _iid_ = GUID("{BFB7FF88-7239-4FC9-8FA2-07C950BE9C6D}")
    _methods_ = (
        COMMETHOD([], HRESULT, "GetSessionIdentifier", (["out"], POINTER(LPWSTR), "pRetVal")),
        COMMETHOD([], HRESULT, "GetSessionInstanceIdentifier",
                  (["out"], POINTER(LPWSTR), "pRetVal")),
        COMMETHOD([], HRESULT, "GetProcessId", (["out"], POINTER(DWORD), "pRetVal")),
        COMMETHOD([], HRESULT, "IsSystemSoundsSession"),
        COMMETHOD([], HRESULT, "SetDuckingPreference", (["in"], BOOL, "optOut")),
    )


class IAudioSessionEnumerator(IUnknown):
    _iid_ = GUID("{E2F5BB11-0570-40CA-ACDD-3AA01277DEE8}")
    _methods_ = (
        COMMETHOD([], HRESULT, "GetCount", (["out"], POINTER(c_int), "SessionCount")),
        COMMETHOD([], HRESULT, "GetSession", (["in"], c_int, "SessionCount"),
                  (["out"], POINTER(POINTER(IAudioSessionControl)), "Session")),
    )


class IAudioSessionManager(IUnknown):
    _iid_ = GUID("{BFA971F1-4D5E-40BB-935E-967039BFBEE4}")
    _methods_ = (
        COMMETHOD([], HRESULT, "GetAudioSessionControl",
                  (["in"], POINTER(GUID), "AudioSessionGuid"), (["in"], DWORD, "StreamFlags"),
                  (["out"], POINTER(POINTER(IAudioSessionControl)), "SessionControl")),
        COMMETHOD([], HRESULT, "GetSimpleAudioVolume",
                  (["in"], POINTER(GUID), "AudioSessionGuid"), (["in"], DWORD, "StreamFlags"),
                  (["out"], POINTER(POINTER(IUnknown)), "AudioVolume")),
    )


class IAudioSessionManager2(IAudioSessionManager):
    _iid_ = GUID("{77AA99A0-1BD6-484F-8BC7-2C654C9A9B6F}")
    _methods_ = (
        COMMETHOD([], HRESULT, "GetSessionEnumerator",
                  (["out"], POINTER(POINTER(IAudioSessionEnumerator)), "SessionEnum")),
        COMMETHOD([], HRESULT, "RegisterSessionNotification",
                  (["in"], POINTER(IUnknown), "SessionNotification")),
        COMMETHOD([], HRESULT, "UnregisterSessionNotification",
                  (["in"], POINTER(IUnknown), "SessionNotification")),
        COMMETHOD([], HRESULT, "RegisterDuckNotification", (["in"], LPCWSTR, "sessionID"),
                  (["in"], POINTER(IUnknown), "duckNotification")),
        COMMETHOD([], HRESULT, "UnregisterDuckNotification",
                  (["in"], POINTER(IUnknown), "duckNotification")),
    )


class IMMDevice(IUnknown):
    _iid_ = GUID("{D666063F-1587-4E43-81F1-B948E807363F}")
    _methods_ = (
        COMMETHOD([], HRESULT, "Activate", (["in"], POINTER(GUID), "iid"),
                  (["in"], DWORD, "dwClsCtx"), (["in"], c_void_p, "pActivationParams"),
                  (["out"], POINTER(POINTER(IUnknown)), "ppInterface")),
        COMMETHOD([], HRESULT, "OpenPropertyStore", (["in"], DWORD, "stgmAccess"),
                  (["out"], POINTER(POINTER(IUnknown)), "ppProperties")),
        COMMETHOD([], HRESULT, "GetId", (["out"], POINTER(LPWSTR), "ppstrId")),
        COMMETHOD([], HRESULT, "GetState", (["out"], POINTER(DWORD), "pdwState")),
    )


class IMMDeviceCollection(IUnknown):
    _iid_ = GUID("{0BD7A1BE-7A1A-44DB-8397-CC5392387B5E}")
    _methods_ = (
        COMMETHOD([], HRESULT, "GetCount", (["out"], POINTER(c_uint), "pcDevices")),
        COMMETHOD([], HRESULT, "Item", (["in"], c_uint, "nDevice"),
                  (["out"], POINTER(POINTER(IMMDevice)), "ppDevice")),
    )


class IMMDeviceEnumerator(IUnknown):
    _iid_ = GUID("{A95664D2-9614-4F35-A746-DE8DB63617E6}")
    _methods_ = (
        COMMETHOD([], HRESULT, "EnumAudioEndpoints", (["in"], c_int, "dataFlow"),
                  (["in"], DWORD, "dwStateMask"),
                  (["out"], POINTER(POINTER(IMMDeviceCollection)), "ppDevices")),
        COMMETHOD([], HRESULT, "GetDefaultAudioEndpoint", (["in"], c_int, "dataFlow"),
                  (["in"], c_int, "role"), (["out"], POINTER(POINTER(IMMDevice)), "ppDevice")),
        COMMETHOD([], HRESULT, "GetDevice", (["in"], LPCWSTR, "pwstrId"),
                  (["out"], POINTER(POINTER(IMMDevice)), "ppDevice")),
        COMMETHOD([], HRESULT, "RegisterEndpointNotificationCallback",
                  (["in"], POINTER(IUnknown), "pClient")),
        COMMETHOD([], HRESULT, "UnregisterEndpointNotificationCallback",
                  (["in"], POINTER(IUnknown), "pClient")),
    )


CLSID_MMDeviceEnumerator = GUID("{BCDE0395-E52F-467C-8E3D-C4579291692E}")


def active_audio_pids(flow: int) -> List[int]:
    """PIDs with an active audio session on any active endpoint of `flow`."""
    enumerator = comtypes.CoCreateInstance(
        CLSID_MMDeviceEnumerator, IMMDeviceEnumerator, comtypes.CLSCTX_INPROC_SERVER
    )
    devices = enumerator.EnumAudioEndpoints(flow, DEVICE_STATE_ACTIVE)
    pids = set()
    for i in range(devices.GetCount()):
        device = devices.Item(i)
        manager = device.Activate(
            IAudioSessionManager2._iid_, comtypes.CLSCTX_ALL, None
        ).QueryInterface(IAudioSessionManager2)
        sessions = manager.GetSessionEnumerator()
        for j in range(sessions.GetCount()):
            control = sessions.GetSession(j)
            if control.GetState() != AUDIO_SESSION_STATE_ACTIVE:
                continue
            pid = control.QueryInterface(IAudioSessionControl2).GetProcessId()
            if pid:
                pids.add(int(pid))
    return sorted(pids)


# --- probe ------------------------------------------------------------------


def _port_ranges(specs) -> List[Tuple[int, int]]:
    ranges = []
    for spec in specs or []:
        lo, _, hi = str(spec).partition("-")
        ranges.append((int(lo), int(hi or lo)))
    return ranges


class MeetingProbe:
    def __init__(self, config: Dict[str, Any], log: RateLimitedLog):
        self.apps: Dict[str, Dict] = dict(config.get("apps", {}))
        self.log = log
        self.processes = {k: list(v.get("processes", [])) for k, v in self.apps.items()}
        self.classes = {k: set(v.get("window_classes", [])) for k, v in self.apps.items()}
        self.titles = {k: [re.compile(p) for p in v.get("window_titles", [])]
                       for k, v in self.apps.items()}
        self.ports = {k: _port_ranges(v.get("udp_ports")) for k, v in self.apps.items()}
        self.min_udp = {k: int(v.get("min_udp_sockets", 0)) for k, v in self.apps.items()}

    def _observations(self, pids, table) -> List[Dict[str, Any]]:
        out = []
        for pid in pids:
            apps = win.owner_keys(pid, table, self.processes)
            if apps:
                out.append({"pid": pid, "apps": apps})
        return out

    def _windows(self, table):
        owners: Dict[int, List[str]] = {}

        def owner(pid):
            if pid not in owners:
                owners[pid] = win.owner_keys(pid, table, self.processes)
            return owners[pid]

        def want_title(pid):
            return any(self.titles[a] for a in owner(pid))

        windows, tabs = {}, {}
        for pid, cls, title in win.top_level_windows(want_title):
            apps = owner(pid)
            if not apps:
                continue
            for app in apps:
                if cls in self.classes[app]:
                    windows.setdefault(pid, set()).add(app)
                if title and any(p.search(title) for p in self.titles[app]):
                    kind = tabs if self.apps[app].get("platform") == "browser" else windows
                    kind.setdefault(pid, set()).add(app)
        as_list = lambda d: [{"pid": p, "apps": sorted(a)} for p, a in sorted(d.items())]
        return as_list(windows), as_list(tabs)

    def _media(self, table):
        import psutil

        udp_count: Dict[str, int] = {}
        hits: Dict[int, set] = {}
        for conn in psutil.net_connections(kind="inet"):
            if not conn.pid:
                continue
            apps = win.owner_keys(conn.pid, table, self.processes)
            if not apps:
                continue
            is_udp = conn.type == 2  # socket.SOCK_DGRAM
            for app in apps:
                if is_udp:
                    udp_count[app] = udp_count.get(app, 0) + 1
                if conn.raddr and any(lo <= conn.raddr.port <= hi for lo, hi in self.ports[app]):
                    hits.setdefault(conn.pid, set()).add(app)
                elif is_udp and 0 < self.min_udp[app] <= udp_count[app]:
                    hits.setdefault(conn.pid, set()).add(app)
        return [{"pid": p, "apps": sorted(a)} for p, a in sorted(hits.items())]

    def __call__(self) -> Dict[str, Any]:
        table = safe_probe("processes", win.process_table, self.log, {})
        capture = safe_probe("mic", lambda: active_audio_pids(E_CAPTURE), self.log, [])
        render = safe_probe("speaker", lambda: active_audio_pids(E_RENDER), self.log, [])
        windows, tabs = safe_probe("windows", lambda: self._windows(table), self.log, ([], []))
        media = safe_probe("media", lambda: self._media(table), self.log, [])
        return {
            "capture": self._observations(capture, table),
            "render": self._observations(render, table),
            "windows": windows,
            "tabs": tabs,
            "media": media,
        }
