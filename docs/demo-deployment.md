# Demo deployment — example lab provisioning

> **Canonical walkthrough:** [lab-provisioning.md](lab-provisioning.md) — empty
> inventory through virt01–03, demo guests, lab-gpu01 discovery, GPU soak, and
> cleanup. This file is kept for reference; prefer the master doc for copy-paste
> commands. PXE reinstall troubleshooting:
> [lab-provisioning.md#appendix--pxe-troubleshooting](lab-provisioning.md#appendix--pxe-troubleshooting).

Copy-paste walkthrough from an **empty inventory** through PXE discovery, OS
install, hypervisor `prepare`, four guest VMs, and VM destroy.

Run all playbooks **on bck** (Fedora). Never `prepare` bck. Inventory tree:
[`inventory/demo/`](../inventory/demo/). Phase YAML:
[`inventory/demo/examples/`](../inventory/demo/examples/).

Schema and tags: [discovery-to-create.md](discovery-to-create.md),
[inventory-model.md](inventory-model.md),
[prepare-safety.md](prepare-safety.md),
[KNOWN_LIMITATIONS.md](../KNOWN_LIMITATIONS.md).

```bash
cd /home/linux/yaidap
INV="-i inventory/demo"
# ansible.cfg defaults to inventory/example — always pass -i inventory/demo.
```

---

## Overview

```text
 Step 0  Lab networks and machines
 Step 1  Empty inventory (copy example, strip tutorial hosts)
 Step 2  Shared group_vars + hypervisors + controllers
 Step 3  Discovery host_vars (PXE MAC only)
 Step 4  TempXE discovery on virt01–03; collect notes.json
 Step 5  Copy generated host_vars; edit every field listed below
 Step 6  OS install: virt01 proxmox-9, virt02 rocky-10, virt03 rocky-9
 Step 7  prepare hypervisors (bridges for guests)
 Step 8  Create 4 guests (2 on virt01, 2 on virt02)
 Step 9  Destroy those guests
```

```mermaid
flowchart LR
  provider["provider 192.168.1.0/24"]
  lab["lab 172.16.10.0/24"]
  bck["bck controller TempXE .5"]
  v01["virt01 PVE9 USB+onboard"]
  v02["virt02 Rocky10 USB+onboard"]
  v03["virt03 Rocky9 onboard only"]
  provider --> bck
  provider --> v01
  provider --> v02
  lab --> bck
  lab --> v01
  lab --> v02
  lab --> v03
```

```text
  provider / mgmt_nw  192.168.1.0/24     lab_nw  172.16.10.0/24
  ISP router .1                          gateway .1
  |                                      |
  |  USB                                 |  onboard (PXE)
  |                                      |
  bck .40 (Caddy, onboard)               bck .5  TempXE (USB n0p1_lab_nw)
  virt01 USB .2                          virt01 onboard .2   → PVE 9
  virt02 USB .3                          virt02 onboard .3   → Rocky 10
  (virt03 has no USB)                    virt03 onboard .4   → Rocky 9
```

---

## Step 0 — Lab topology

Two L3 networks, two L1 fabrics. PXE never runs on the provider LAN.

| Inventory name | CIDR | L1 | Gateway | This walkthrough |
|---|---|---|---|---|
| `mgmt_nw` (provider) | `192.168.1.0/24` | USB on virt01/virt02; bck onboard | `192.168.1.1` | Family / ISP. Router DHCP. **Not** TempXE L2. |
| `lab_nw` (internal) | `172.16.10.0/24` | Onboard on virt01–03; bck USB | `172.16.10.1` | Homelab switch, untagged. PXE here. HV default route. |

`networks[].tag: "10"` on `lab_nw` is for hosts that reach lab as a VLAN on a
**mgmt trunk**. Dual-L1 HVs override with `tag: ""` on the onboard attachment
(untagged lab access).

| Host | NICs | After install | Lab | Provider | PXE MAC (onboard) |
|---|---|---|---|---|---|
| **bck** | onboard family, USB lab | Fedora controller | `.5` (USB) | `.40` (onboard, Caddy) | — |
| **virt01** | onboard + USB | Proxmox VE 9 | `.2` | `.2` (USB) | `e8:6a:64:56:e3:93` |
| **virt02** | onboard + USB | Rocky 10 + libvirt | `.3` | `.3` (USB) | `80:e8:2c:9d:ab:99` |
| **virt03** | onboard only | Rocky 9 + libvirt | `.4` | — | `88:d7:f6:2c:17:3b` |

Guests (Step 8): none on virt03.

| Guest | HV | Guest OS | Provider | Lab IP |
|---|---|---|---|---|
| `demo-vm-pve` | virt01 | Rocky 9 | Proxmox | `.171` |
| `demo-vm-pve10` | virt01 | Rocky 10 | Proxmox | `.173` |
| `demo-vm-rocky` | virt02 | Rocky 9 | libvirt | `.170` |
| `demo-vm-rocky10` | virt02 | Rocky 10 | libvirt | `.172` |

**bck TempXE bind:** `tempxe_server_ip: 172.16.10.5`,
`tempxe_bind_interface: n0p1_lab_nw`, `tempxe_dhcp_mode: server`,
`tempxe_dhcp_deny_unknown_clients: true`. HTTP/TFTP/API stay on `.5` so Caddy
keeps `192.168.1.40:80`.

**virt01** is a laptop: it may suspend during Anaconda/PVE AI (installer has no
target logind yet). WOL the onboard MAC; lid-closed install often needs a
physical wake. After first boot / `prepare`, `HandleLidSwitch=ignore` so the
lid can stay closed.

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
# Walkthrough HVs only — no nested soak VMs, no extra boxes.
---
hypervisors:
  hosts:
    virt01:
      ansible_host: 172.16.10.2
    virt02:
      ansible_host: 172.16.10.3
    virt03:
      ansible_host: 172.16.10.4
```

```yaml
# inventory/demo/guests.yml  (guests filled in Step 8)
---
guests:
  hosts: {}

external:
  hosts:
    bck:
      ansible_host: 192.168.1.40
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
| `domain` | `lab.local` | FQDN suffix |
| `legacy` | `false` | UEFI GRUB on these boxes |
| `ssh_pubkey` | controller public key | Kickstart / PVE `root-ssh-keys` |
| `ssh_pubkeys` | extra keys (bck ed25519) | Appended in kickstart `%post` and PVE answer |
| `cloudinit_user` / `cloudinit_password` | `linux` / lab-only | Guest cloud-init |
| `configure_firewalld` | `true` in catalog; **`false` on each HV host_vars** until bridges work | [prepare-safety.md](prepare-safety.md) |
| `tempxe_dhcp_mode` | `server` | TempXE leases lab `.100–.199` during the PXE window |
| `tempxe_dhcp_deny_unknown_clients` | `true` | Only inventory MACs |
| `tempxe_server_ip` | `172.16.10.5` | Lab address of bck |
| `tempxe_bind_interface` | `n0p1_lab_nw` | Do not bind `.40` |
| `tempxe_network_name` | `lab_nw` | PXE segment |
| `tempxe_build_threads` / `jobs` / `cpus` | `1` / `1` / `"0,1"` | bck is a shared 4-thread host |
| `check_host_details_output_dir` | `{{ playbook_dir }}/../inventory/demo/generated` | Discovery drafts |
| `dns` | `172.16.10.1` | Lab DNS |

`networks[]`: `mgmt_nw` `192.168.1.0/24` (`physical_network: mgmt_access_l1`,
catalog `default_route: true`); `lab_nw` `172.16.10.0/24` tag `10`
(`physical_network: default_l2`, catalog `default_route: false`). HVs override
lab `default_route: true` on the onboard attachment. Do not `prepare` bck
(family stays default so Caddy on `.40` keeps working).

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

## Step 3 — Discovery host_vars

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
- **`install_os: true`** — this only **arms the PXE menu**. Discovery kickstart
  does **not** wipe disks. Without `install_os`, GRUB defaults to local disk.
- `vm_network: false` (no bridges yet)
- virt03: one uplink (no USB)

---

## Step 4 — PXE discovery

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
above), not a reinstall of some other host. Caddy on `http://192.168.1.40/`
must still answer. TempXE HTTP is `http://172.16.10.5/`.

