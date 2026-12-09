"""Default configuration. Edit the copy in
%LOCALAPPDATA%\\activitywatch\\activitywatch\\aw-watcher-vpn\\aw-watcher-vpn.toml

products.<key>.adapter_keywords  substrings of the adapter description/name
products.<key>.processes         VPN client exe names (names a generic adapter)
generic_keywords                 adapters shared by several products (Wintun,
                                 TAP): the running process names the product
ignore_keywords                  virtual adapters that are never a VPN
approved                         product keys or adapter names that count as
                                 approved (e.g. the corporate VPN)
"""

DEFAULT_CONFIG = r"""
[aw-watcher-vpn]
poll_time = 10.0
# Public address used only for a local route lookup (no packets are sent).
route_probe_address = "1.1.1.1"
approved = []
generic_keywords = ["Wintun", "TAP-Windows", "TAP-Win32"]
ignore_keywords = ["Hyper-V", "vEthernet", "WSL", "VirtualBox", "VMware", "Loopback",
                   "Teredo", "6to4", "ISATAP", "IP-HTTPS", "Kernel Debug", "Bluetooth",
                   "Wi-Fi Direct", "Microsoft Wi-Fi Direct", "WAN Miniport"]

[aw-watcher-vpn.products.wireguard]
adapter_keywords = ["WireGuard"]
processes = ["wireguard.exe"]

[aw-watcher-vpn.products.openvpn]
adapter_keywords = ["OpenVPN", "ovpn-dco"]
processes = ["openvpn.exe", "openvpn-gui.exe", "openvpnconnect.exe"]

[aw-watcher-vpn.products.cisco-anyconnect]
adapter_keywords = ["Cisco AnyConnect", "Cisco Secure Client"]
processes = ["vpnagent.exe", "vpnui.exe"]

[aw-watcher-vpn.products.globalprotect]
adapter_keywords = ["PANGP"]
processes = ["PanGPS.exe", "PanGPA.exe"]

[aw-watcher-vpn.products.fortinet]
adapter_keywords = ["Fortinet"]
processes = ["FortiClient.exe", "FortiSSLVPNdaemon.exe"]

[aw-watcher-vpn.products.zscaler]
adapter_keywords = ["Zscaler"]
processes = ["ZSATunnel.exe"]

[aw-watcher-vpn.products.nordvpn]
adapter_keywords = ["NordLynx", "NordVPN"]
processes = ["NordVPN.exe", "nordvpn-service.exe"]

[aw-watcher-vpn.products.expressvpn]
adapter_keywords = ["ExpressVPN"]
processes = ["ExpressVPN.exe", "expressvpnd.exe"]

[aw-watcher-vpn.products.protonvpn]
adapter_keywords = ["ProtonVPN"]
processes = ["ProtonVPN.exe", "ProtonVPNService.exe"]

[aw-watcher-vpn.products.tailscale]
adapter_keywords = ["Tailscale"]
processes = ["tailscaled.exe"]
"""


def load_config():
    from awcommon.watcher import load_toml_config

    return load_toml_config("aw-watcher-vpn", DEFAULT_CONFIG)["aw-watcher-vpn"]
