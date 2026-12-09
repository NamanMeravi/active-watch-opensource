"""VPN rules against recorded probe output (spec scenarios)."""

import tomlkit

from aw_watcher_vpn.config import DEFAULT_CONFIG
from aw_watcher_vpn.rules import decide

CONFIG = tomlkit.parse(DEFAULT_CONFIG).unwrap()["aw-watcher-vpn"]

ETH = {"index": 5, "name": "Ethernet", "description": "Intel(R) Ethernet", "if_type": 6,
       "up": True, "has_address": True}
WSL = {"index": 40, "name": "vEthernet (WSL)", "description": "Hyper-V Virtual Ethernet Adapter",
       "if_type": 6, "up": True, "has_address": True}
TEREDO = {"index": 9, "name": "Teredo", "description": "Teredo Tunneling Pseudo-Interface",
          "if_type": 131, "up": True, "has_address": True}
WG = {"index": 12, "name": "wg0", "description": "WireGuard Tunnel", "if_type": 53,
      "up": True, "has_address": True}
PANGP = {"index": 20, "name": "Ethernet 3", "description": "PANGP Virtual Ethernet Adapter",
         "if_type": 6, "up": True, "has_address": True}
WINTUN = {"index": 30, "name": "Local Area Connection 2", "description": "Wintun Userspace Tunnel",
          "if_type": 53, "up": True, "has_address": True}


def probe(adapters, best=5, ras=(), processes=()):
    return {"adapters": adapters, "best_interface": best, "ras": list(ras),
            "processes": list(processes)}


def test_hyperv_wsl_and_teredo_are_not_vpns():
    assert decide(probe([ETH, WSL, TEREDO]), CONFIG)["vpn"] is False


def test_wireguard_full_tunnel_then_off():
    on = decide(probe([ETH, WG], best=12), CONFIG)
    assert on == {"vpn": True, "product": "wireguard", "adapter": "WireGuard Tunnel",
                  "tunnel": "full", "approved": False}
    down = dict(WG, up=False)
    assert decide(probe([ETH, down], best=5), CONFIG)["vpn"] is False


def test_split_tunnel_corporate_vpn_is_approved():
    cfg = dict(CONFIG, approved=["globalprotect"])
    out = decide(probe([ETH, PANGP], best=5), cfg)
    assert out == {"vpn": True, "product": "globalprotect",
                   "adapter": "PANGP Virtual Ethernet Adapter", "tunnel": "split",
                   "approved": True}


def test_generic_wintun_adapter_is_named_by_process():
    out = decide(probe([ETH, WINTUN], best=30, processes=["protonvpn.exe"]), CONFIG)
    assert out["product"] == "protonvpn" and out["tunnel"] == "full"
    unknown = decide(probe([ETH, WINTUN], best=30), CONFIG)
    assert unknown["product"] == "unknown"


def test_adapter_without_address_is_ignored():
    assert decide(probe([ETH, dict(WG, has_address=False)]), CONFIG)["vpn"] is False


def test_builtin_windows_vpn_via_ras():
    ppp = {"index": 44, "name": "Work VPN", "description": "Work VPN", "if_type": 23,
           "up": True, "has_address": True}
    out = decide(probe([ETH, ppp], best=44, ras=[{"name": "Work VPN",
                                                   "device": "WAN Miniport (IKEv2)"}]), CONFIG)
    assert out["product"] == "windows-native" and out["tunnel"] == "full"