One-shot UEFI IPv4 on **onboard**, then reboot. If the host already has SSH:

```bash
ssh linux@172.16.10.2 'sudo efibootmgr -v'   # pick Boot#### for onboard IPv4
ssh linux@172.16.10.2 'sudo efibootmgr -n 00XX && sudo systemctl reboot'
```

Repeat for virt02 / virt03 (or F12 network boot onboard). virt01 may need the
lid open; WOL: `sudo ether-wake -i n0p1_lab_nw e8:6a:64:56:e3:93`.

Wait until each MAC has a tarball under `inventory/demo/generated/pxe-discovery/`,
then:

```bash
ansible-playbook playbooks/configure-tempxe.yml --tags collect_discovery \
  $INV --limit virt01,virt02,virt03 --connection local

ansible-playbook playbooks/configure-tempxe.yml --tags tempxe_stop \
  $INV --limit virt01,virt02,virt03 --connection local

sudo firewall-cmd --zone=FedoraServer --remove-port=67/udp --remove-port=69/udp --remove-port=18080/tcp
```

`tempxe_stop` also collects. Set `install_os: false` and
`tempxe_discovery.enabled: false` on all three before the next `tempxe_start`.

Read `inventory/demo/generated/host_vars/virt0N.notes.json`: NICs (MAC, iface,
PCI), disks (`inventory_disk`, kernel name, size), `http_iso_nic_check` for
Proxmox HTTP-ISO.

