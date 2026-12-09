"""VPN rules: probe output -> event data. No OS calls here.

Probe output:
  {"adapters": [{"index": 12, "name": "WireGuard Tunnel", "description": "...",
                 "if_type": 53, "up": true, "has_address": true}],
   "ras": [{"name": "Work VPN", "device": "WAN Miniport (IKEv2)"}],
   "best_interface": 12,          interface index routing to a public address
   "processes": ["wireguard.exe", ...]}   matched VPN client exe names

Event: {"vpn": bool, "product": str|None, "adapter": str|None,
        "tunnel": "full"|"split"|None, "approved": bool|None}
"""

from typing import Any, Dict, List, Optional

TUNNEL_IF_TYPES = {23, 53, 131}  # PPP, PROP_VIRTUAL, TUNNEL
IDLE = {"vpn": False, "product": None, "adapter": None, "tunnel": None, "approved": None}


def _contains(text: str, keywords) -> bool:
    lowered = text.lower()
    return any(k.lower() in lowered for k in keywords)


def _product_by_keyword(text: str, products: Dict[str, Dict]) -> Optional[str]:
    for key, profile in products.items():
        if _contains(text, profile.get("adapter_keywords", [])):
            return key
    return None


def _product_by_process(processes: List[str], products: Dict[str, Dict]) -> Optional[str]:
    running = {p.lower() for p in processes}
    for key, profile in products.items():
        if any(p.lower() in running for p in profile.get("processes", [])):
            return key
    return None


def tunnel_adapters(probe: Dict[str, Any], config: Dict[str, Any]) -> List[Dict[str, Any]]:
    products = config.get("products", {})
    keywords = [k for p in products.values() for k in p.get("adapter_keywords", [])]
    keywords += config.get("generic_keywords", [])
    found = []
    for adapter in probe.get("adapters", []):
        text = f"{adapter.get('description', '')} {adapter.get('name', '')}"
        if not adapter.get("up") or not adapter.get("has_address"):
            continue
        if _contains(text, config.get("ignore_keywords", [])):
            continue
        if adapter.get("if_type") in TUNNEL_IF_TYPES or _contains(text, keywords):
            found.append(adapter)
    return found


def decide(probe: Dict[str, Any], config: Dict[str, Any]) -> Dict[str, Any]:
    products = config.get("products", {})
    adapters = tunnel_adapters(probe, config)
    ras = probe.get("ras") or []
    if not adapters and not ras:
        return dict(IDLE)

    best = probe.get("best_interface")
    # Prefer the tunnel that owns the default route, then a named product.
    adapters.sort(key=lambda a: (a.get("index") != best,
                                 _product_by_keyword(a.get("description", ""), products) is None))
    if adapters:
        adapter = adapters[0]
        label = adapter.get("description") or adapter.get("name")
        product = (_product_by_keyword(f"{adapter.get('description', '')} {adapter.get('name', '')}",
                                       products)
                   or _product_by_process(probe.get("processes", []), products)
                   or ("windows-native" if ras else "unknown"))
        tunnel = "full" if best is not None and adapter.get("index") == best else "split"
        if best is None:
            tunnel = None
    else:  # RAS connection whose adapter was not reported
        label, product, tunnel = ras[0].get("name"), "windows-native", None

    approved_list = [a.lower() for a in config.get("approved", [])]
    names = {product.lower(), str(label).lower()} | {r.get("name", "").lower() for r in ras}
    return {"vpn": True, "product": product, "adapter": label, "tunnel": tunnel,
            "approved": bool(names & set(approved_list))}


class VPNRules:
    def __init__(self, config: Dict[str, Any]):
        self.config = config

    def __call__(self, probe: Dict[str, Any]) -> Dict[str, Any]:
        return decide(probe, self.config)
