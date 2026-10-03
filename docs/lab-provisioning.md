# Lab provisioning — example walkthrough

Copy-paste walkthrough from an **empty inventory** through PXE discovery, OS
install, hypervisor `prepare`, demo guest VMs, **lab-gpu01** discovery and GPU
passthrough soak (both HV OS orders), and unified VM cleanup.

Run all playbooks **on bck** (Fedora). Never `prepare` bck. Inventory tree:
[`inventory/demo/`](../inventory/demo/). Phase YAML:
[`inventory/demo/examples/`](../inventory/demo/examples/).

Schema and tags: [discovery-to-create.md](discovery-to-create.md),
[inventory-model.md](inventory-model.md),
[prepare-safety.md](prepare-safety.md),
[KNOWN_LIMITATIONS.md](../KNOWN_LIMITATIONS.md).

```bash
# from the repository root
INV="-i inventory/demo"
# ansible.cfg defaults to inventory/example — always pass -i inventory/demo.
```

---

## Overview

```text
 Step 0   Lab networks and machines
 Step 1   Empty inventory (copy example, strip tutorial hosts)
 Step 2   Shared group_vars + hypervisors + controllers
 Step 3   Discovery host_vars (PXE MAC only)
 Step 4   TempXE discovery on virt01–03; collect notes.json
 Step 5   Copy generated host_vars; edit every field listed below
 Step 6   OS install: virt01 proxmox-9, virt02 rocky-10, virt03 rocky-9
 Step 7   prepare hypervisors (bridges for guests)
 Step 8   Create 4 demo guests (2 on virt01, 2 on virt02)
 Step 9   lab-gpu01 PXE discovery; merge install host_vars
 Step 10  lab-gpu01 GPU soak (Rocky 10 and/or Proxmox 9 paths)
 Step 11  Cleanup — destroy all demo + GPU guests
```

```mermaid
flowchart LR
  provider["mgmt_nw 192.168.1.0/24"]
  lab["lab_nw 172.16.10.0/24"]
  bck["bck controller"]
  v01["virt01"]
  v02["virt02"]
  v03["virt03"]
  gpu["lab-gpu01"]
  provider --> bck
  provider --> v01
  provider --> v02
  lab --> bck
  lab --> v01
  lab --> v02
  lab --> v03
  lab --> gpu
```

```text
  provider / mgmt_nw  192.168.1.0/24     lab_nw  172.16.10.0/24
  ISP router .1                          gateway .1
  |                                      |
  |  USB                                 |  onboard (PXE)
  |                                      |
  bck .10 (onboard / provider)           bck .5  TempXE (USB n0p1_lab_nw)
  virt01 USB .2                          virt01 onboard .2   → PVE 9
  virt02 USB .3                          virt02 onboard .3   → Rocky 10
  (virt03 has no USB)                    virt03 onboard .4   → Rocky 9
                                         lab-gpu01 onboard .7 → GPU PT soak
```

---

## Step 0 — Lab topology

Two L3 networks, two L1 fabrics. PXE never runs on the provider LAN.

| Inventory name | CIDR | L1 | Gateway | This walkthrough |
|---|---|---|---|---|
| `mgmt_nw` (provider) | `192.168.1.0/24` | USB on virt01/virt02; bck onboard | `192.168.1.1` | ISP / day-to-day SSH. Router DHCP. **Not** TempXE L2. |
| `lab_nw` (internal) | `172.16.10.0/24` | Onboard on virt01–03 + lab-gpu01; bck USB | `172.16.10.1` | Homelab switch, untagged. PXE here. HV default route. |

`networks[].tag: "10"` on `lab_nw` is for hosts that reach lab as a VLAN on a
**mgmt trunk**. Dual-L1 HVs override with `tag: ""` on the onboard attachment
(untagged lab access).

| Host | NICs | After install | Lab | Provider | PXE MAC (onboard) |
|---|---|---|---|---|---|
| **bck** | onboard provider, USB lab | Fedora controller | `.5` (USB) | `.10` (onboard) | — |
| **virt01** | onboard + USB | Proxmox VE 9 | `.2` | `.2` (USB) | `52:54:00:10:01:01` |
| **virt02** | onboard + USB | Rocky 10 + libvirt | `.3` | `.3` (USB) | `52:54:00:10:03:01` |
| **virt03** | onboard only | Rocky 9 + libvirt | `.4` | — | `52:54:00:10:04:01` |
| **lab-gpu01** | onboard only | Rocky 10 or PVE 9 (soak) | `.7` | — | `52:54:00:10:07:01` |

**Demo guests** (Step 8): none on virt03.

| Guest | HV | Guest OS | Provider | Lab IP |
|---|---|---|---|---|
| `demo-vm-pve` | virt01 | Rocky 9 | Proxmox | `.171` |
| `demo-vm-pve10` | virt01 | Rocky 10 | Proxmox | `.173` |
| `demo-vm-rocky` | virt02 | Rocky 9 | libvirt | `.170` |
| `demo-vm-rocky10` | virt02 | Rocky 10 | libvirt | `.172` |

