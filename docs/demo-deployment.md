# Demo deployment — step by step (virt01 / virt02 / virt03)

This is the **live lab walkthrough**: two bare-metal targets (`virt02` Rocky,
`virt03` Proxmox), one Ansible/TempXE controller (`virt01`), discovery first,
then OS install, hypervisor prepare, and one guest VM per host.

Runnable inventory tree: [`inventory/demo/`](../inventory/demo/). Phase-specific
YAML snippets: [`inventory/demo/examples/`](../inventory/demo/examples/).

---

## Overview

```text
 Step 0  Lab topology (this page)
 Step 1  Copy inventory/example → inventory/demo
 Step 2  Edit shared group_vars (network, tempxe, ssh key)
 Step 3  Register hypervisor targets in hypervisors.yml
 Step 4  Discovery host_vars (PXE, no OS install)
 Step 5  Build + start TempXE; PXE-boot both hosts
 Step 6  Collect discovery archives; read notes.json
 Step 7  Draft install host_vars from notes (disks, uplinks)
 Step 8  OS install via TempXE (Rocky + Proxmox)
 Step 9  prepare hypervisors
 Step 10 Define guests; create VMs
```

```text
                    [ ISP / router 192.168.1.1 ]
                              |
                    192.168.1.0/24  mgmt_nw (untagged)
                              |
         +--------------------+--------------------+
         |                    |                    |
    virt01 (.225)        virt02 (.210)        virt03 (.203)
    Ansible + TempXE     Rocky 10 HV          Proxmox VE 9 HV
    lab .2               lab .3               lab .4
         |                    |                    |
         |              demo-vm-rocky         demo-vm-pve
         |                 .170                   .171
         +--------------------+--------------------+
                              |
                    172.16.10.0/24  lab_nw (VLAN 10 on trunk)
                              |
                    gateway 172.16.10.1
```

---

## Step 0 — Lab topology

### Networks

| `network_name` | CIDR | L2 | Gateway | DNS | Default route |
|---|---|---|---|---|---|
| `mgmt_nw` | `192.168.1.0/24` | untagged on trunk | `192.168.1.1` | `192.168.1.1` | yes (controller) |
| `lab_nw` | `172.16.10.0/24` | VLAN tag `10` | `172.16.10.1` | `172.16.10.1` | yes (HV lab bridges) |

Both hypervisors use **one physical NIC** on a trunk: management untagged,
homelab as VLAN 10. TempXE runs on **virt01** and answers PXE on **mgmt**
(`tempxe_bind_interface: n0p0_mgmt_nw`) so provider DHCP is not replaced.

### Machines

| Host | Role | Mgmt SSH | Lab address | Boot NIC MAC | Boot disk state |
|---|---|---|---|---|---|
| **virt01** | Ansible controller + TempXE | `192.168.1.225` | `172.16.10.2` | (not in this demo) | Rocky, already running |
| **virt02** | Target hypervisor — **Rocky 10** + libvirt | `192.168.1.210` | `172.16.10.3` | `80:e8:2c:9d:ab:99` | blank / to be installed |
| **virt03** | Target hypervisor — **Proxmox VE 9** | `192.168.1.203` | `172.16.10.4` | `88:d7:f6:2c:17:3b` | blank / to be installed |

### Guests (created in Step 10)

| Guest | Hypervisor | Lab IP | Provider |
|---|---|---|---|
| `demo-vm-rocky` | `virt02` | `172.16.10.170` | libvirt cloud-init |
| `demo-vm-pve` | `virt03` | `172.16.10.171` | Proxmox cloud-init |

### Prerequisites on virt01

```bash
cd yaidap
ansible-galaxy collection install -r requirements.yml
pip install -r python_requirements.txt
```

---

## Step 1 — Copy example inventory

```bash
cp -a inventory/example inventory/demo
```

