# Getting started

## Install

```bash
ansible-galaxy collection install -r requirements.yml
pip install -r python_requirements.txt
```

Ansible 2.14+, SSH as `remote_user` (default `linux`, same as `cloudinit_user`
and the kickstart account unless you override them), Python `netaddr`.

Committed `ansible.cfg` enables SSH host key checking. For isolated lab networks
you may copy [ansible-lab.cfg.example](../ansible-lab.cfg.example) and set
`ANSIBLE_CONFIG`. Vault passwords are not configured by default; see
`inventory/*/group_vars/routers/vault.yml.example` for OpenWrt PPPoE.

## Main workflow

**[Discovery → inventory → create](discovery-to-create.md)** — generic path from
hardware draft to a guest VM. Concrete lab:
**[lab-provisioning.md](lab-provisioning.md)** (empty inventory → guests + GPU soak;
controller **bck**). GPU passthrough detail: **[gpu-passthrough.md](gpu-passthrough.md)**.

Before bare-metal `prepare`, read **[prepare and firewalld safety](prepare-safety.md)**.

## Hub integration (optional)

For orchestrators that parse a single `YAIDAP_RESULT=` JSON line from playbook
logs, see **[integrations/umkim.md](integrations/umkim.md)**. Integration
behavior is opt-in (`yaidap_emit_result`, composite playbooks); default
YAIDAP-only commands are unchanged.

## Inventory

Use a committed tree. `ansible.cfg` defaults to `inventory/example/` (sanitized
schema contract). `inventory/demo/` is the fictional reference lab for
[lab-provisioning.md](lab-provisioning.md).

`inventory/example/group_vars/all/all.yml` sets `cloudinit_password: CHANGE_ME`.
Replace that, plus IPs in `hypervisors.yml` / `guests.yml` and MACs in
`host_vars/`, before real hardware. Scope `storages[]` with `os:` / `hosts:`
so Rocky and Proxmox share one catalog (see [inventory-model.md](inventory-model.md)).
See `inventory/example/README.md` for trunk, dual-L1, and bond patterns.

## Common commands

Roles use `never` + explicit tags — nothing runs without `--tags`.

```bash
# Validate schema (no remote changes)
ansible-playbook playbooks/validate-all.yml --tags validate -i inventory/example

# Prepare hypervisor
ansible-playbook playbooks/configure-hypervisors.yml --tags prepare \
  -i inventory/example --limit hv01

# Create / destroy guest (cloudinit_password required)
ansible-playbook playbooks/provision-vms.yml --tags create \
  -i inventory/example --limit vm01 -e cloudinit_password='CHANGE_ME'
ansible-playbook playbooks/provision-vms.yml --tags destroy \
  -i inventory/example --limit vm01
```

## TempXE (optional)

Build → review → start (confirm) → stop. Prefer lab VLAN, not provider LAN.

```bash
ansible-playbook playbooks/configure-tempxe.yml --tags configure_tempxe \
  -i inventory/example --limit pxe-test01
ansible-playbook playbooks/configure-tempxe.yml --tags tempxe_status \
  -i inventory/example --limit pxe-test01
ansible-playbook playbooks/configure-tempxe.yml --tags tempxe_start \
  -i inventory/example --limit pxe-test01 -e tempxe_confirm=true
# ... PXE install or discovery ...
ansible-playbook playbooks/configure-tempxe.yml --tags tempxe_stop -i inventory/example
# tempxe_stop also writes PXE discovery drafts to generated/host_vars/
# Or collect without stopping:
ansible-playbook playbooks/configure-tempxe.yml --tags collect_discovery \
  -i inventory/example --limit pxe-test01
```

`configure_tempxe` builds the image and boot files; it does **not** start the
container until `tempxe_start`.

## Tags

| Tag | Playbook | Purpose |
|---|---|---|
| `check_host_details` | `discover-hosts.yml` | Hardware draft + `notes` (SSH) |
| `collect_discovery` | `configure-tempxe.yml` | PXE tarball → `generated/host_vars/` |
| `validate` | `validate-all.yml` | Schema check on controller |
| `prepare` | `configure-hypervisors.yml` | Packages, bridges, optional firewalld |
| `prepare_gpu_passthrough` | `configure-hypervisors.yml` | IOMMU / VFIO host prep ([gpu-passthrough.md](gpu-passthrough.md)) |
| `configure_firewalld` | `configure-hypervisors.yml` | Firewalld only |
| `create` / `destroy` | `provision-vms.yml` | Guest VM lifecycle |
| `configure_tempxe` | `configure-tempxe.yml` | Build tempxe artifacts |
| `tempxe_status` / `tempxe_start` / `tempxe_stop` | `configure-tempxe.yml` | Arming / run / disarm |
| `prepare` / `configure` | `configure-routers.yml` | OpenWrt DynDNS, nginx reverse proxy, ACME |

## firewalld

Off by default in roles (`configure_firewalld: false`). Example inventory
leaves it **false**; enable it only after [prepare-safety.md](prepare-safety.md).
The demo walkthrough turns it on in catalog vars with per-HV overrides.
Zones and ports come from each uplink network's `zone`, `tcp_open`,
`udp_open`, `services_open`.

## More

- [ansible-task-flow.md](ansible-task-flow.md) — role task order and tags
- [inventory-model.md](inventory-model.md) — schema reference
- [testing-strategy.md](testing-strategy.md) — VM-first lab approach
