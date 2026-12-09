"""Windows probes for VPN detection (read-only, no admin, no network traffic).

* GetAdaptersAddresses: index, friendly name, description, IfType, OperStatus
  and whether the adapter holds a usable (non link-local) address.
* GetBestInterface toward a public IP: which interface owns the default route
  (a local routing-table lookup; nothing is sent).
* RasEnumConnections: built-in Windows VPN (IKEv2 / SSTP / L2TP) connections.
* Process snapshot: running VPN clients, to name generic Wintun/TAP adapters.

Only adapter names/types are recorded; never destination traffic.
"""

import ctypes
import ipaddress
import socket
import struct
from ctypes import wintypes
from typing import Any, Dict, List

from awcommon import win
from awcommon.watcher import RateLimitedLog, safe_probe

AF_UNSPEC, AF_INET, AF_INET6 = 0, 2, 23
GAA_FLAG_SKIP_ANYCAST = 0x2
GAA_FLAG_SKIP_MULTICAST = 0x4
GAA_FLAG_SKIP_DNS_SERVER = 0x8
ERROR_BUFFER_OVERFLOW = 111
IF_OPER_STATUS_UP = 1


class SOCKET_ADDRESS(ctypes.Structure):
    _fields_ = [("lpSockaddr", ctypes.c_void_p), ("iSockaddrLength", ctypes.c_int)]


class IP_ADAPTER_UNICAST_ADDRESS(ctypes.Structure):
    pass


IP_ADAPTER_UNICAST_ADDRESS._fields_ = [
    ("Length", wintypes.ULONG),
    ("Flags", wintypes.DWORD),
    ("Next", ctypes.POINTER(IP_ADAPTER_UNICAST_ADDRESS)),
    ("Address", SOCKET_ADDRESS),
]


class IP_ADAPTER_ADDRESSES(ctypes.Structure):
    pass


# Only the leading fields are declared; the list is walked via Next, so the
# truncated layout is safe.
IP_ADAPTER_ADDRESSES._fields_ = [
    ("Length", wintypes.ULONG),
    ("IfIndex", wintypes.DWORD),
    ("Next", ctypes.POINTER(IP_ADAPTER_ADDRESSES)),
    ("AdapterName", ctypes.c_char_p),
    ("FirstUnicastAddress", ctypes.POINTER(IP_ADAPTER_UNICAST_ADDRESS)),
    ("FirstAnycastAddress", ctypes.c_void_p),
    ("FirstMulticastAddress", ctypes.c_void_p),
    ("FirstDnsServerAddress", ctypes.c_void_p),
    ("DnsSuffix", ctypes.c_wchar_p),
    ("Description", ctypes.c_wchar_p),
    ("FriendlyName", ctypes.c_wchar_p),
    ("PhysicalAddress", ctypes.c_ubyte * 8),
    ("PhysicalAddressLength", wintypes.ULONG),
    ("Flags", wintypes.ULONG),
    ("Mtu", wintypes.ULONG),
    ("IfType", wintypes.DWORD),
    ("OperStatus", ctypes.c_int),
]


def _sockaddr_ip(addr: SOCKET_ADDRESS):
    if not addr.lpSockaddr:
        return None
    family = ctypes.c_ushort.from_address(addr.lpSockaddr).value
    raw = ctypes.string_at(addr.lpSockaddr, addr.iSockaddrLength)
    if family == AF_INET and len(raw) >= 8:
        return ipaddress.ip_address(raw[4:8])
    if family == AF_INET6 and len(raw) >= 24:
        return ipaddress.ip_address(raw[8:24])
    return None


def _usable(ip) -> bool:
    return ip is not None and not (ip.is_loopback or ip.is_link_local
                                   or ip.is_unspecified or ip.is_multicast)