**Why:** `inventory/example/` is the schema contract (network objects, uplink
patterns, guest shape). `inventory/demo/` is your **editable lab copy**; never
commit secrets into `example/`.

Remove or ignore the tutorial hosts you will not use:

```bash
rm -f inventory/demo/host_vars/hv-dual-l1.yml \
      inventory/demo/host_vars/hv-bond.yml \
      inventory/demo/host_vars/vm-lab-*.yml \
      inventory/demo/host_vars/vm-bond.yml \
      inventory/demo/host_vars/vm01.yml \
      inventory/demo/host_vars/hv01.yml
```

---

## Step 2 — Shared `group_vars/all/all.yml`

Edit `inventory/demo/group_vars/all/all.yml`. Replace example values:

| Field | Demo value | Why |
|---|---|---|
| `domain` | `lab.local` | Matches lab DNS suffix |
| `ssh_pubkey` | your controller public key | Injected into kickstart / cloud-init |
| `cloudinit_password` | lab-only password | Required by `user-data.j2` (add if missing) |
| `configure_firewalld` | `true` | Enable on HVs after install (off during first PXE) |
| `tempxe_dhcp_mode` | `proxy` | Router keeps mgmt DHCP; TempXE adds PXE options only |
| `tempxe_server_ip` | `192.168.1.225` | virt01 mgmt address reachable from PXE clients |
| `tempxe_bind_interface` | `n0p0_mgmt_nw` | Pin ProxyDHCP to mgmt bridge (multi-homed virt01) |
| `tempxe_network_name` | `mgmt_nw` | PXE menu targets mgmt segment |
| `networks[]` | see Step 0 table | CIDR/gw/tag must match physical lab |
| `legacy` | `false` | UEFI grub path on these hosts |

Keep disabled unless needed:

```yaml
tempxe_discovery:
  enabled: false        # per-host override in Step 4
proxmox_ai:
  enabled: false        # per-host on virt03 install only
```

---

## Step 3 — `hypervisors.yml`

Replace tutorial hosts with the two install targets:

```yaml
---
hypervisors:
  hosts:
    virt02:
      ansible_host: 192.168.1.210
    virt03:
      ansible_host: 192.168.1.203
```

**Why:** TempXE and `prepare` playbooks target the `hypervisors` group.
`ansible_host` is the **post-install mgmt SSH** address (static in kickstart /
Proxmox answer).

Clear `guests.yml` for now (guests come in Step 10):

```yaml
---
guests:
  hosts: {}
```

Validate:

```bash
ansible-playbook playbooks/validate-all.yml --tags validate -i inventory/demo
```

---

## Step 4 — Discovery host_vars (PXE, no OS install)

Create minimal host vars so TempXE can PXE-boot each machine and run the
**discovery kickstart** (Anaconda live environment + hardware collector only).

Copy the phase-1 examples:

```bash
cp inventory/demo/examples/01-discovery/host_vars/virt02.yml \
   inventory/demo/host_vars/virt02.yml
cp inventory/demo/examples/01-discovery/host_vars/virt03.yml \
   inventory/demo/host_vars/virt03.yml
```

### Required fields (both hosts)

| Field | Value | Why |
|---|---|---|
| `os` | `rocky-9` | Discovery uses Rocky Anaconda + `discovery.ks.j2` (even for Proxmox targets) |
| `install_os` | `true` | Arms PXE menu entries (`default.j2` quirk — discovery still does **not** install to disk) |
| `tempxe_discovery.enabled` | `true` | Selects discovery kickstart instead of install/ZTP/Proxmox AI |
| `uplinks[].mac_address` | see Step 0 | TempXE dnsmasq + menu correlation |
| `networks[].pxe` | `true` on mgmt attachment | NIC used for network boot |
| `configure_firewalld` | `false` | No host yet |

**Mutual exclusion:** do **not** set `proxmox_ai.enabled` or `tempxe_openwrt_ztp`
on the same host while discovery is enabled.

