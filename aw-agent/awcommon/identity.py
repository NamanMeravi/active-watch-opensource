"""Identity of this Windows PC: machine GUID, hostname, IPs and Windows user.

Everything here is read-only and works as a standard (non-admin) user.
"""

import getpass
import logging
import socket
from typing import List, Optional
from urllib.parse import urlsplit

logger = logging.getLogger(__name__)


def machine_guid() -> str:
    """The Windows MachineGuid, a stable per-installation ID.

    Falls back to the hostname-derived node ID only if the registry value
    cannot be read (non-Windows dev machines).
    """
    try:
        import winreg

        with winreg.OpenKey(
            winreg.HKEY_LOCAL_MACHINE,
            r"SOFTWARE\Microsoft\Cryptography",
            0,
            winreg.KEY_READ | winreg.KEY_WOW64_64KEY,
        ) as key:
            value, _ = winreg.QueryValueEx(key, "MachineGuid")
            return str(value)
    except OSError:
        import uuid

        logger.warning("Could not read MachineGuid; using a hardware-derived ID")
        return f"node-{uuid.getnode():012x}"


def hostname() -> str:
    return socket.gethostname()


def windows_user() -> Optional[str]:
    try:
        return getpass.getuser()
    except Exception:
        return None


def outbound_ip(server_url: str) -> Optional[str]:
    """The local IP this PC uses to reach the server.

    Connecting a UDP socket sends no packets; it only asks Windows which
    interface would route to the server.
    """
    parts = urlsplit(server_url)
    host = parts.hostname
    if not host:
        return None
    port = parts.port or (443 if parts.scheme == "https" else 80)
    try:
        family = socket.getaddrinfo(host, port)[0][0]
        with socket.socket(family, socket.SOCK_DGRAM) as sock:
            sock.connect((host, port))
            return sock.getsockname()[0]
    except OSError:
        return None


def local_ips(server_url: Optional[str] = None) -> List[str]:
    """Local IPv4 addresses, the one used to reach the server first."""
    ips: List[str] = []
    if server_url:
        ip = outbound_ip(server_url)
        if ip:
            ips.append(ip)
    try:
        for ip in socket.gethostbyname_ex(socket.gethostname())[2]:
            if ip not in ips and not ip.startswith("127."):
                ips.append(ip)
    except OSError:
        pass
    return ips