---

## Step 5 — Copy generated drafts and edit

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
| `install_os` | `true` (until after install + `tempxe_stop`) |
| `tempxe_discovery.enabled` | `false` |
| `legacy` | `false` |
| `configure_firewalld` | `false` |
| `allow_management_nic_rewire` | `true` |
| `vm_network` | `true` on HV attachments that will be bridges |
| `pxe` | `true` **only** on lab/onboard |
| `default_route` | `true` on lab; `false` on USB |
| `tag` | `""` on onboard lab (untagged access) |

**Per host:**

| Host | `os` | Also set |
|---|---|---|
| virt01 | `proxmox-9` | `proxmox_ai.enabled: true`, `network_source: from-answer`, `embed_iso_in_initrd: false` (HTTP ISO; do not embed on ≤16 GiB RAM), `root_password` lab-only, `fqdn: virt01.lab.local`, `ansible_user: root`, `ansible_python_interpreter: /usr/bin/python3`, `proxmox_bridge_map` `lab_nw: vmbr0` `mgmt_nw: vmbr1`, `bridge_name` `vmbr0` / `vmbr1`, tcp `22`+`8006` (+ VNC range on lab) |
| virt02 | `rocky-10` | `bridge_name` `n0p0_lab_nw` / `n0p1_mgmt_nw`. USB `mac_address` / `interface` from **this** discovery (rewired). |
| virt03 | `rocky-9` | Single uplink, `bridge_name: n0p0_lab_nw`. No `proxmox_ai`. |

```bash
ansible-playbook playbooks/validate-all.yml --tags validate $INV
```

---

## Step 6 — OS install via TempXE

Same container lifecycle as discovery. **`--limit` one host (or one OS) at a
time** so aggregated `hosts/*.cfg` cannot PXE-install a neighbour.

Runtime ports again (`67/udp`, `69/udp`, `18080/tcp`). Rocky and Proxmox
initrd are too large for TFTP; GRUB loads initrd over HTTP
([`KNOWN_LIMITATIONS.md`](../KNOWN_LIMITATIONS.md)). virt01 onboard is `e1000e`
(in the HTTP-ISO NIC catalog).

```bash
# Example: virt03 Rocky 9 only
cp inventory/demo/examples/02-install/host_vars/virt03.yml \
   inventory/demo/host_vars/virt03.yml
# disks / interface / MAC already corrected from notes in Step 5

ansible-playbook playbooks/configure-tempxe.yml --tags configure_tempxe \
  $INV --limit virt03 --connection local
ansible-playbook playbooks/configure-tempxe.yml --tags tempxe_start \
  $INV --limit virt03 --connection local -e tempxe_confirm=true
```

Arming report must say **REINSTALL** for that host only. PXE-boot onboard,
wait for install, then SSH:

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
# set install_os: false on that host
sudo firewall-cmd --zone=FedoraServer --remove-port=67/udp --remove-port=69/udp --remove-port=18080/tcp
```

Repeat for virt02 (`rocky-10`) and virt01 (`proxmox-9`). virt01 may need WOL
through the installer.

---

## Step 7 — `prepare` hypervisors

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

## Step 8 — Create four guests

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

## Step 9 — Destroy guests

Leaves the three hypervisors installed. Does not touch bck.

```bash
ansible-playbook playbooks/provision-vms.yml --tags destroy $INV \
  --limit demo-vm-rocky,demo-vm-rocky10,demo-vm-pve,demo-vm-pve10
```

---

## Optional — GPU passthrough on lab-gpu01

Not part of the virt01–03 walkthrough. Same controller (**bck**), extra HV
`172.16.10.7`. Rocky 10 + libvirt first, then Proxmox 9: [gpu-passthrough.md](gpu-passthrough.md).
Phase YAML: [`inventory/demo/examples/04-gpu-pt/`](../inventory/demo/examples/04-gpu-pt/).

---

## Related

- [discovery-to-create.md](discovery-to-create.md) — generic discover → create
- [gpu-passthrough.md](gpu-passthrough.md) — lab-gpu01 GTX 1650 soak (Rocky 10, then PVE 9)
- [prepare-safety.md](prepare-safety.md) — `prepare` / firewalld lockouts
- [inventory-model.md](inventory-model.md) — `networks` / `uplinks` / `storages`
- [KNOWN_LIMITATIONS.md](../KNOWN_LIMITATIONS.md) — Proxmox HTTP-ISO NICs, RAM
- [demo-deployment-run.md](demo-deployment-run.md) — **historical** 2026-08-12 log (virt01 was the controller; different wiring)
