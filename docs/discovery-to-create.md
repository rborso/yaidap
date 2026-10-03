# Discovery → inventory → create

End-to-end path from a blank or unknown host to a running guest VM.

## Overview

```text
discover hardware → edit draft → add to inventory → validate → prepare HV → create guest
```

`notes.json` also has `http_iso_nic_check`: whether each NIC chipset is in the
Proxmox HTTP-ISO initrd catalog (see [KNOWN_LIMITATIONS.md](../KNOWN_LIMITATIONS.md)).

## 1. Discover

Add the host to any inventory group with SSH access, then:

```bash
ansible-playbook -i inventory/example playbooks/discover-hosts.yml \
  --tags check_host_details --limit my-hv01
```

Output (defaults):

```text
inventory/example/generated/host_vars/<hostname>.yml
inventory/example/generated/host_vars/<hostname>.notes.json
inventory/example/generated/hosts/<hostname>.yml
```

Override the output tree:

```bash
-e check_host_details_output_dir=inventory/example/generated
```

Alternative entrypoint (hypervisors group only): `playbooks/check-host-details.yml`.
Prefer `discover-hosts.yml`.

PXE-based discovery (`tempxe_discovery.enabled: true`) uses the same collector
during Anaconda. After hosts POST their tarball, collect drafts.

By default (`tempxe_discovery.reboot_after_discovery: false`) the discovery
kickstart **does not reboot**: `%pre` blocks so Anaconda never starts a full OS
install, and the PXE kernel is started with `inst.sshd` so you can reboot on
demand from a homelab without BMC/iLO. Set `reboot_after_discovery: true` (and
optional `reboot_delay_seconds`) for the previous auto-reboot behavior. A normal
TempXE **OS install** kickstart still reboots at the end when the host is
re-armed with `install_os: true` and discovery disabled.

```bash
ansible-playbook -i inventory/example playbooks/configure-tempxe.yml \
  --tags collect_discovery --limit my-hv01
```

`tempxe_stop` runs the same collect before it removes the container. Output
matches SSH discovery (`generated/host_vars/<host>.yml` + `.notes.json`).
Raw tarballs stay in `generated/pxe-discovery/`.

## 2. Edit the draft

Open `generated/host_vars/<hostname>.yml`. Replace every `CHANGE_ME`:

| Field | Set to |
|---|---|
| `uplinks[].physical_network` | Fabric name (e.g. `default_l2`) — must match `networks[]` and guests |
| `uplinks[].networks[].network_name` | Entry from `group_vars/all` `networks` (e.g. `mgmt_nw`, `lab_nw`) |
| `networks` in `group_vars/all` | CIDR, gateway, VLAN `tag`, DNS — shared lab objects |
| `ansible_host` | Management IP in `hypervisors.yml` / `guests.yml` |
| `mac_address` | Already filled; verify against `notes.nics`. This is the stable NIC id. |
| `interface` | Discovery kernel name (hint). Do **not** treat it as required — `prepare` maps MAC → live ifname (Rocky `enp…` vs PVE `enx…`). |
| `vm_network` | `true` on HV uplinks that should become libvirt bridges |
| `configure_firewalld` | Leave `false` until bridges work; see [prepare-safety.md](prepare-safety.md) |

Use `notes.gpus[].pci` when drafting `gpu_passthrough_host.pci_devices`.

Copy the finished file to `inventory/example/host_vars/my-hv01.yml` and add the
host to `hypervisors.yml` (and `guests.yml` later).

Example topology references: `inventory/example/README.md`.

## 3. Validate

```bash
ansible-playbook playbooks/validate-all.yml --tags validate -i inventory/example
```

Fix schema errors before `prepare`.

## 4. Prepare hypervisor

```bash
ansible-playbook playbooks/configure-hypervisors.yml --tags prepare \
  -i inventory/example --limit my-hv01
```

Optional GPU host prep (reboot):

```bash
--tags prepare_gpu_passthrough,prepare
```

Read [prepare-safety.md](prepare-safety.md) before bare metal. First soak:
`-e configure_firewalld=false`.

GPU passthrough lab (Rocky 10 then Proxmox 9 on `lab-gpu01`):
[lab-provisioning.md](lab-provisioning.md) Steps 9–10, [gpu-passthrough.md](gpu-passthrough.md).

## 5. Define a guest

`inventory/example/host_vars/my-vm01.yml`:

```yaml
os: rocky-9
vm_location: my-hv01
provisioning_provider: libvirt   # or proxmox
uplinks:
  - name: n0p0
    networks:
      - network_name: mgmt_nw
        cloudinit: true
        ip: "{{ ansible_host }}"
        # ...
```

Add `my-vm01` to `guests.yml` with `ansible_host` and `vm_location`.

Set `cloudinit_password` (required for cloud-init guests, not in role defaults):

```bash
-e cloudinit_password='CHANGE_ME'    # or group_vars / vault
```

If the HV exposes the same `network_name` on multiple uplinks, set
`hypervisor_uplink` on the guest attachment.

OpenWrt lab gateway: `tempxe_openwrt_ztp.enabled` + `mode: virtualized_qcow_cloudinit`,
LAN uplink first, `cloudinit: false`, `lan.dhcp: false` while TempXE is DHCP,
optional `wan.lab_vlan`. Create with `provision-vms.yml --tags create --limit openwrt01`
(demo: also pass `-i inventory/demo/guests-openwrt.yml` — openwrt01 is not in
`guests.yml`). Do not nbd-bootstrap / destroy it while it is the live gateway.

## 6. Create (and destroy)

For Rocky libvirt pools, set `vm_location: least-utilized` (or rely on group
default) and dry-run capacity before a large batch:

```bash
ansible-playbook playbooks/plan-vm-placement.yml --tags plan \
  -i inventory/example
```

`provision-vms.yml --tags create` resolves placement on the controller (serial
per guest), writes `vm_location` into `host_vars/`, then creates VMs in
parallel.

```bash
ansible-playbook playbooks/provision-vms.yml --tags create \
  -i inventory/example --limit my-vm01 -e cloudinit_password='CHANGE_ME'

ansible-playbook playbooks/provision-vms.yml --tags destroy \
  -i inventory/example --limit my-vm01
```

## Quick reference

| Step | Playbook | Tag |
|---|---|---|
| Discover (SSH) | `discover-hosts.yml` | `check_host_details` |
| Discover (PXE) | `configure-tempxe.yml` | `collect_discovery` (also on `tempxe_stop`) |
| Validate | `validate-all.yml` | `validate` |
| Prepare HV | `configure-hypervisors.yml` | `prepare` |
| GPU host prep | `configure-hypervisors.yml` | `prepare_gpu_passthrough` |
| Plan placement | `plan-vm-placement.yml` | `plan` |
| Create guest | `provision-vms.yml` | `create` |
| Destroy guest | `provision-vms.yml` | `destroy` |

## Related

- [lab-provisioning.md](lab-provisioning.md) — **master** example lab (empty inventory → cleanup; controller bck)
- [lab-provisioning.md#appendix--pxe-troubleshooting](lab-provisioning.md#appendix--pxe-troubleshooting) — PXE → BIOS, reinstall from Proxmox, `--limit` one host
- [gpu-passthrough.md](gpu-passthrough.md) — lab-gpu01 GPU PT (see lab-provisioning.md Steps 9–10)
- [inventory-model.md](inventory-model.md) — `networks` / `uplinks` / guests
- [getting-started.md](getting-started.md) — install deps, tempxe, tags
- [prepare-safety.md](prepare-safety.md) — when `prepare` / firewalld is risky