def adapters() -> List[Dict[str, Any]]:
    iphlpapi = ctypes.WinDLL("iphlpapi")
    gaa = iphlpapi.GetAdaptersAddresses
    gaa.argtypes = [wintypes.ULONG, wintypes.ULONG, ctypes.c_void_p, ctypes.c_void_p,
                    ctypes.POINTER(wintypes.ULONG)]
    gaa.restype = wintypes.ULONG
    flags = GAA_FLAG_SKIP_ANYCAST | GAA_FLAG_SKIP_MULTICAST | GAA_FLAG_SKIP_DNS_SERVER
    size = wintypes.ULONG(16 * 1024)
    for _ in range(4):
        buf = ctypes.create_string_buffer(size.value)
        result = gaa(AF_UNSPEC, flags, None, buf, ctypes.byref(size))
        if result != ERROR_BUFFER_OVERFLOW:
            break
    if result != 0:
        raise OSError(result, "GetAdaptersAddresses failed")

    out = []
    node = ctypes.cast(buf, ctypes.POINTER(IP_ADAPTER_ADDRESSES))
    while node:
        a = node.contents
        has_address = False
        uni = a.FirstUnicastAddress
        while uni:
            if _usable(_sockaddr_ip(uni.contents.Address)):
                has_address = True
                break
            uni = uni.contents.Next
        out.append({
            "index": int(a.IfIndex),
            "name": a.FriendlyName or "",
            "description": a.Description or "",
            "if_type": int(a.IfType),
            "up": a.OperStatus == IF_OPER_STATUS_UP,
            "has_address": has_address,
        })
        node = a.Next
    return out


def best_interface(address: str) -> int:
    iphlpapi = ctypes.WinDLL("iphlpapi")
    index = wintypes.DWORD()
    dest = struct.unpack("<I", socket.inet_aton(address))[0]
    result = iphlpapi.GetBestInterface(wintypes.DWORD(dest), ctypes.byref(index))
    if result != 0:
        raise OSError(result, "GetBestInterface failed")
    return int(index.value)


class _GUID(ctypes.Structure):
    _fields_ = [("d1", ctypes.c_uint32), ("d2", ctypes.c_uint16), ("d3", ctypes.c_uint16),
                ("d4", ctypes.c_ubyte * 8)]


class _LUID(ctypes.Structure):
    _fields_ = [("low", ctypes.c_uint32), ("high", ctypes.c_int32)]


class _RASCONNW(ctypes.Structure):
    _pack_ = 4  # ras.h is compiled with pshpack4.h
    _fields_ = [("dwSize", ctypes.c_uint32), ("hrasconn", ctypes.c_void_p),
                ("szEntryName", ctypes.c_wchar * 257), ("szDeviceType", ctypes.c_wchar * 17),
                ("szDeviceName", ctypes.c_wchar * 129), ("szPhonebook", ctypes.c_wchar * 260),
                ("dwSubEntry", ctypes.c_uint32), ("guidEntry", _GUID),
                ("dwFlags", ctypes.c_uint32), ("luid", _LUID),
                ("guidCorrelationId", _GUID)]  # Windows 7+ layout


def ras_connections() -> List[Dict[str, str]]:
    ras = ctypes.WinDLL("rasapi32")
    enum = ras.RasEnumConnectionsW
    enum.argtypes = [ctypes.POINTER(_RASCONNW), ctypes.POINTER(ctypes.c_uint32),
                     ctypes.POINTER(ctypes.c_uint32)]
    enum.restype = ctypes.c_uint32
    item = ctypes.sizeof(_RASCONNW)
    size, count = ctypes.c_uint32(item), ctypes.c_uint32(0)
    entries = (_RASCONNW * 1)()
    entries[0].dwSize = item
    result = enum(entries, ctypes.byref(size), ctypes.byref(count))
    if result == 603:  # ERROR_BUFFER_TOO_SMALL
        entries = (_RASCONNW * max(1, size.value // item))()
        for e in entries:
            e.dwSize = item
        result = enum(entries, ctypes.byref(size), ctypes.byref(count))
    if result:
        raise OSError(result, "RasEnumConnectionsW failed")
    return [{"name": e.szEntryName, "device": e.szDeviceName}
            for e in list(entries)[: count.value]]


class VPNProbe:
    def __init__(self, config: Dict[str, Any], log: RateLimitedLog):
        self.config = config
        self.log = log
        self.client_processes = {p.lower() for prof in config.get("products", {}).values()
                                 for p in prof.get("processes", [])}

    def _processes(self) -> List[str]:
        names = {name for name, _ in win.process_table().values()}
        return sorted(names & self.client_processes)

    def __call__(self) -> Dict[str, Any]:
        target = self.config.get("route_probe_address", "1.1.1.1")
        return {
            "adapters": safe_probe("adapters", adapters, self.log, []),
            "ras": safe_probe("ras", ras_connections, self.log, []),
            "best_interface": safe_probe("route", lambda: best_interface(target),
                                         self.log, None),
            "processes": safe_probe("processes", self._processes, self.log, []),
        }