`disks[].disk` can stay `CHANGE_ME_AFTER_DISCOVERY` — discovery does not wipe
disks.

---

## Step 5 — Build TempXE and PXE-boot for discovery

### 5.1 Build artifacts

```bash
ansible-playbook playbooks/configure-tempxe.yml \
  --tags configure_tempxe -i inventory/demo --limit virt02,virt03
```

**What this does:**

- Downloads Rocky 9 ISO (discovery runtime)
- Builds `tempxe:rocky9` image
- Writes per-host PXE config + `discovery-ks/<hostname>.cfg`
- Publishes `discovery-helper/yaidap_discover.sh`

Review arming report, then start (confirm required):

```bash
ansible-playbook playbooks/configure-tempxe.yml \
  --tags tempxe_status -i inventory/demo --limit virt02,virt03

ansible-playbook playbooks/configure-tempxe.yml \
  --tags tempxe_start -i inventory/demo --limit virt02,virt03 \
  -e tempxe_confirm=true
```

Run the printed `podman run …` on **virt01** if the container is not up. On
SELinux Enforcing hosts, ISO content may need a labeled copy under
`/var/lib/yaidap-tempxe/` — see [lab-test-results.md](lab-test-results.md).

### 5.2 Boot each target once

For each blank machine (`virt02`, then `virt03`):

1. Power on, **network boot once** (mgmt / untagged segment).
2. Anaconda runs discovery `%pre`: collector → `notes.json` → tarball POST.
3. Host reboots; **do not** loop on PXE — power off or disable network boot.

### 5.3 Stop TempXE when both are done

```bash
ansible-playbook playbooks/configure-tempxe.yml \
  --tags tempxe_stop -i inventory/demo
```

---

## Step 6 — Collect discovery archives

Archives land in the TempXE container:

```text
/var/www/html/discovery-data/<timestamp>__<hostname>__<mac>.tgz
```

List and copy out (on virt01):

```bash
sudo podman exec pxe-server ls -la /var/www/html/discovery-data/

sudo podman cp pxe-server:/var/www/html/discovery-data/20260812T120000Z__virt02__80e82c9dab99.tgz /tmp/
sudo podman cp pxe-server:/var/www/html/discovery-data/20260812T120000Z__virt03__88d7f62c173b.tgz /tmp/

mkdir -p /tmp/discovery/{virt02,virt03}
tar -xzf /tmp/20260812T120000Z__virt02__80e82c9dab99.tgz -C /tmp/discovery/virt02
tar -xzf /tmp/20260812T120000Z__virt03__88d7f62c173b.tgz -C /tmp/discovery/virt03
```

Inspect hardware notes:

```bash
jq . /tmp/discovery/virt02/notes.json
jq '.disks[] | {name, inventory_disk, model, size_bytes}' /tmp/discovery/virt02/notes.json
jq '.nics[]' /tmp/discovery/virt02/notes.json
```

Typical files inside the archive:

| File | Content |
|---|---|
| `notes.json` | CPUs, DIMMs, disks (`inventory_disk` / `by_id`), NICs, GPUs, board |
| `inventory_hostname` | Ansible hostname from inventory |
| `ansible_host` | IP from inventory at discovery time |
| `primary_mac` | PXE NIC MAC |

---

## Step 7 — Draft install host_vars from notes

There is **no** playbook yet that converts PXE discovery tarballs into
`generated/host_vars/` automatically. Draft `host_vars` manually (or use SSH
`discover-hosts.yml` later once an OS exists).

### 7.1 Create a working directory

```bash
mkdir -p inventory/demo/generated/notes
cp /tmp/discovery/virt02/notes.json inventory/demo/generated/notes/virt02.notes.json
cp /tmp/discovery/virt03/notes.json inventory/demo/generated/notes/virt03.notes.json
```

### 7.2 Copy install-phase templates

