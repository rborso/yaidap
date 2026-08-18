#!/usr/bin/env python3
"""Print JSON [{ifname, mac_address}, ...] for non-virtual NICs (sysfs)."""

from __future__ import annotations

import json
import os
import sys

NET = "/sys/class/net"


def main() -> int:
    rows: list[dict[str, str]] = []
    try:
        names = sorted(os.listdir(NET))
    except OSError:
        json.dump(rows, sys.stdout)
        return 0
    for name in names:
        if name == "lo":
            continue
        path = os.path.join(NET, name)
        if not os.path.islink(path):
            continue
        try:
            target = os.readlink(path)
        except OSError:
            continue
        if "virtual" in target:
            continue
        try:
            with open(os.path.join(path, "address"), encoding="ascii") as fh:
                mac = fh.read().strip().lower()
        except OSError:
            continue
        if not mac or mac == "00:00:00:00:00:00":
            continue
        rows.append({"ifname": name, "mac_address": mac})
    json.dump(rows, sys.stdout)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
