"""VM placement helpers for memory-based least-utilized scheduling."""

from __future__ import annotations

SCHEDULE_TOKENS = frozenset({"", "least-utilized", "least_utilized", "auto"})
STORAGE_TYPE_ALIASES = {"local": "dir"}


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


def _host_entry(hostvars: object, name: str) -> object:
    if hostvars is None:
        return {}
    try:
        return hostvars[name]  # type: ignore[index]
    except (KeyError, TypeError):
        return {}


def vm_location_is_schedule_token(loc: object) -> bool:
    return _lower(loc) in SCHEDULE_TOKENS


def normalize_interfaces(host: object) -> list[dict]:
    uplinks = _host_get(host, "uplinks")
    if isinstance(uplinks, list) and uplinks:
        normalized: list[dict] = []
        for uplink in uplinks:
            if not isinstance(uplink, dict):
                continue
            for nw in uplink.get("networks") or []:
                if not isinstance(nw, dict):
                    continue
                normalized.append(
                    {
                        "network_name": _str(nw.get("network_name")),
                        "attach_mode": _str(nw.get("attach_mode") or "bridge"),
                        "vm_network": bool(nw.get("vm_network", False)),
                    }
                )
        return normalized
    interfaces = _host_get(host, "interfaces")
    if isinstance(interfaces, list):
        out: list[dict] = []
        for iface in interfaces:
            if not isinstance(iface, dict):
                continue
            out.append(
                {
                    "network_name": _str(iface.get("network_name")),
                    "attach_mode": _str(iface.get("attach_mode") or "bridge"),
                    "vm_network": bool(iface.get("vm_network", False)),
                }
            )
        return out
    return []


def guest_required_networks(host: object) -> list[str]:
    names: list[str] = []
    for iface in normalize_interfaces(host):
        if iface.get("attach_mode", "bridge") == "direct":
            continue
        name = _str(iface.get("network_name"))
        if name:
            names.append(name)
    return sorted(set(names))


def hypervisor_vm_network_names(host: object) -> list[str]:
    names: list[str] = []
    for iface in normalize_interfaces(host):
        if not iface.get("vm_network"):
            continue
        name = _str(iface.get("network_name"))
        if name:
            names.append(name)
    return sorted(set(names))


def os_family(os_value: object) -> str:
    text = _lower(os_value)
    return text.split("-", 1)[0] if text else ""


def hypervisor_is_pool_member(
    hostvars: object,
    groups: dict,
    hv: str,
) -> bool:
    hypervisors = groups.get("hypervisors") or []
    if hv not in hypervisors:
        return False
    host = _host_entry(hostvars, hv)
    if not _host_get(host, "vm_scheduling_pool", True):
        return False
    family = os_family(_host_get(host, "os"))
    if family != "rocky":
        return False
    provider = _lower(_host_get(host, "provisioning_provider") or "libvirt")
    return provider == "libvirt"


def guest_is_schedulable(hostvars: object, guest: str) -> bool:
    host = _host_entry(hostvars, guest)
    if not _host_get(host, "vm_location_schedule", True):
        return False
    provider = _lower(_host_get(host, "provisioning_provider") or "libvirt")
    if provider != "libvirt":
        return False
    gpu = _host_get(host, "gpu_passthrough") or {}
    if isinstance(gpu, dict) and gpu.get("enabled"):
        return False
    loc = _host_get(host, "vm_location")
    return vm_location_is_schedule_token(loc)


def guest_memory_mib(host: object, default_memory: int = 3072) -> int:
    try:
        value = int(_host_get(host, "memory", default_memory))
    except (TypeError, ValueError):
        value = default_memory
    return max(value, 0)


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


def hypervisor_total_mib(
    host: object,
    memory_by_host: dict | None = None,
    hv_name: str = "",
) -> int:
    if memory_by_host and hv_name:
        override = memory_by_host.get(hv_name)
        if override is not None:
            try:
                return max(int(override), 0)
            except (TypeError, ValueError):
                pass
    cached = _host_get(host, "schedule_hypervisor_memtotal_mib")
    if cached is not None:
        try:
            return max(int(cached), 0)
        except (TypeError, ValueError):
            pass
    try:
        return max(int(_host_get(host, "ansible_memtotal_mb", 0)), 0)
    except (TypeError, ValueError):
        return 0


def guest_storage_valid_for_hv(
    hostvars: object,
    guest: str,
    hv: str,
    storages: list | None = None,
    storage_type_aliases: dict | None = None,
    storage_types_by_os: dict | None = None,
) -> bool:
    guest_host = _host_entry(hostvars, guest)
    hv_host = _host_entry(hostvars, hv)
    catalog = storages if storages is not None else _host_get(guest_host, "storages") or []
    aliases = storage_type_aliases or STORAGE_TYPE_ALIASES
    types_by_os = storage_types_by_os or {}
    loc_os = _lower(_host_get(hv_host, "os"))
    family = os_family(loc_os)
    allowed = types_by_os.get(family) or []

    disks = _host_get(guest_host, "disks") or []
    for disk in disks:
        if not isinstance(disk, dict):
            continue
        storage_name = _str(disk.get("storage"))
        if not storage_name:
            continue
        matches = [
            row
            for row in catalog
            if isinstance(row, dict) and _str(row.get("name")) == storage_name
        ]
        if not matches:
            return False
        entry = matches[0]
        raw_type = _lower(entry.get("type") or "dir")
        stype = _lower(aliases.get(raw_type, raw_type))
        hosts = entry.get("hosts") or []
        os_list = [_lower(item) for item in (entry.get("os") or [])]
        host_ok = not hosts or hv in hosts
        os_ok = not os_list or family in os_list or loc_os in os_list
        if not host_ok or not os_ok:
            return False
        if family and allowed and stype not in allowed:
            return False
        path = _str(entry.get("path"))
        if not path:
            return False
    return True


