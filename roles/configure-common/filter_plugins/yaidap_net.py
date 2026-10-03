"""Normalize NIC MACs and resolve live kernel ifnames from a MAC map."""

from __future__ import annotations

_HEX = frozenset("0123456789abcdef")


def yaidap_mac_norm(value: object) -> str:
    """Return a 12-char lowercase hex MAC, or empty if the input is not a MAC."""
    hexdigits = "".join(c for c in str(value or "").lower() if c in _HEX)
    if len(hexdigits) != 12:
        return ""
    return hexdigits


def yaidap_ifname_for_mac(if_list: object, mac: object) -> str:
    """Return the kernel ifname for ``mac`` from ``if_list`` (sysfs MAC map).

    Inventory ``interface:`` names are not consulted. Matching is colon- and
    case-insensitive (``00:0E:C6:…`` equals ``enx000ec6…``'s address).
    """
    want = yaidap_mac_norm(mac)
    if not want:
        return ""
    rows = if_list if isinstance(if_list, list) else []
    for row in rows:
        if not isinstance(row, dict):
            continue
        got = yaidap_mac_norm(row.get("mac_address") or row.get("mac"))
        if got == want:
            return str(row.get("ifname") or "").strip()
    return ""


class FilterModule:
    def filters(self) -> dict[str, object]:
        return {
            "yaidap_mac_norm": yaidap_mac_norm,
            "yaidap_ifname_for_mac": yaidap_ifname_for_mac,
        }
