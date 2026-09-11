"""UMKIM integration helpers: YAIDAP_RESULT payload, handoff, inventory scans."""

from __future__ import annotations

import json
import re
from typing import Any

SCHEMA = "yaidap.integration.v1"
_CHANGE_ME = re.compile(r"CHANGE_ME", re.IGNORECASE)
_DEFAULT_USER_BY_FAMILY = {
    "rocky": "linux",
    "fedora": "linux",
    "proxmox": "root",
}


def _str(value: object) -> str:
    return str(value or "").strip()


def _lower(value: object) -> str:
    return _str(value).lower()


def _host_get(host: object, key: str, default: object = None) -> object:
    if host is None:
        return default
    if isinstance(host, dict):
        return host.get(key, default)
    getter = getattr(host, "get", None)
    if callable(getter):
        return getter(key, default)
    return default


def handoff_from_host(host: object) -> dict[str, str]:
    """Build ProvisionHandoffHost-shaped dict from inventory hostvars."""
    os_value = _lower(_host_get(host, "os"))
    hostname = _str(_host_get(host, "inventory_hostname")) or _str(
        _host_get(host, "hostname")
    )
    user = _str(_host_get(host, "ansible_user"))
    if not user:
        family = os_value.split("-", 1)[0] if os_value else ""
        user = _DEFAULT_USER_BY_FAMILY.get(family, "linux")
    return {
        "hostname": hostname,
        "ansible_host": _str(_host_get(host, "ansible_host")),
        "ansible_user": user,
        "os_family": os_value,
    }


def hypervisor_memory_mib_from_hostvars(host: object) -> int:
    """Resolve hypervisor total memory from embedded inventory notes."""
    notes = _host_get(host, "notes") or {}
    if isinstance(notes, dict):
        memory = notes.get("memory") or {}
        if isinstance(memory, dict):
            try:
                total_kib = int(memory.get("total_kib") or 0)
                if total_kib > 0:
                    return max(int(total_kib / 1024), 0)
            except (TypeError, ValueError):
                pass
    try:
        override = int(_host_get(host, "hypervisor_memory_mib", 0))
        if override > 0:
            return override
    except (TypeError, ValueError):
        pass
    return 0


def placement_payload(assignments: object, unplaced: object) -> dict[str, list]:
    return {
        "assignments": assignments if isinstance(assignments, list) else [],
        "unplaced": unplaced if isinstance(unplaced, list) else [],
    }


def build_integration_result(spec: object) -> dict[str, Any]:
    """Assemble a YAIDAP_RESULT payload from a caller-provided mapping."""
    data = spec if isinstance(spec, dict) else {}
    payload: dict[str, Any] = {
        "schema": SCHEMA,
        "action": _str(data.get("action")),
        "subject": _str(data.get("subject")),
        "phase": _str(data.get("phase")),
        "ok": bool(data.get("ok", True)),
        "message": _str(data.get("message")),
        "warnings": list(data.get("warnings") or []),
        "errors": list(data.get("errors") or []),
    }
    handoff = data.get("handoff")
    if isinstance(handoff, dict) and handoff:
        payload["handoff"] = handoff
    vm_location = _str(data.get("vm_location"))
    if vm_location:
        payload["vm_location"] = vm_location
    placement = data.get("placement")
    if isinstance(placement, dict) and placement:
        payload["placement"] = placement
    generated_paths = data.get("generated_paths")
    if isinstance(generated_paths, list) and generated_paths:
        payload["generated_paths"] = generated_paths
    discovery_summary = data.get("discovery_summary")
    if isinstance(discovery_summary, dict) and discovery_summary:
        payload["discovery_summary"] = discovery_summary
    return payload


def _groups_all_hosts(groups: object) -> list[str]:
    hosts: list[str] = []
    if groups is None:
        return hosts
    getter = getattr(groups, "get", None)
    if callable(getter):
        try:
            all_hosts = getter("all", [])
            if isinstance(all_hosts, list):
                return sorted({str(name) for name in all_hosts})
        except (KeyError, TypeError):
            pass
    if isinstance(groups, dict):
        for group_hosts in groups.values():
            if isinstance(group_hosts, list):
                hosts.extend(str(name) for name in group_hosts)
    return sorted(set(hosts))


def scan_change_me(hostvars: object, groups: object = None) -> list[str]:
    """Return warnings for hosts whose serialized hostvars contain CHANGE_ME."""
    warnings: list[str] = []
    for name in _groups_all_hosts(groups):
        try:
            host = hostvars[name]  # type: ignore[index]
        except (KeyError, TypeError):
            continue
        if not isinstance(host, dict):
            continue
        serialized = json.dumps(host, default=str)
        if _CHANGE_ME.search(serialized):
            warnings.append(f"{name}: contains CHANGE_ME placeholder values")
    return warnings


class FilterModule:
    def filters(self) -> dict[str, object]:
        return {
            "yaidap_integration_handoff": handoff_from_host,
            "yaidap_integration_build_result": build_integration_result,
            "yaidap_integration_hypervisor_memory_mib": hypervisor_memory_mib_from_hostvars,
            "yaidap_integration_scan_change_me": scan_change_me,
            "yaidap_integration_placement": placement_payload,
        }