**GPU guests** (Step 10): one at a time on lab-gpu01.

| Guest | HV | Guest OS | Provider | Lab IP |
|---|---|---|---|---|
| `gpu-pt-vm01` | lab-gpu01 | Rocky 10 | libvirt | `.178` |
| `gpu-pt-pve01` | lab-gpu01 | Rocky 10 | Proxmox VMID 100 | `.179` |

**bck TempXE bind:** `tempxe_server_ip: 172.16.10.5`,
`tempxe_bind_interface: n0p1_lab_nw`, `tempxe_dhcp_mode: server`,
`tempxe_dhcp_deny_unknown_clients: true`. HTTP/TFTP/API stay on `.5` so
provider-NIC HTTP on `192.168.1.10:80` is untouched.

**virt01** is a laptop: it may suspend during Anaconda/PVE AI (installer has no
target logind yet). WOL the onboard MAC; lid-closed install often needs a
physical wake. After first boot / `prepare`, `HandleLidSwitch=ignore` so the
lid can stay closed.

**lab-gpu01** is BIOS (`legacy: true`). First PXE after a disk wipe may need
**F12** network boot; later cycles often PXE without it.

---

## Step 1 — Empty inventory

```bash
# If inventory/demo already exists, rename it first. This walkthrough assumes a clean tree.
cp -a inventory/example inventory/demo

rm -f inventory/demo/host_vars/hv-dual-l1.yml \
      inventory/demo/host_vars/hv-bond.yml \
      inventory/demo/host_vars/vm-lab-*.yml \
      inventory/demo/host_vars/vm-bond.yml \
      inventory/demo/host_vars/vm01.yml \
      inventory/demo/host_vars/hv01.yml
```

`inventory/example/` is the schema contract. `inventory/demo/` is the editable
lab copy. Do not commit secrets into `example/`.

Create the controller inventory (example has none):

```yaml
# inventory/demo/controllers.yml
---
controllers:
  hosts:
    bck:
      ansible_host: 172.16.10.5
      ansible_connection: local
```

Replace `hypervisors.yml` and `guests.yml` with:

```yaml
# inventory/demo/hypervisors.yml
# Walkthrough HVs — add lab-gpu01 before Step 9 if not present yet.
---
hypervisors:
  hosts:
    virt01:
      ansible_host: 172.16.10.2
    virt02:
      ansible_host: 172.16.10.3
    virt03:
      ansible_host: 172.16.10.4
    lab-gpu01:
      ansible_host: 172.16.10.7
```

```yaml
# inventory/demo/guests.yml  (guests filled in Step 8 / Step 10)
---
guests:
  hosts: {}

external:
  hosts:
    bck:
      ansible_host: 192.168.1.10
```

On bck:

```bash
ansible-galaxy collection install -r requirements.yml
pip install -r python_requirements.txt
```

---

## Step 2 — Shared `group_vars/all/all.yml`

Edit `inventory/demo/group_vars/all/all.yml`. Keep `networks[]` / `storages[]`
as lists of unique names. Values for this lab:

| Field | Value | Why |
|---|---|---|
| `domain` | `example.lab` | FQDN suffix |
| `legacy` | `false` | UEFI GRUB on virt01–03 |
| `ssh_pubkey` | controller public key | Kickstart / PVE `root-ssh-keys` |
| `ssh_pubkeys` | extra keys (bck ed25519) | Appended in kickstart `%post` and PVE answer |
| `cloudinit_user` / `cloudinit_password` | `linux` / `CHANGE_ME` | Guest cloud-init |
| `configure_firewalld` | `true` in catalog; **`false` on each HV host_vars** until bridges work | [prepare-safety.md](prepare-safety.md) |
| `tempxe_dhcp_mode` | `server` | TempXE leases lab `.100–.199` during the PXE window |
| `tempxe_dhcp_deny_unknown_clients` | `true` | Only inventory MACs |
| `tempxe_server_ip` | `172.16.10.5` | Lab address of bck |
| `tempxe_bind_interface` | `n0p1_lab_nw` | Do not bind the provider NIC |
| `tempxe_network_name` | `lab_nw` | PXE segment |
| `tempxe_build_threads` / `jobs` / `cpus` | `1` / `1` / `"0,1"` | bck is a shared 4-thread host |
| `check_host_details_output_dir` | `{{ playbook_dir }}/../inventory/demo/generated` | Discovery drafts |
| `dns` | `172.16.10.1` | Lab DNS |

