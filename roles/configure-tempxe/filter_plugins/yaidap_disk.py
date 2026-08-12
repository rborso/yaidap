"""Normalize inventory disk identifiers for shell and kickstart."""

from __future__ import annotations


def _strip(value: object) -> str:
    return str(value or "").strip()


def disk_dev_path(disk: object) -> str:
    ident = _strip(disk)
    if not ident:
        return ident
    if ident.startswith("/dev/"):
        return ident
    if ident.startswith("disk/"):
        return f"/dev/{ident}"
    return f"/dev/{ident}"


def disk_kickstart_ref(disk: object) -> str:
    ident = _strip(disk)
    if not ident:
        return ident
    if ident.startswith("/dev/"):
        ident = ident[len("/dev/") :]
    return ident


class FilterModule:
    def filters(self) -> dict[str, object]:
        return {
            "disk_dev_path": disk_dev_path,
            "disk_kickstart_ref": disk_kickstart_ref,
        }
