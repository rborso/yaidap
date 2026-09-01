# inventory/mine — lab provisioning walkthrough

Personal inventory for the **bck** controller and **virt03** hypervisor.
Networks mirror the demo lab: provider `192.168.1.0/24`, internal lab
`172.16.10.0/24`.

**Do not commit** this tree if it contains real MACs, disk serials, or keys.

## Session summary (2026-08-22)

End-to-end path exercised on this inventory:

```text
create inventory → PXE discovery (virt03) → edit host_vars → validate →
prepare (virt03) → create guest (mine-vm-rocky) → destroy guest
```

| Step | Status | Notes |
|---|---|---|
| Inventory created | Done | `inventory/mine/` from `inventory/example/` |
| PXE discovery (virt03) | Done | MAC `88:d7:f6:2c:17:3b` |
| Discovery → `host_vars` | Done | Disks, NIC, notes copied and edited |
| `validate` | Done | Schema clean |
| `prepare` (virt03) | Done | Bridge `n0p0_lab_nw`, libvirt, cloud images |
| `create` (mine-vm-rocky) | Done | Rocky 9.8 @ `172.16.10.174`, SSH verified |
| `destroy` (mine-vm-rocky) | Done | VM undefined, boot disk removed |

## Topology

```text
  provider / mgmt_nw  192.168.1.0/24     lab_nw  172.16.10.0/24
  ISP router .1                          gateway .1
  |                                      |
  bck .40 (onboard / provider)           bck .5  TempXE (USB n0p1_lab_nw)
                                         virt03 onboard .4  Rocky 9 + libvirt
```

| Host | Role | Lab IP | Provider IP | PXE MAC (onboard) |
|---|---|---|---|---|
| **bck** | Fedora controller / TempXE | `172.16.10.5` (USB) | `192.168.1.40` (onboard) | — |
| **virt03** | Rocky 9 hypervisor (libvirt) | `172.16.10.4` | — | `88:d7:f6:2c:17:3b` |

Controller **bck** must never run `prepare`.

## Inventory layout

```text
inventory/mine/
├── README.md                # this file
├── controllers.yml          # bck (ansible_connection: local)
├── hypervisors.yml          # virt03
├── guests.yml               # mine-vm-rocky (destroyed; inventory kept for re-create)
├── group_vars/all/all.yml   # networks, storages, tempxe, ssh keys
├── host_vars/
│   ├── bck.yml              # controller NICs (mgmt + lab USB)
│   ├── virt03.yml           # hypervisor (post-discovery, post-edit)
│   ├── virt03.notes.json    # raw hardware notes from PXE discovery
│   └── mine-vm-rocky.yml    # guest definition (reusable after destroy)
└── generated/               # discovery drafts (do not commit)
    ├── host_vars/
    └── pxe-discovery/
```

Always pass `-i inventory/mine` (committed `ansible.cfg` defaults to
`inventory/example`).

```bash
INV="-i inventory/mine"
```

## Shared variables (`group_vars/all/all.yml`)

| Object | Values |
|---|---|
| `mgmt_nw` | `192.168.1.0/24`, untagged, `physical_network: mgmt_access_l1` |
| `lab_nw` | `172.16.10.0/24`, VLAN tag `10` in catalog; virt03 uses `tag: ""` (untagged access) |
| `tempxe_server_ip` | `172.16.10.5` |
| `tempxe_bind_interface` | `n0p1_lab_nw` (USB lab bridge on bck) |
| `storages[]` | `local` (Rocky libvirt), `local-lvm` (Proxmox), `toshiba` (`unused` on virt03) |
| `cloudinit_user` / `cloudinit_password` | `linux` / `yaidap-lab-only` |

## virt03 hardware (PXE discovery, 2026-08-22)

Discovery archive:
`generated/pxe-discovery/20260822T104620Z__virt03__88d7f62c173b.tgz`

| Item | Value |
|---|---|
| System | ASUS GL753VE, Intel i7-7700HQ, 16 GiB RAM |
| NIC | `enp2s0` — `88:d7:f6:2c:17:3b` (Realtek r8169, `10ec:8168`) |
| Boot disk | Kingston 120G — `disk/by-id/ata-KINGSTON_SA400S37120G_50026B767904465B` |
| Extra disk | Toshiba 256G — `disk/by-id/ata-TOSHIBA_THNSNJ256G8NU_45KB3082KFJX` (`storages.toshiba`, `type: unused`) |
| GPU | NVIDIA GTX 1050 Ti Mobile (`0000:01:00.0`) — not configured for passthrough |

Full detail: `host_vars/virt03.notes.json`.

---

## Workflow — step by step

### 1. Create inventory

```bash
cd /path/to/yaidap
cp -a inventory/example inventory/mine
# Edit group_vars, controllers.yml, hypervisors.yml, guests.yml, host_vars/
```

### 2. Discovery stub for virt03

Initial `host_vars/virt03.yml` had only the known PXE MAC and
`tempxe_discovery.enabled: true` (pattern:
`inventory/demo/examples/01-discovery/host_vars/virt03.yml`).

### 3. Validate

```bash
ansible-playbook playbooks/validate-all.yml --tags validate $INV
```

### 4. TempXE discovery

