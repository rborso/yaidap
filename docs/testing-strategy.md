# Testing strategy

LLM / contributor context for how YAIDAP is meant to be tested.
Prefer this over inventing a new lab topology.

## Goals

1. Prove the **inventory → host prepare → VM create/destroy** path is re-runnable.
2. Prove **multi-network uplinks** (untagged + VLAN) and **firewalld** follow inventory.
3. Prove **tempxe** can network-boot a target (usually a VM treated as bare metal).
4. Prove **bonding** inventory/config when present (VM virtio bonds for CI; physical only for soak).
5. Keep tests **safe on a flat home LAN** (do not strand SSH; do not fight the ISP router DHCP longer than needed).

Non-goals for routine testing: HA, shared storage, GPU, production hardening soak.

## Default approach: VM-first

Almost everything should be testable with VMs only:

| Concern | Method |
|---|---|
| Hypervisor prepare / bridges / VLANs | Nested KVM “hv” VM with multiple virtio NICs |
| Guest create/destroy + cloud-init | Normal libvirt guests on those bridges |
| PXE / tempxe / kickstart / ZTP | Empty guest, **PXE boot first**, treat as fake bare metal |
| Bond schema + nmcli path | Two virtio NICs bonded inside the nested hv (`mode=active-backup` is enough) |
| firewalld zones/ports | Driven from uplink `zone` / `tcp_open` / `udp_open` / `services_open` |

Physical hardware is an **occasional soak**, not the daily loop.

### Fake bare metal (primary PXE harness)

1. Create a VM with disk but **no OS**, boot order **network/PXE first**.
2. Attach it to the bridge under test (prefer lab VLAN — see network).
3. Run `configure_tempxe`, boot the VM, verify install/ZTP.
4. `destroy` / recreate for fast iteration.

This is the preferred tempxe test; real PXE firmware on iron is periodic only.

## Reference network (author’s lab shape)

Flat L1, two L3 domains:

| Network | CIDR | L2 | Role in tests |
|---|---|---|---|
| Provider / mgmt | `192.168.1.0/24` | untagged | SSH, ISP router DHCP, day-to-day access |
| Lab / internal | `172.16.10.0/24` | **VLAN 10** | OpenWrt LAN; prefer YAIDAP bridges, VMs, PXE here |

Same physical switch fabric; OpenWrt does PPPoE toward provider and serves `172.16.10.0/24` on VLAN 10.

Inventory mapping:

- `mgmt_nw` → `192.168.1.0/24`, `tag: ""`
- `lab_nw` → `172.16.10.0/24`, `tag: "10"`
- `physical_network: default_l2` for both

### Safety rules

- Keep Ansible/SSH on a NIC/address you are **not** rewriting in the first bridge experiment (e.g. onboard = SSH, USB or second virtio = YAIDAP uplink).
- Prefer tempxe DHCP/PXE on **VLAN 10 / lab_nw**, not on provider LAN.
- Historical workaround: temporarily **disable provider DHCP** while PXE-testing on `192.168.1.0/24`. Valid, but easy to forget — prefer lab VLAN when possible.
- Never leave a second DHCP server on `192.168.1.0/24` after the test.

## Suggested lab inventory roles

| Inventory host | Purpose |
|---|---|
| `hv01` | Nested or real hypervisor under test |
| `vm01` | Cloud-init guest create/destroy |
| `pxe-test01` | Empty PXE-first VM (fake BM, Rocky 9) on virt02 `192.168.1.210` |
| `pxe-test-r10` | Empty PXE-first VM (fake BM, Rocky 10) on virt02 `192.168.1.210` |
| `pxe-pve01` | Empty PXE-first VM (fake BM, Proxmox 8) on virt02 `192.168.1.210` |
| `pxe-pve9` | Empty PXE-first VM (fake BM, Proxmox 9) on virt02 `192.168.1.210` |
| `pve-guest01` / `pve-guest09` | Cloud-init guests on those PVE HVs (`provisioning_provider: proxmox`) |
| Optional physical `bm01` | Rare real NIC/PXE/bond soak |

USB NICs are fine for physical uplink/bond experiments on a spare box or laptop.

## Bonding

- **In VMs:** supported and encouraged for regression (config + failover of virtio links).
- **LACP / real switch behavior:** not proven by virtio alone; needs two physical ports + switch (or accept config-only coverage).
- Inventory already has `uplinks[].type: bond` + `members`; hypervisor role creates NM bonds. Document and test that path; do not treat bonding as “needs hardware first.”

## Tag-oriented test matrix

Run from repo root with example or a private inventory clone.

| Case | Playbook | Tags | Notes |
|---|---|---|---|
| Schema sanity | `playbooks/validate-all.yml` | `validate` | Must not apply host prep to controller |
| Discover NICs/disks/notes | `playbooks/discover-hosts.yml` (any Linux) or `check-host-details.yml` | `check_host_details` | |
| Bridges + packages + firewalld | `playbooks/configure-hypervisors.yml` | `prepare` | Limit to `hv01` |
| firewalld only | same / `configure-hosts.yml` | `configure_firewalld` | |
| Create guest | `playbooks/provision-vms.yml` | `create` | `--limit vm01` |
| Destroy guest | `playbooks/provision-vms.yml` | `destroy` | |
| Temp PXE | `playbooks/configure-tempxe.yml` | `configure_tempxe` then `tempxe_start` / `tempxe_stop` | Prefer lab VLAN; fake BM VM; always `tempxe_stop` when done |

All operational tasks use `never` + explicit tags — nothing should run without tags.

## Success criteria (MVP)

- `prepare` on hv makes expected bridges (and bond if defined) and does not lock out SSH.
- `create`/`destroy` of `vm01` is idempotent enough for repeated runs.
- Fake BM PXE VM installs or fails with a clear tempxe/inventory issue (not “wrong DHCP on provider LAN”).
- Example inventory remains sanitized; no real secrets in git.

## Out of scope / later

- Multi-hypervisor scheduling beyond `vm_location`
- Proxmox provider soak (optional)
- Full OpenWrt router role (not part of YAIDAP core)
- Kubernetes / addons

## Related docs

- [getting-started.md](getting-started.md)
- [inventory-model.md](inventory-model.md)
- Root [README.md](../README.md)