`networks[]`: `mgmt_nw` `192.168.1.0/24` (`physical_network: mgmt_access_l1`,
catalog `default_route: true`); `lab_nw` `172.16.10.0/24` tag `10`
(`physical_network: default_l2`, catalog `default_route: false`). HVs override
lab `default_route: true` on the onboard attachment. Do not `prepare` bck
(provider stays the default route on onboard `.10`).

`storages[]` for this walkthrough:

```yaml
storages:
  - name: local
    type: local
    shared: false
    path: /opt/local
    os: [rocky, fedora]
  - name: local-lvm
    type: lvmthin
    builtin: true
    os: [proxmox]
  - name: toshiba
    type: unused
    disk: disk1
    hosts: [virt03]
```

```bash
ansible-playbook playbooks/validate-all.yml --tags validate $INV
```

---

## Step 3 — Discovery host_vars (virt01–03)

TempXE needs the **onboard PXE MAC** before the first boot. USB MACs can stay
`CHANGE_ME` until `notes.json` (`pxe: false` so they are not armed). Copy the
stubs:

```bash
cp inventory/demo/examples/01-discovery/host_vars/virt0{1,2,3}.yml \
   inventory/demo/host_vars/
```

Each stub has:

- onboard `mac_address`, `pxe: true` on `lab_nw` only, intended lab IP
- virt01/virt02 USB uplink with `mac_address: CHANGE_ME`, `pxe: false`, `mgmt_nw`
- `tempxe_discovery.enabled: true`
- **`install_os: true`** (or pass `-e install_os=true` on TempXE runs) — arms the
  PXE menu only. Discovery kickstart does **not** wipe disks. Without `install_os`,
  GRUB defaults to local disk.
- `vm_network: false` (no bridges yet)
- virt03: one uplink (no USB)

---

## Step 4 — PXE discovery (virt01–03)

`--connection local` so the play does not SSH to boxes that are still blank or
asleep. `--limit` the three HVs so DHCP `hosts/*.cfg` does not include anyone
else.

```bash
sudo firewall-cmd --zone=FedoraServer --add-port=67/udp --add-port=69/udp --add-port=18080/tcp

ansible-playbook playbooks/configure-tempxe.yml --tags configure_tempxe \
  $INV --limit virt01,virt02,virt03 --connection local

ansible-playbook playbooks/configure-tempxe.yml --tags tempxe_start \
  $INV --limit virt01,virt02,virt03 --connection local -e tempxe_confirm=true
```

Confirm the arming report: **DISCOVERY** MACs only (the three onboard addresses
from Step 0), not a reinstall of some other host. Provider HTTP on
`http://192.168.1.10/` must still answer. TempXE HTTP is `http://172.16.10.5/`.

One-shot UEFI IPv4 on **onboard**, then reboot. If the host already has SSH:

```bash
ssh linux@172.16.10.2 'sudo efibootmgr -v'   # pick Boot#### for onboard IPv4
ssh linux@172.16.10.2 'sudo efibootmgr -n 00XX && sudo systemctl reboot'
```

Repeat for virt02 / virt03 (or F12 network boot onboard). virt01 may need the
lid open; WOL: `sudo ether-wake -i n0p1_lab_nw 52:54:00:10:01:01`.

Discovery defaults to **no auto-reboot** (`tempxe_discovery.reboot_after_discovery:
false`): the host stays in the Anaconda live environment with `inst.sshd` until
you reboot manually (console or SSH). That avoids cycling bare metal without
BMC. Set `reboot_after_discovery: true` on a host if you want the old
sleep-and-reboot behavior.

Wait until each MAC has a tarball under `inventory/demo/generated/pxe-discovery/`,
then:

```bash
ansible-playbook playbooks/configure-tempxe.yml --tags collect_discovery \
  $INV --limit virt01,virt02,virt03 --connection local

ansible-playbook playbooks/configure-tempxe.yml --tags tempxe_stop \
  $INV --limit virt01,virt02,virt03 --connection local

sudo firewall-cmd --zone=FedoraServer --remove-port=67/udp --remove-port=69/udp --remove-port=18080/tcp
```

`tempxe_stop` also collects. Set `tempxe_discovery.enabled: false` on all three.
Keep `install_os: false` in host_vars (or rely on `-e install_os=true` only during
install — see Step 6).

Read `inventory/demo/generated/host_vars/virt0N.notes.json`: NICs (MAC, iface,
PCI), disks (`inventory_disk`, kernel name, size), `http_iso_nic_check` for
Proxmox HTTP-ISO.

---

## Step 5 — Copy generated drafts and edit (virt01–03)

```bash
cp inventory/demo/generated/host_vars/virt01.yml inventory/demo/host_vars/virt01.yml
cp inventory/demo/generated/host_vars/virt02.yml inventory/demo/host_vars/virt02.yml
cp inventory/demo/generated/host_vars/virt03.yml inventory/demo/host_vars/virt03.yml
```

