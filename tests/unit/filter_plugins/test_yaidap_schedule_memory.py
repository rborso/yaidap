"""Unit tests for scheduler memory fallback helpers."""

from __future__ import annotations

import importlib.util
from pathlib import Path

PLUGIN_PATH = (
    Path(__file__).resolve().parents[3]
    / "roles/configure-provisioning/filter_plugins/yaidap_schedule.py"
)
SPEC = importlib.util.spec_from_file_location("yaidap_schedule", PLUGIN_PATH)
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC.loader is not None
SPEC.loader.exec_module(MODULE)


def test_hypervisor_memory_mib_from_hostvars_prefers_notes_yaml() -> None:
    host = {
        "notes": {
            "memory": {
                "total_kib": 8126464,
            }
        }
    }
    assert MODULE.hypervisor_memory_mib_from_hostvars(host) == 7936


def test_hypervisor_memory_mib_from_hostvars_returns_zero_when_missing() -> None:
    assert MODULE.hypervisor_memory_mib_from_hostvars({}) == 0