```bash
sudo firewall-cmd --zone=FedoraServer \
  --add-port=67/udp --add-port=69/udp --add-port=18080/tcp

ansible-playbook playbooks/configure-tempxe.yml --tags configure_tempxe \
  $INV --limit virt03 --connection local

ansible-playbook playbooks/configure-tempxe.yml --tags tempxe_start \
  $INV --limit virt03 --connection local -e tempxe_confirm=true

# One-shot UEFI IPv4 network boot (Boot0003 on virt03)
ssh linux@172.16.10.4 'sudo efibootmgr -n 0003 && sudo systemctl reboot'

# Wait for tarball under generated/pxe-discovery/, then:
ansible-playbook playbooks/configure-tempxe.yml --tags collect_discovery \
  $INV --limit virt03 --connection local

ansible-playbook playbooks/configure-tempxe.yml --tags tempxe_stop \
  $INV --limit virt03 --connection local

sudo firewall-cmd --zone=FedoraServer \
  --remove-port=67/udp --remove-port=69/udp --remove-port=18080/tcp
```

### 5. Copy and edit discovery draft

```bash
cp inventory/mine/generated/host_vars/virt03.yml inventory/mine/host_vars/virt03.yml
cp inventory/mine/generated/host_vars/virt03.notes.json inventory/mine/host_vars/virt03.notes.json
```

Fields set in `host_vars/virt03.yml`:

| Field | Value |
|---|---|
| `os` | `rocky-9` |
| `uplinks[].physical_network` | `lab_access_l1` |
| `uplinks[].networks[].network_name` | `lab_nw` |
| `uplinks[].networks[].pxe` | `true` |
| `uplinks[].networks[].vm_network` | `true` |
| `uplinks[].networks[].bridge_name` | `n0p0_lab_nw` |
| `tempxe_discovery.enabled` | `false` |
| `install_os` | `false` |

### 6. Prepare hypervisor

```bash
ansible-playbook playbooks/validate-all.yml --tags validate $INV

ansible-playbook playbooks/configure-hypervisors.yml --tags prepare \
  $INV --limit virt03 -e configure_firewalld=false
```

**Result:**

- Bridge `n0p0_lab_nw` on `172.16.10.4/24` (NM: `bridge-n0p0_lab_nw`)
- `libvirtd` active; Rocky GenericCloud images in `/opt/local/`
- Toshiba disk left untouched (`storages.toshiba.type: unused`)
- firewalld skipped (`configure_firewalld=false`)

Verify:

```bash
ssh linux@172.16.10.4 'ip -br addr; nmcli con show --active; virsh list --all'
```

### 7. Guest lifecycle — `mine-vm-rocky`

Guest definition: `host_vars/mine-vm-rocky.yml`  
Inventory entry: `guests.yml` → `172.16.10.174` on `virt03`

| Field | Value |
|---|---|
| Hostname | `mine-vm-rocky` |
| Hypervisor | `virt03` |
| Lab IP | `172.16.10.174` |
| OS | Rocky Linux 9.8 (libvirt cloud-init) |
| MAC | `52:54:00:de:03:01` |
| User / password | `linux` / `yaidap-lab-only` |
| Disk | 15 GiB qcow2 on `storages.local` (`/opt/local`) |

#### Create

```bash
ansible-playbook playbooks/validate-all.yml --tags validate $INV

ansible-playbook playbooks/provision-vms.yml --tags create \
  $INV --limit mine-vm-rocky -e cloudinit_password='yaidap-lab-only'
```

Verified after create:

```bash
ssh linux@172.16.10.174 'hostname; head -3 /etc/os-release'
# mine-vm-rocky / Rocky Linux 9.8
```

#### Destroy

```bash
ansible-playbook playbooks/provision-vms.yml --tags destroy \
  $INV --limit mine-vm-rocky
```

Verified after destroy (2026-08-22):

- `172.16.10.174` no longer responds to ping
- `virsh list --all` on virt03 is empty
- Guest qcow2 removed from hypervisor storage

The guest inventory files (`host_vars/mine-vm-rocky.yml`, `guests.yml` entry)
are kept so you can re-create with the same `create` command.

#### Re-create

```bash
ansible-playbook playbooks/provision-vms.yml --tags create \
  $INV --limit mine-vm-rocky -e cloudinit_password='yaidap-lab-only'
```

---

## Optional next steps

### Enable firewalld (after bridges are stable)

```bash
ansible-playbook playbooks/configure-hypervisors.yml --tags configure_firewalld \
  $INV --limit virt03
```

Read [docs/prepare-safety.md](../../docs/prepare-safety.md) first.

### OS reinstall via TempXE

Copy `inventory/demo/examples/02-install/host_vars/virt03.yml` as a template,
set `install_os: true`, and follow [docs/lab-provisioning.md](../../docs/lab-provisioning.md)
Step 6.

### Add another guest

1. Copy `host_vars/mine-vm-rocky.yml` → `host_vars/<new-guest>.yml`
2. Change `ansible_host`, `mac_address`, and any sizing
3. Add to `guests.yml`
4. `validate` → `create`

---

## Quick reference

| Step | Playbook | Tag |
|---|---|---|
| Validate | `validate-all.yml` | `validate` |
| Discover (PXE) | `configure-tempxe.yml` | `configure_tempxe` → `tempxe_start` → `collect_discovery` → `tempxe_stop` |
| Prepare HV | `configure-hypervisors.yml` | `prepare` |
| Create guest | `provision-vms.yml` | `create` |
| Destroy guest | `provision-vms.yml` | `destroy` |

## Related docs

- [discovery-to-create.md](../../docs/discovery-to-create.md)
- [inventory-model.md](../../docs/inventory-model.md)
- [prepare-safety.md](../../docs/prepare-safety.md)
- [lab-provisioning.md](../../docs/lab-provisioning.md) — full multi-host demo
