"""Normalize inventory disk identifiers for shell and kickstart."""

from __future__ import annotations


def _strip(value: object) -> str:
    return str(value or "").strip()


def disk_dev_path(disk: object) -> str:
    """Return an absolute block device path for shell/ansible use.

    Accepts kernel names (``sda``), kickstart-style ids (``disk/by-id/ata-…``),
  or full paths (``/dev/disk/by-id/ata-…``).
    """
    ident = _strip(disk)
    if not ident:
        return ident
    if ident.startswith("/dev/"):
        return ident
    if ident.startswith("disk/"):
        return f"/dev/{ident}"
    return f"/dev/{ident}"


def disk_kickstart_ref(disk: object) -> str:
    """Return an Anaconda kickstart disk identifier.

    Kernel names pass through unchanged. Paths are reduced to the ``disk/…`` form
    Anaconda expects (no ``/dev/`` prefix).
    """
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