```bash
cp inventory/demo/examples/02-install/host_vars/virt02.yml \
   inventory/demo/host_vars/virt02.yml
cp inventory/demo/examples/02-install/host_vars/virt03.yml \
   inventory/demo/host_vars/virt03.yml
```

### 7.3 Overwrite from `notes.json`

| Inventory field | Source in `notes.json` | Why |
|---|---|---|
| `disks[].disk` | `disks[].inventory_disk` (e.g. `disk/by-id/ata-…`) | Stable across kernel name swaps |
| `disks[].size` | `disks[].size_bytes` → GiB | Kickstart sizing |
| `uplinks[].mac_address` | `nics[].mac_address` | Verify against Step 0 table |
| `proxmox_ai.disk_list` | kernel name from notes (e.g. `sda`) | Proxmox AI expects short names |

Replace every `CHANGE_ME` / `disk/by-id/CHANGE_ME` in the install host_vars.

### 7.4 virt02-specific (Rocky libvirt HV)

| Field | Demo value | Why |
|---|---|---|
| `os` | `rocky-10` | Target OS for install |
| `install_os` | `true` | Arms kickstart PXE |
| `tempxe_discovery.enabled` | `false` | Switch to install path |
| `uplinks[].networks` | mgmt + lab (tag `10`) | Trunk bridges for VMs |
| `vm_network: true` | both attachments | `prepare` creates libvirt bridges |

### 7.5 virt03-specific (Proxmox HV)

| Field | Demo value | Why |
|---|---|---|
| `os` | `proxmox-9` | Proxmox VE ISO / AI path |
| `proxmox_ai.enabled` | `true` | Automated installer |
| `proxmox_ai.network_source` | `from-answer` | Pin mgmt/lab IPs in answer file |
| `ansible_user` | `root` | PVE default |
| `proxmox_bridge_map` | `lab_nw` / `mgmt_nw` → `vmbr0` | Guest NIC attachment |

**Warning:** Proxmox install **wipes all disks** on virt03.

### 7.6 Validate again

```bash
ansible-playbook playbooks/validate-all.yml --tags validate -i inventory/demo
```

Optional — if the host already has SSH and you want the full
`generated_host_vars.yml.j2` draft:

```bash
ansible-playbook playbooks/discover-hosts.yml \
  --tags check_host_details -i inventory/demo --limit virt02 \
  -e check_host_details_output_dir=/home/linux/yaidap/inventory/demo/generated
```

Use an **absolute** output path (relative paths resolve under `playbooks/`).

That path requires a running OS; use PXE `notes.json` for blank disks.

---

## Step 8 — OS install via TempXE

Same commands as discovery, but host_vars now have `tempxe_discovery.enabled:
false` and `install_os: true`.

```bash
ansible-playbook playbooks/configure-tempxe.yml \
  --tags configure_tempxe -i inventory/demo --limit virt02,virt03

ansible-playbook playbooks/configure-tempxe.yml \
  --tags tempxe_start -i inventory/demo --limit virt02,virt03 \
  -e tempxe_confirm=true
```

Boot **virt02** first (Rocky kickstart), wait for SSH on `192.168.1.210`, then
**virt03** (Proxmox AI / iPXE), wait for SSH on `192.168.1.203`.

Verify:

```bash
ssh linux@192.168.1.210 cat /etc/redhat-release
ssh root@192.168.1.203 pveversion
```

Stop TempXE and disarm install:

```bash
ansible-playbook playbooks/configure-tempxe.yml \
  --tags tempxe_stop -i inventory/demo
```

Set `install_os: false` in both `host_vars` so a later PXE run does not reinstall.

---

## Step 9 — Prepare hypervisors

First soak: keep `configure_firewalld: false` if you want to validate bridges
before applying zones — see [prepare-safety.md](prepare-safety.md).

```bash
ansible-playbook playbooks/configure-hypervisors.yml \
  --tags prepare -i inventory/demo --limit virt02,virt03
```

