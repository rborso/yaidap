# YAIDAP

**Yet Another Inventory-Driven Ansible Provisioner**

Inventory-defined host provisioning with multi-NIC bridge support, temporary PXE
workflows, and VM create/destroy operations.

Licensed under [Apache License 2.0](LICENSE).

## What it does

- Declares hosts, networks, disks, and uplinks in inventory
- Prepares bare-metal/hypervisor hosts (`configure-common`, `configure-hypervisor`)
- Configures firewalld from the uplink/interface schema
- Creates and destroys VMs via libvirt (Proxmox provider also present)
- Builds temporary PXE / discovery / ZTP flows (`configure-tempxe`)

## Repository layout

```text
playbooks/                 # thin tag-driven entrypoints
roles/
  configure-common/        # uplink normalization, host prep, firewalld
  configure-hypervisor/    # bridges / libvirt host prep
  configure-provisioning/  # VM create/destroy + cloud-init / PXE hooks
  configure-tempxe/        # temporary PXE container workflows
inventory/example/         # sanitized starter inventory
docs/                      # inventory model + getting started
```

## Quick start

See [docs/getting-started.md](docs/getting-started.md),
[docs/inventory-model.md](docs/inventory-model.md), and
[docs/testing-strategy.md](docs/testing-strategy.md) (VM-first lab, PXE fake-BM, network safety).

For LLM-assisted work, treat `docs/testing-strategy.md` as the testing source of truth.

```bash
ansible-galaxy collection install -r requirements.yml
pip install -r python_requirements.txt
ansible-playbook playbooks/configure-hypervisors.yml --tags prepare
ansible-playbook playbooks/provision-vms.yml --tags create --limit vm01
```

## Status

Early public extract. APIs and inventory fields may still move; the example
inventory is the contract to follow.