Use `notes.json` as the source of truth. Then align with
[`examples/02-install/host_vars/`](../inventory/demo/examples/02-install/host_vars/).
Do not leave `CHANGE_ME`.

### Copy from notes (do not invent)

| Inventory field | `notes.json` / generated comment |
|---|---|
| `disks[].disk` | `inventory_disk` (`disk/by-id/...`) |
| `disks[].size` | size in GiB from bytes |
| `disks[].bootdisk` | one `true` (the disk you will install to) |
| virt01 `proxmox_ai.disk_list` | **kernel name** (`nvme0n1`), not by-id |
| `uplinks[].mac_address` | `nics[].mac_address` (keep lowercase with colons). **Required.** `prepare` binds the live kernel ifname from this MAC. |
| `uplinks[].interface` | Optional hint from discovery; ignored at prepare when MAC is set (USB names change Rocky → Proxmox). |
| virt01/virt02 USB uplink | second NIC in notes; replace `CHANGE_ME`; `pxe: false`, `network_name: mgmt_nw` |
| virt03 USB uplink | **delete** if generated — this host is onboard only |

Ignore provider DHCP leftovers (`.209`, `.203`, `.225`). Inventory IPs are
lab `.2/.3/.4` and USB `.2/.3`.

Generated drafts often set `zone: external`, `pxe: false`, `vm_network: false`,
`physical_network: CHANGE_ME`, `network_name: CHANGE_ME`. Replace those
deliberately (next table). Extra virt03 disk stays in `disks[]`; catalog
`storages[].name: toshiba` / `type: unused` so `prepare` does not wipe it.

### Operator choices (this example)

**Every HV:**

| Field | Value |
|---|---|
| `install_os` | `false` in committed host_vars; use `-e install_os=true` for install runs (Step 6) |
| `tempxe_discovery.enabled` | `false` |
| `legacy` | `false` |
| `configure_firewalld` | `false` |
| `allow_management_nic_rewire` | `true` |
| `vm_network` | `true` on HV attachments that will be bridges |
| `pxe` | `true` **only** on lab/onboard |
| `default_route` | `true` on lab; `false` on USB |
| `tag` | `""` on onboard lab (untagged access) |

**Per host:**

| Host | `os` | Provider after install | Also set |
|---|---|---|---|
| virt01 | `proxmox-9` | Proxmox | `proxmox_ai.enabled: true`, `network_source: from-answer`, `embed_iso_in_initrd: false` (HTTP ISO; do not embed on ≤16 GiB RAM), `root_password: CHANGE_ME`, `fqdn: virt01.example.lab`, `ansible_user: root`, `ansible_python_interpreter: /usr/bin/python3`, `proxmox_bridge_map` `lab_nw: vmbr0` `mgmt_nw: vmbr1`, `bridge_name` `vmbr0` / `vmbr1`, tcp `22`+`8006` (+ VNC range on lab) |
| virt02 | `rocky-10` | libvirt | `bridge_name` `n0p0_lab_nw` / `n0p1_mgmt_nw`. USB `mac_address` / `interface` from **this** discovery (rewired). |
| virt03 | `rocky-9` | libvirt | Single uplink, `bridge_name: n0p0_lab_nw`. No `proxmox_ai`. |

```bash
ansible-playbook playbooks/validate-all.yml --tags validate $INV
```

---

## Step 6 — OS install via TempXE (virt01–03)

Same container lifecycle as discovery. **`--limit` one host at a time** so
aggregated `hosts/*.cfg` cannot PXE-install a neighbour.

Runtime ports again (`67/udp`, `69/udp`, `18080/tcp`). Rocky and Proxmox
initrd are too large for TFTP; GRUB loads initrd over HTTP
([`KNOWN_LIMITATIONS.md`](../KNOWN_LIMITATIONS.md)). virt01 onboard is `e1000e`
(in the HTTP-ISO NIC catalog).

### `install_os` one-shot pattern

After the first install, keep **`install_os: false`** in committed `host_vars`
(safe default — accidental `tempxe_start` does not arm reinstall). For each
one-time install or reinstall, pass **` -e install_os=true`** on `configure_tempxe`
and `tempxe_start`. Extra vars override inventory; the arming report reflects
that.

Discovery still needs `install_os` armed (stub `install_os: true` or
`-e install_os=true`); `tempxe_discovery` and `install_os` are separate knobs.

### Install order

**virt03 Rocky 9 → virt02 Rocky 10 → virt01 PVE 9** (reduces neighbour PXE risk).

```bash
# Example: virt03 Rocky 9 only
cp inventory/demo/examples/02-install/host_vars/virt03.yml \
   inventory/demo/host_vars/virt03.yml
# disks / interface / MAC already corrected from notes in Step 5

ansible-playbook playbooks/configure-tempxe.yml --tags configure_tempxe \
  $INV --limit virt03 --connection local -e install_os=true
ansible-playbook playbooks/configure-tempxe.yml --tags tempxe_start \
  $INV --limit virt03 --connection local -e tempxe_confirm=true -e install_os=true
```

