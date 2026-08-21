# Testing strategy

How YAIDAP is tested. Prefer this over inventing a new lab topology.

## Goals

1. **Inventory → prepare → create/destroy** is re-runnable.
2. Multi-network uplinks (untagged + VLAN) and firewalld follow inventory.
3. TempXE network-boots a fake bare-metal VM.
4. Bond schema works in nested VMs (`active-backup` enough for CI).
5. Lab stays safe on a flat home LAN (no stranded SSH, no orphan DHCP on provider LAN).

Soak-only (not daily CI): physical BM PXE, LACP on real switches, GPU PT on iron.

## VM-first default

| Concern | Method |
|---|---|
| HV prepare / bridges / VLANs | Nested KVM HV with multiple virtio NICs |
| Guest create/destroy | libvirt cloud-init guests on those bridges |
| PXE / kickstart / discovery | Empty VM, PXE-first, on lab VLAN |
| Bonds | Two virtio NICs inside nested HV |
| firewalld | From uplink `zone` / `tcp_open` / `udp_open` / `services_open` |
| Proxmox | Fake-BM PXE AI + `provisioning_provider: proxmox` guests |
| GPU PT | Physical soak (`prepare_gpu_passthrough` + libvirt/Proxmox create); [gpu-passthrough.md](gpu-passthrough.md) |

Physical hardware is occasional soak, not the daily loop.

### Fake bare metal

1. VM with disk, no OS, boot order network first.
2. NIC on lab bridge (VLAN 10), not provider LAN.
3. `configure_tempxe` → `tempxe_start` → install → `tempxe_stop`.
4. `destroy` / recreate for iteration.

## Reference lab network

| Network | CIDR | L2 | Use |
|---|---|---|---|
| Provider / mgmt | `192.168.1.0/24` | untagged | SSH, router DHCP |
| Lab | `172.16.10.0/24` | VLAN 10 | Bridges, VMs, PXE |

Inventory: `mgmt_nw` (`tag: ""`), `lab_nw` (`tag: "10"`).

### Safety rules

- SSH on a NIC you are **not** rewiring in the first `prepare` run.
- PXE DHCP on **lab_nw**, not provider LAN.
- Always `tempxe_stop` when done.
- Bare-metal `prepare`: see [prepare-safety.md](prepare-safety.md).

## Tag matrix

| Case | Playbook | Tags |
|---|---|---|
| Schema | `validate-all.yml` | `validate` |
| Discover | `discover-hosts.yml` | `check_host_details` |
| Prepare | `configure-hypervisors.yml` | `prepare` |
| firewalld only | `configure-hypervisors.yml` | `configure_firewalld` |
| Create / destroy | `provision-vms.yml` | `create` / `destroy` |
| TempXE | `configure-tempxe.yml` | `configure_tempxe` → `tempxe_start` → `tempxe_stop` |

All operational tasks: `never` + explicit tags.

## Out of scope

Multi-HV scheduling beyond `vm_location`, Kubernetes, Authelia, WireGuard.
OpenWrt DynDNS / nginx reverse proxy / ACME is in-scope (`configure-router`).

## Related

- [discovery-to-create.md](discovery-to-create.md)
- [prepare-safety.md](prepare-safety.md)
- [lab-provisioning.md](lab-provisioning.md) — current BM walkthrough
- [lab-test-results.md](lab-test-results.md) — historical nested-lab notes
