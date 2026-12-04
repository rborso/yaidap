"""Static checks for L2 switch isolation from host automation.

A managed switch is inventoried only so playbooks can exclude it
(docs/switch-integration.md). These tests fail if a `hosts: all` play ever
includes it again, or if the in-role guard disappears.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
PLAYBOOKS = REPO / "playbooks"

ALL_PLAYBOOKS = [
    "configure-hosts.yml",
    "configure-tempxe.yml",
    "discover-hosts.yml",
    "discover-pxe.yml",
    "install-bare-metal.yml",
    "discover-pxe.yml",
]


@pytest.mark.parametrize("playbook", sorted(set(ALL_PLAYBOOKS)))
def test_all_playbooks_exclude_switches_group(playbook: str) -> None:
    text = (PLAYBOOKS / playbook).read_text()
    bare = [line for line in text.splitlines() if re.fullmatch(r"\s*hosts: all\s*", line)]
    assert not bare, f"{playbook} still targets bare 'hosts: all': {bare}"
    assert re.search(r"^\s*hosts: all,!switches\s*$", text, re.MULTILINE), (
        f"{playbook} does not exclude the 'switches' group from 'hosts: all'"
    )


def test_example_inventory_declares_empty_switches_group() -> None:
    text = (REPO / "inventory/example/switches.yml").read_text()
    assert re.search(r"^switches:\s*$", text, re.MULTILINE)
    assert re.search(r"^\s*hosts:\s*\{\}\s*$", text, re.MULTILINE)


@pytest.mark.parametrize(
    "task_file",
    [
        "roles/configure-common/tasks/validate_switch_guard.yml",
        "roles/configure-common/tasks/main.yml",
        "roles/configure-hypervisor/tasks/main.yaml",
        "roles/configure-tempxe/tasks/validate.yml",
        "roles/configure-provisioning/tasks/validate.yml",
    ],
)
def test_switch_guard_present(task_file: str) -> None:
    """Each role either asserts itself or imports the shared guard task."""
    text = (REPO / task_file).read_text()
    guarded = "groups['switches']" in text or "validate_switch_guard.yml" in text
    assert guarded, f"{task_file} lost its 'is this a switch?' guard"


def test_tempxe_starts_with_port_plan() -> None:
    playbook = (PLAYBOOKS / "configure-tempxe.yml").read_text()
    assert "switch_port_plan.yml" in playbook
    plan = (REPO / "roles/configure-tempxe/tasks/switch_port_plan.yml").read_text()
    # a tagged uplink cannot PXE: the boot frames would be provider-side
    assert "expected_switchport" in plan
    assert "tempxe_require_lab_access_port" in plan


def test_switch_config_has_no_mode_change_or_comments_in_payload() -> None:
    """`set system mode` wipes config and is EXEC-level; comments must be stripped."""
    text = (REPO / "docs" / "switch-sg300.cfg").read_text()
    assert not re.search(r"^\s*set system mode", text, re.MULTILINE), (
        "set system mode is EXEC-level and erases the startup config"
    )
    task = (REPO / "roles/configure-switch/tasks/main.yml").read_text()
    # payload = non-comment, non-blank lines (what the switch actually receives)
    assert "reject('match', '^\\s*!')" in task


def test_switch_cli_driver_is_static_and_password_safe() -> None:
    cli = (REPO / "roles/configure-switch/files/switch_cli.py").read_text()
    assert 'replace(spec["password"], "<PASS>")' in cli, "transcript must mask the password"
    assert "Unrecognized" in cli, "a rejected line must abort the run"
    # legacy algorithms stay scoped to the switch session
    assert "diffie-hellman-group-exchange-sha1" in cli


def test_management_ip_is_documented_not_pushed() -> None:
    """Setting the mgmt IP prompts [Y/N]; it must stay out of the pushed payload."""
    cfg = (REPO / "docs" / "switch-sg300.cfg").read_text()
    payload = [
        line for line in cfg.splitlines()
        if line.strip() and not line.lstrip().startswith("!")
    ]
    assert not [l for l in payload if "ip address" in l or "default-gateway" in l]
    assert "ip default-gateway 192.168.1.1" in cfg  # still documented


def test_prepare_never_deletes_a_bridge_a_vm_uses() -> None:
    """Deleting an in-use bridge orphans the tap and disconnects the VM.

    prepare must consult libvirt before pruning stale bridge profiles.
    """
    task = (REPO / "roles/configure-hypervisor/tasks/prepare_libvirt.yml").read_text()
    assert "domiflist" in task, "prepare must read libvirt domain interfaces"
    assert "hypervisor_libvirt_bridges" in task
    # the prunable set is stale minus anything a domain references
    assert "| difference(hypervisor_libvirt_bridges" in task.replace("\n", " ") or \
           "difference(hypervisor_libvirt_bridges" in task
    # and it must be opt-out-able
    defaults = (REPO / "roles/configure-hypervisor/defaults/main.yml").read_text()
    assert "hypervisor_prune_stale_bridges" in defaults


def test_stale_bridge_warning_is_emitted() -> None:
    task = (REPO / "roles/configure-hypervisor/tasks/prepare_libvirt.yml").read_text()
    assert "Stale bridge(s) kept because libvirt domains still reference them" in task