Arming report must say **REINSTALL** (or kickstart) for that host only. PXE-boot
onboard, wait for install, then SSH:

```bash
ssh root@172.16.10.2  pveversion          # virt01 Proxmox VE 9
ssh linux@172.16.10.3 cat /etc/os-release # virt02 Rocky 10
ssh linux@172.16.10.4 cat /etc/os-release # virt03 Rocky 9
```

USB on virt01/virt02 may still be provider DHCP until `prepare`. Lab static
`.2/.3/.4` is the Ansible path (`hypervisors.yml`).

```bash
ansible-playbook playbooks/configure-tempxe.yml --tags tempxe_stop \
  $INV --limit virt03 --connection local
sudo firewall-cmd --zone=FedoraServer --remove-port=67/udp --remove-port=69/udp --remove-port=18080/tcp
```

Repeat for virt02 (`rocky-10`) and virt01 (`proxmox-9`). virt01 may need WOL
through the installer.

### Reinstall from an existing OS (e.g. Proxmox on virt02 / virt03)

The walkthrough order (virt03 → virt02 → virt01) assumes disks may already run
PVE from a prior soak. Disk boot and stale UEFI entries win over PXE unless you
prep **before** `tempxe_start` and reboot:

```bash
# On the HV while old OS still has SSH (example virt03 @ .4)
ssh root@172.16.10.4 'efibootmgr -v'
# Delete the Proxmox shim entry (Boot#### varies — pick EFI\proxmox\shimx64.efi)
ssh root@172.16.10.4 'efibootmgr -b 0003 -B'
# Network-first order; one-shot PXE on the onboard IPv4 entry (Realtek on virt03)
ssh root@172.16.10.4 'efibootmgr -o 0002,0000 && efibootmgr -n 0002 && reboot'
```