def guest_networks_valid_for_hv(hostvars: object, guest: str, hv: str) -> bool:
    guest_host = _host_entry(hostvars, guest)
    hv_host = _host_entry(hostvars, hv)
    required = guest_required_networks(guest_host)
    if not required:
        return True
    available = set(hypervisor_vm_network_names(hv_host))
    return all(name in available for name in required)


def build_pool_hypervisors(hostvars: object, groups: dict) -> list[str]:
    hypervisors = sorted(groups.get("hypervisors") or [])
    return [hv for hv in hypervisors if hypervisor_is_pool_member(hostvars, groups, hv)]


def build_baseline_placement_state(
    hostvars: object,
    groups: dict,
    reserve_mib: int,
    default_memory: int = 3072,
) -> dict:
    state: dict[str, dict] = {}
    for hv in build_pool_hypervisors(hostvars, groups):
        state[hv] = {"used_mib": max(int(reserve_mib), 0), "guests": []}

    for guest in groups.get("guests") or []:
        host = _host_entry(hostvars, guest)
        loc = _str(_host_get(host, "vm_location"))
        if vm_location_is_schedule_token(loc):
            continue
        if loc not in state:
            continue
        mem = guest_memory_mib(host, default_memory)
        state[loc]["used_mib"] = int(state[loc]["used_mib"]) + mem
        state[loc]["guests"].append(guest)
    return state


def pick_hypervisor_for_guest(
    hostvars: object,
    groups: dict,
    guest: str,
    placement_state: dict,
    reserve_mib: int,
    default_memory: int = 3072,
    storage_type_aliases: dict | None = None,
    storage_types_by_os: dict | None = None,
    memory_by_host: dict | None = None,
) -> dict:
    guest_host = _host_entry(hostvars, guest)
    need_mib = guest_memory_mib(guest_host, default_memory)
    storages = _host_get(guest_host, "storages") or []

    best_hv = ""
    best_free = -1
    rejections: list[str] = []

    for hv in build_pool_hypervisors(hostvars, groups):
        if not guest_storage_valid_for_hv(
            hostvars,
            guest,
            hv,
            storages=storages,
            storage_type_aliases=storage_type_aliases,
            storage_types_by_os=storage_types_by_os,
        ):
            rejections.append(f"{hv}: storage")
            continue
        if not guest_networks_valid_for_hv(hostvars, guest, hv):
            rejections.append(f"{hv}: network")
            continue
        total = hypervisor_total_mib(
            _host_entry(hostvars, hv),
            memory_by_host,
            hv,
        )
        used = int((placement_state.get(hv) or {}).get("used_mib", reserve_mib))
        free = total - used
        if free < need_mib:
            rejections.append(f"{hv}: free={free} MiB need={need_mib} MiB")
            continue
        if free > best_free:
            best_free = free
            best_hv = hv

    return {
        "guest": guest,
        "hypervisor": best_hv,
        "memory_mib": need_mib,
        "free_mib_after": (best_free - need_mib) if best_hv else best_free,
        "rejections": rejections,
    }


def apply_placement(
    placement_state: dict,
    guest: str,
    hypervisor: str,
    memory_mib: int,
) -> dict:
    state = {key: dict(value) for key, value in placement_state.items()}
    if hypervisor not in state:
        state[hypervisor] = {"used_mib": 0, "guests": []}
    entry = state[hypervisor]
    entry["used_mib"] = int(entry.get("used_mib", 0)) + int(memory_mib)
    guests = list(entry.get("guests") or [])
    guests.append(guest)
    entry["guests"] = guests
    state[hypervisor] = entry
    return state


class FilterModule:
    def filters(self) -> dict[str, object]:
        return {
            "yaidap_vm_location_is_schedule_token": vm_location_is_schedule_token,
            "yaidap_schedule_pool_hypervisors": build_pool_hypervisors,
            "yaidap_schedule_baseline_state": build_baseline_placement_state,
            "yaidap_schedule_pick_hypervisor": pick_hypervisor_for_guest,
            "yaidap_schedule_apply_placement": apply_placement,
            "yaidap_schedule_guest_is_schedulable": guest_is_schedulable,
            "yaidap_schedule_guest_memory_mib": guest_memory_mib,
            "yaidap_schedule_hypervisor_total_mib": hypervisor_total_mib,
            "yaidap_schedule_hypervisor_memory_from_hostvars": hypervisor_memory_mib_from_hostvars,
        }
