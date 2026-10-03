"""Unit tests for yaidap_integration filter plugin."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

PLUGIN_PATH = (
    Path(__file__).resolve().parents[3]
    / "roles/configure-common/filter_plugins/yaidap_integration.py"
)
SPEC = importlib.util.spec_from_file_location("yaidap_integration", PLUGIN_PATH)
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC.loader is not None
SPEC.loader.exec_module(MODULE)


def test_handoff_from_host_defaults_rocky_user() -> None:
    handoff = MODULE.handoff_from_host(
        {
            "inventory_hostname": "vm01",
            "ansible_host": "172.16.10.21",
            "os": "rocky-10",
        }
    )
    assert handoff == {
        "hostname": "vm01",
        "ansible_host": "172.16.10.21",
        "ansible_user": "linux",
        "os_family": "rocky-10",
    }


def test_handoff_from_host_respects_explicit_user_and_proxmox_default() -> None:
    proxmox = MODULE.handoff_from_host(
        {
            "inventory_hostname": "virt01",
            "ansible_host": "172.16.10.2",
            "os": "proxmox-9",
        }
    )
    assert proxmox["ansible_user"] == "root"

    custom = MODULE.handoff_from_host(
        {
            "inventory_hostname": "virt02",
            "ansible_host": "172.16.10.3",
            "ansible_user": "admin",
            "os": "rocky-9",
        }
    )
    assert custom["ansible_user"] == "admin"


def test_hypervisor_memory_mib_from_hostvars_reads_embedded_notes() -> None:
    host = {
        "notes": {
            "memory": {
                "total_kib": 16777216,
            }
        }
    }
    assert MODULE.hypervisor_memory_mib_from_hostvars(host) == 16384


def test_build_integration_result_includes_optional_fields() -> None:
    payload = MODULE.build_integration_result(
        {
            "action": "create_vm",
            "subject": "vm01",
            "phase": "ready",
            "ok": True,
            "message": "VM created and SSH reachable",
            "handoff": {
                "hostname": "vm01",
                "ansible_host": "172.16.10.21",
                "ansible_user": "linux",
                "os_family": "rocky-10",
            },
            "vm_location": "virt02",
            "placement": {
                "assignments": [
                    {
                        "guest": "vm01",
                        "hypervisor": "virt02",
                        "memory_mib": 8192,
                        "source": "schedule",
                    }
                ],
                "unplaced": [],
            },
        }
    )
    assert payload["schema"] == "yaidap.integration.v1"
    assert payload["action"] == "create_vm"
    assert payload["vm_location"] == "virt02"
    assert payload["placement"]["assignments"][0]["hypervisor"] == "virt02"


def test_scan_change_me_flags_placeholder_hosts() -> None:
    hostvars = {
        "good": {"ansible_host": "10.0.0.1"},
        "bad": {"ansible_host": "CHANGE_ME"},
    }

    class Groups:
        def get(self, key: str, default: object = None) -> object:
            return {"all": ["good", "bad"]}.get(key, default)

    warnings = MODULE.scan_change_me(hostvars, Groups())
    assert warnings == ["bad: contains CHANGE_ME placeholder values"]