Arm TempXE with **`--limit` that host only** and **` -e install_os=true`** first.
Boot **UEFI IPv4 Network** on the **onboard** NIC (virt03: Realtek, MAC
`52:54:00:10:04:01`). If the box loops into firmware setup instead of Anaconda,
see [Appendix — PXE troubleshooting](#appendix--pxe-troubleshooting).

Monitor from bck:

```bash
sudo podman exec pxe-server tail -f /var/log/httpd/access_log
inventory/demo/logs/wait-virt03-rocky9-from-pve.sh   # SSH + ks-post + boot_id
```

After reinstall, `ssh-keygen -R 172.16.10.4` on the controller if SSH warns about
changed host keys. Wait scripts use `StrictHostKeyChecking=no` for that reason.

---

## Step 7 — `prepare` hypervisors (virt01–03)

Guests need HV bridges (`n0p0_lab_nw` / `vmbr0`). First soak with firewalld
off. One host per run. Never `--limit bck`. Read
[prepare-safety.md](prepare-safety.md) (SSH on a NIC you are bridging).

```bash
ansible-playbook playbooks/configure-hypervisors.yml --tags prepare \
  $INV --limit virt02 -e configure_firewalld=false

ansible-playbook playbooks/configure-hypervisors.yml --tags prepare \
  $INV --limit virt03 -e configure_firewalld=false

ansible-playbook playbooks/configure-hypervisors.yml --tags prepare \
  $INV --limit virt01 -e configure_firewalld=false
```

Order: Rocky libvirt first (virt02, virt03), then virt01 (ifupdown `vmbr*`).
Expect:

- virt02: `n0p0_lab_nw` `.3`, `n0p1_mgmt_nw` `.3`
- virt03: `n0p0_lab_nw` `.4` only
- virt01: `vmbr0` `.2` (default via `172.16.10.1`), `vmbr1` `.2` (no gateway)

SSH after prepare: `linux@172.16.10.{3,4}`, `root@172.16.10.2`.

---

## Step 8 — Create four demo guests

```bash
cp inventory/demo/examples/03-guests/guests.yml inventory/demo/guests.yml
cp inventory/demo/examples/03-guests/host_vars/demo-vm-*.yml \
   inventory/demo/host_vars/
```

| Guest | `vm_location` | Provider | `os` | Storage | Bridge | Extra |
|---|---|---|---|---|---|---|
| `demo-vm-rocky` | virt02 | libvirt | `rocky-9` | `local` | `n0p0_lab_nw` | `tag: ""`, `default_route: true` |
| `demo-vm-rocky10` | virt02 | libvirt | `rocky-10` | `local` | `n0p0_lab_nw` | same |
| `demo-vm-pve` | virt01 | proxmox | `rocky-9` | `local-lvm` | `vmbr0` | `proxmox_vm_id: 100` |
| `demo-vm-pve10` | virt01 | proxmox | `rocky-10` | `local-lvm` | `vmbr0` | `proxmox_vm_id: 101` |

Catalog `lab_nw` has `tag: "10"` and `default_route: false`. Dual-L1 lab is
**untagged**, so guests set `tag: ""`. Set `default_route: true` on the lab NIC
(only uplink) so cloud-init writes a gateway — Jinja `default` does not replace
YAML `null`. Pin Proxmox VMIDs; `nextid` races if two PVE guests create at once.

```bash
ansible-playbook playbooks/validate-all.yml --tags validate $INV

ansible-playbook playbooks/provision-vms.yml --tags create $INV \
  --limit demo-vm-rocky,demo-vm-rocky10,demo-vm-pve,demo-vm-pve10 \
  --forks 1
```

`cloudinit_password` comes from group_vars. virt01 create runs as
`ansible_user: root` on the HV. `--forks 1` serializes Proxmox `nextid`.

---

## Step 9 — lab-gpu01 PXE discovery

Hardware: 6-core desktop, 32 GiB, GTX 1650 `10de:1f82` + audio
`10de:10fa`, 120 GiB SATA SSD. Single NIC, BIOS (`legacy: true`). Lab IP
only (no USB). Phase install YAML:
[`examples/04-gpu-pt/`](../inventory/demo/examples/04-gpu-pt/).

Copy the discovery stub (no `gpu_passthrough_host` yet):

```bash
cp inventory/demo/examples/01-discovery/host_vars/lab-gpu01.yml \
   inventory/demo/host_vars/lab-gpu01.yml
```

Same TempXE cycle as Step 4, but **`--limit lab-gpu01`**:

```bash
sudo firewall-cmd --zone=FedoraServer --add-port=67/udp --add-port=69/udp --add-port=18080/tcp

ansible-playbook playbooks/configure-tempxe.yml --tags configure_tempxe \
  $INV --limit lab-gpu01 --connection local

ansible-playbook playbooks/configure-tempxe.yml --tags tempxe_start \
  $INV --limit lab-gpu01 --connection local -e tempxe_confirm=true
# PXE-boot onboard (F12 if needed), wait for tarball
ansible-playbook playbooks/configure-tempxe.yml --tags collect_discovery \
  $INV --limit lab-gpu01 --connection local
ansible-playbook playbooks/configure-tempxe.yml --tags tempxe_stop \
  $INV --limit lab-gpu01 --connection local

sudo firewall-cmd --zone=FedoraServer --remove-port=67/udp --remove-port=69/udp --remove-port=18080/tcp
```

Read `inventory/demo/generated/host_vars/lab-gpu01.notes.json`: confirm GPU PCI
`10de:1f82` / `10de:10fa`, disk by-id, NIC MAC. Copy generated draft and merge
operator choices from `examples/04-gpu-pt/host_vars/lab-gpu01-rocky10.yml` or
`lab-gpu01-proxmox9.yml` depending on which soak path you run first (Step 10).

Host GPU bind for install-phase `host_vars` (`gpu_passthrough_host`):

```yaml
gpu_passthrough_host:
  enabled: true
  reboot_allowed: true
  disable_nvidia_host_driver: true
  auto_detect: false
  include_audio_function: true
  kernel_args: [intel_iommu=on, iommu=pt]
  pci_devices: ["0000:01:00.0", "0000:01:00.1"]
  vfio_device_ids: ["10de:1f82", "10de:10fa"]
```

Set `tempxe_discovery.enabled: false` before OS install.

---

## Step 10 — lab-gpu01 GPU passthrough soak

Merge GPU guests into `guests.yml`:

```bash
# Append hosts from inventory/demo/examples/04-gpu-pt/guests.yml
```

The GPU can be in **one** guest at a time. **Destroy** the running GPU guest
before reinstalling the HV OS.

| Phase | Playbook | Tags / extras |
|---|---|---|
| TempXE install | `configure-tempxe.yml` | `configure_tempxe`, `tempxe_start` (`-e tempxe_confirm=true`, `-e install_os=true`), `tempxe_stop` |
| HV prepare + VFIO | `configure-hypervisors.yml` | `prepare,prepare_gpu_passthrough`, `-e configure_firewalld=false` |
| GPU guest create | `provision-vms.yml` | `create`, `--limit gpu-pt-vm01` or `gpu-pt-pve01` |
| In-guest pass bar | manual | `kernel-modules` + reboot; `lspci -nnk` nouveau / snd_hda_intel |
| Guest destroy before HV reinstall | `provision-vms.yml` | `destroy` |

In-guest check (Rocky cloud images ship `kernel-modules-core` only):

```bash
ssh linux@172.16.10.178 'sudo dnf install -y kernel-modules pciutils && sudo reboot'
# after SSH returns:
ssh linux@172.16.10.178 'lspci -nnk -s 01:00.0; lspci -nnk -s 02:00.0'
```

PVE cloud-init `qm --sshkeys` uses inventory `ssh_pubkey` only (not
`ssh_pubkeys`). See [KNOWN_LIMITATIONS.md](../KNOWN_LIMITATIONS.md).

Do **not** reinstall virt01–03 for this soak.

### Path A — Tested on lab (logs `80`–`94` in `inventory/demo/logs/`)

**Rocky 10 HV → libvirt guest → destroy → PVE 9 HV → Proxmox guest**

```bash
# A1 — Rocky 10 + libvirt
cp inventory/demo/examples/04-gpu-pt/host_vars/lab-gpu01-rocky10.yml \
   inventory/demo/host_vars/lab-gpu01.yml
# merge disk/MAC from discovery notes if needed

sudo firewall-cmd --zone=FedoraServer --add-port=67/udp --add-port=69/udp --add-port=18080/tcp
ansible-playbook playbooks/configure-tempxe.yml --tags configure_tempxe \
  $INV --limit lab-gpu01 --connection local -e install_os=true
ansible-playbook playbooks/configure-tempxe.yml --tags tempxe_start \
  $INV --limit lab-gpu01 --connection local -e tempxe_confirm=true -e install_os=true
ssh linux@172.16.10.7 'cat /etc/os-release'
ansible-playbook playbooks/configure-tempxe.yml --tags tempxe_stop \
  $INV --limit lab-gpu01 --connection local
sudo firewall-cmd --zone=FedoraServer --remove-port=67/udp --remove-port=69/udp --remove-port=18080/tcp

ansible-playbook playbooks/configure-hypervisors.yml \
  --tags prepare,prepare_gpu_passthrough \
  $INV --limit lab-gpu01 -e configure_firewalld=false

cp inventory/demo/examples/04-gpu-pt/host_vars/gpu-pt-vm01.yml \
   inventory/demo/host_vars/
ansible-playbook playbooks/provision-vms.yml --tags create $INV --limit gpu-pt-vm01

ansible-playbook playbooks/provision-vms.yml --tags destroy $INV --limit gpu-pt-vm01

# A2 — Proxmox 9 + hostpci
cp inventory/demo/examples/04-gpu-pt/host_vars/lab-gpu01-proxmox9.yml \
   inventory/demo/host_vars/lab-gpu01.yml

sudo firewall-cmd --zone=FedoraServer --add-port=67/udp --add-port=69/udp --add-port=18080/tcp
ansible-playbook playbooks/configure-tempxe.yml --tags configure_tempxe \
  $INV --limit lab-gpu01 --connection local -e install_os=true
ansible-playbook playbooks/configure-tempxe.yml --tags tempxe_start \
  $INV --limit lab-gpu01 --connection local -e tempxe_confirm=true -e install_os=true
ssh root@172.16.10.7 pveversion
ansible-playbook playbooks/configure-tempxe.yml --tags tempxe_stop \
  $INV --limit lab-gpu01 --connection local
sudo firewall-cmd --zone=FedoraServer --remove-port=67/udp --remove-port=69/udp --remove-port=18080/tcp

ansible-playbook playbooks/configure-hypervisors.yml \
  --tags prepare,prepare_gpu_passthrough \
  $INV --limit lab-gpu01 -e configure_firewalld=false

cp inventory/demo/examples/04-gpu-pt/host_vars/gpu-pt-pve01.yml \
   inventory/demo/host_vars/
ansible-playbook playbooks/provision-vms.yml --tags create $INV --limit gpu-pt-pve01
```

### Path B — Alternate order (Proxmox first)

**PVE 9 HV → Proxmox guest → destroy → Rocky 10 HV → libvirt guest**

Run the **A2** block first, then destroy `gpu-pt-pve01`, then run the **A1**
block (Rocky install through `gpu-pt-vm01` create). Same commands; swap section
order. Destroy the Proxmox guest before the Rocky reinstall.

---

## Step 11 — Cleanup (all guests)

Leaves hypervisors installed. Does not tear down the bck TempXE image or revert
inventory. Run `tempxe_stop` if the container is still running.

```bash
# Demo guests (virt01/virt02)
ansible-playbook playbooks/provision-vms.yml --tags destroy $INV \
  --limit demo-vm-rocky,demo-vm-rocky10,demo-vm-pve,demo-vm-pve10

# GPU guests (whichever exist)
ansible-playbook playbooks/provision-vms.yml --tags destroy $INV \
  --limit gpu-pt-vm01,gpu-pt-pve01
```

---

## Appendix — PXE troubleshooting

### Arm exactly one host

`tempxe_dhcp_deny_unknown_clients: true` plus aggregated `hosts/*.cfg` means only
MACs listed in `hosts.conf` get a lease, `next-server`, and per-host GRUB
(`grub.cfg-<iphex>` via DHCP option 209). **`--limit` one HV per install** so a
neighbour is not armed and the target is not missing from `hosts.conf`.

```bash
sudo podman exec pxe-server cat /etc/dhcp/hosts.conf
# must include only the host you are installing
sudo podman exec pxe-server cat /etc/dhcp/hosts/virt03.cfg
```

Arming report at `tempxe_start` must list **REINSTALL** for that MAC only.

### PXE → BIOS (firmware setup)

On UEFI reinstall from a disk with a **different** OS, the per-host GRUB menu
used to include a **Local disk** entry that chainloaded
`/EFI/{rocky|proxmox}/grubx64.efi`. On a Proxmox disk that path is missing —
chainload fails and firmware drops into setup (looks like “PXE then just BIOS”).

When `install_os` is armed (`-e install_os=true`), TempXE now generates:

- `set default=0` and `timeout=60` on the install menuentry
- **no** Local disk menuentry until `install_os` is false again

If you still loop: confirm initrd over HTTP (`access_log` shows
`GET /rocky-9/images/pxeboot/initrd.img` from the target IP), use **UEFI IPv4
Network** on onboard (not legacy PXE when both exist), and verify `hosts.conf`
targets the correct MAC.

### Reinstall from Proxmox (virt02 / virt03)

| Host | Onboard PXE MAC | UEFI label (typical) |
|---|---|---|
| virt02 | `52:54:00:10:03:01` | IPv4 Network (Intel) — often `Boot0000` |
| virt03 | `52:54:00:10:04:01` | IPv4 Network (Realtek) — often `Boot0002` |

While old OS has SSH: delete `EFI\proxmox\shimx64.efi` from `efibootmgr`, set
network-first `BootOrder`, `efibootmgr -n` one-shot to the onboard IPv4 entry,
then reboot after TempXE is armed. Optional: rename `/boot/efi/EFI/proxmox` off
the ESP if disk boot keeps winning.

### Monitor install from bck

```bash
sudo podman exec pxe-server tail -f /var/log/httpd/access_log
# Anaconda/libdnf: many GETs from target lab IP for ks, stage2, *.rpm
```

Example wait scripts (gitignored on controller, pattern in
[`inventory/demo/logs/`](../inventory/demo/logs/)):

| Script | Waits for |
|---|---|
| `wait-virt02-rocky10-from-pve.sh` | Rocky 10 + `ks-post.log` + new `boot_id` |
| `wait-virt03-rocky9-from-pve.sh` | Rocky 9 + `ks-post.log` + new `boot_id` |
| `wait-lab-gpu01-rocky10-from-pve.sh` | Rocky 10 on lab-gpu01 from PVE |

### SSH host keys

Reinstall rotates SSH host keys. On the controller:

```bash
ssh-keygen -R 172.16.10.4
```

Kickstart/Anaconda and first-boot may present different keys briefly mid-install.

### After install

```bash
ansible-playbook playbooks/configure-tempxe.yml --tags tempxe_stop \
  $INV --limit virt03 --connection local
sudo firewall-cmd --zone=FedoraServer --remove-port=67/udp --remove-port=69/udp --remove-port=18080/tcp
ssh linux@172.16.10.4 cat /etc/os-release
```

Keep **`install_os: false`** in committed `host_vars`.

---

## Appendix — Tag quick reference

| Step | Playbook | Tag |
|---|---|---|
| Discover (SSH) | `discover-hosts.yml` | `check_host_details` |
| Discover (PXE) | `configure-tempxe.yml` | `collect_discovery` (also on `tempxe_stop`) |
| Validate | `validate-all.yml` | `validate` |
| Prepare HV | `configure-hypervisors.yml` | `prepare` |
| GPU host prep | `configure-hypervisors.yml` | `prepare_gpu_passthrough` |
| Create guest | `provision-vms.yml` | `create` |
| Destroy guest | `provision-vms.yml` | `destroy` |
| TempXE build | `configure-tempxe.yml` | `configure_tempxe` |
| TempXE arm | `configure-tempxe.yml` | `tempxe_start` (`-e tempxe_confirm=true`) |
| TempXE disarm | `configure-tempxe.yml` | `tempxe_stop` |

Verbose run logs (gitignored on controller): [`inventory/demo/logs/`](../inventory/demo/logs/).

OpenWrt gateway (`guests-openwrt.yml`) is optional and not part of this walkthrough.

Out of scope: committing secrets, encrypted `vault.yml`, or `.vault-pw` for this walkthrough.

---

## Related

- [discovery-to-create.md](discovery-to-create.md) — generic discover → create
- [prepare-safety.md](prepare-safety.md) — `prepare` / firewalld lockouts
- [inventory-model.md](inventory-model.md) — `networks` / `uplinks` / `storages`
- [KNOWN_LIMITATIONS.md](../KNOWN_LIMITATIONS.md) — Proxmox HTTP-ISO NICs, RAM, cloud-init keys
