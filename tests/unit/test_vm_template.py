"""Render checks for the libvirt guest domain template.

UEFI/q35 guests have no IDE controller, so the cloud-init CD-ROM must be SATA.
BIOS/i440fx guests keep the IDE CD-ROM.
"""

from pathlib import Path

import jinja2

TEMPLATE = (
    Path(__file__).resolve().parents[2]
    / "roles"
    / "configure-provisioning"
    / "templates"
    / "vm-template.xml.j2"
)


def _render(legacy: bool, has_cloudinit: bool = True) -> str:
    env = jinja2.Environment(loader=jinja2.FileSystemLoader(str(TEMPLATE.parent)))
    env.filters["ipaddr"] = lambda value, *args: value
    env.filters["ipmath"] = lambda value, amount=0: value
    env.filters["bool"] = lambda value: str(value).lower() in ("1", "true", "yes", "on")
    template = env.get_template(TEMPLATE.name)
    disk = {
        "format": "qcow2",
        "storage": "local",
    }
    return template.render(
        inventory_hostname="guest",
        memory=4096,
        cores=2,
        legacy=legacy,
        disks=[disk],
        interfaces=[] if not has_cloudinit else [
            {
                "network_name": "mgmt_nw",
                "bridge_name": "n0p0_mgmt_nw",
                "cloudinit": True,
                "model": "virtio",
                "pxe": False,
                "mac_address": "52:54:00:aa:bb:cc",
            }
        ],
        storage_by_name={"local": {"path": "/opt/local"}},
        alphabet="abcdefghijklmnopqrstuvwxyz",
        gpu_passthrough={"enabled": False},
    )


def test_uefi_guest_uses_sata_cloudinit_cdrom():
    xml = _render(legacy=False)
    assert "machine='q35'" in xml
    assert "bus='sata'" in xml
    assert "bus='ide'" not in xml


def test_bios_guest_keeps_ide_cloudinit_cdrom():
    xml = _render(legacy=True)
    assert "machine='q35'" not in xml
    assert "bus='ide'" in xml


def test_disk_cache_attribute_is_rendered_when_set():
    template = _render(legacy=True)
    assert "cache='writeback'" not in template

    env = jinja2.Environment(loader=jinja2.FileSystemLoader(str(TEMPLATE.parent)))
    env.filters["ipaddr"] = lambda value, *args: value
    env.filters["ipmath"] = lambda value, amount=0: value
    env.filters["bool"] = lambda value: str(value).lower() in ("1", "true", "yes", "on")
    xml = env.get_template(TEMPLATE.name).render(
        inventory_hostname="guest",
        memory=4096,
        cores=2,
        legacy=True,
        disks=[{"format": "qcow2", "storage": "local", "cache": "writeback"}],
        interfaces=[],
        storage_by_name={"local": {"path": "/opt/local"}},
        alphabet="abcdefghijklmnopqrstuvwxyz",
        gpu_passthrough={"enabled": False},
    )
    assert "cache='writeback'" in xml