**virt02 (Rocky)** — packages, `n0p0_mgmt_nw` + `n0p0_homelab_nw`, libvirt pool,
Rocky GenericCloud image.

**virt03 (Proxmox)** — `prepare` is lighter; bridges/`vmbr0` come from the PVE
installer. Re-run is idempotent where applicable.

Check:

```bash
ssh linux@192.168.1.210 'ip -br a | grep n0p0; virsh pool-list'
ssh root@192.168.1.203 'ip -br a | grep vmbr; pvesm status'
```

---

## Step 10 — Create guest VMs

### 10.1 Guest inventory

`inventory/demo/guests.yml`:

```yaml
---
guests:
  hosts:
    demo-vm-rocky:
      ansible_host: 172.16.10.170
      vm_location: virt02
    demo-vm-pve:
      ansible_host: 172.16.10.171
      vm_location: virt03
```

Host vars already live in `inventory/demo/host_vars/demo-vm-rocky.yml` and
`demo-vm-pve.yml` (libvirt vs `provisioning_provider: proxmox`).

### 10.2 Create

```bash
ansible-playbook playbooks/provision-vms.yml \
  --tags create -i inventory/demo --limit demo-vm-rocky

ansible-playbook playbooks/provision-vms.yml \
  --tags create -i inventory/demo --limit demo-vm-pve
```

Verify:

```bash
ssh linux@172.16.10.170 hostname    # demo-vm-rocky
ssh linux@172.16.10.171 hostname    # demo-vm-pve
```

Destroy / recreate (idempotency):

```bash
ansible-playbook playbooks/provision-vms.yml \
  --tags destroy -i inventory/demo --limit demo-vm-rocky,demo-vm-pve
```

---

## End state

| Component | Address | Check |
|---|---|---|
| virt02 HV | `192.168.1.210` / `172.16.10.3` | `virsh list --all` |
| virt03 HV | `192.168.1.203` / `172.16.10.4` | `qm list` |
| demo-vm-rocky | `172.16.10.170` | `ssh linux@172.16.10.170` |
| demo-vm-pve | `172.16.10.171` | `ssh linux@172.16.10.171` |

---

## Command cheat sheet

```bash
# Setup
cp -a inventory/example inventory/demo
# … edit group_vars, hypervisors.yml, discovery host_vars …

# Discovery
ansible-playbook playbooks/configure-tempxe.yml --tags configure_tempxe -i inventory/demo --limit virt02,virt03
ansible-playbook playbooks/configure-tempxe.yml --tags tempxe_start -i inventory/demo --limit virt02,virt03 -e tempxe_confirm=true
# PXE both hosts, then tempxe_stop

# Install (after host_vars from notes)
ansible-playbook playbooks/configure-tempxe.yml --tags configure_tempxe -i inventory/demo --limit virt02,virt03
ansible-playbook playbooks/configure-tempxe.yml --tags tempxe_start -i inventory/demo --limit virt02,virt03 -e tempxe_confirm=true
# PXE both hosts, then tempxe_stop

# Hypervisor + guests
ansible-playbook playbooks/configure-hypervisors.yml --tags prepare -i inventory/demo --limit virt02,virt03
ansible-playbook playbooks/provision-vms.yml --tags create -i inventory/demo --limit demo-vm-rocky,demo-vm-pve
```

---

## Related

- [demo-deployment-run.md](demo-deployment-run.md) — **live run log** (2026-08-12) with full `-vv` outputs
- [discovery-to-create.md](discovery-to-create.md) — generic workflow
- [inventory-model.md](inventory-model.md) — schema reference
- [prepare-safety.md](prepare-safety.md) — SSH / firewalld risks
- [lab-test-results.md](lab-test-results.md) — SELinux, ProxyDHCP, fake-BM notes
- [inventory/demo/README.md](../inventory/demo/README.md) — inventory tree index
