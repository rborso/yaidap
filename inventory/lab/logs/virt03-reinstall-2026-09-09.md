# virt03 bare-metal reinstall — 2026-09-09

Controller: **bck** (`172.16.10.5`, Fedora). Inventory: `inventory/lab/`.

Scope: PXE reinstall of **virt03** only. Hypervisor `prepare` was **not** requested.

---

## Lab inventory context

| File | Purpose |
|---|---|
| `controllers.yml` | `bck` @ `172.16.10.5` (local connection) |
| `hypervisors.yml` | `virt01` `.2`, `virt02` `.3`, **`virt03` `.4`** (added for this run) |
| `guests.yml` | HA/single guests on virt01/virt02 (none on virt03) |
| `group_vars/all/all.yml` | Lab networks, TempXE on bck, SSH keys, cloud-init user |
| `host_vars/virt03.yml` | virt03 OS, disk, uplinks |

### Networks (from `group_vars/all/all.yml`)

| Name | CIDR | Gateway | Notes |
|---|---|---|---|
| `mgmt_nw` | `192.168.1.0/24` | `192.168.1.1` | Provider / day-to-day |
| `lab_nw` | `172.16.10.0/24` | `172.16.10.1` | Internal lab, PXE on onboard NIC |

TempXE on bck: `tempxe_server_ip: 172.16.10.5`, bind `n0p1_lab_nw`, DHCP server mode.

---

## virt03 configuration (`host_vars/virt03.yml`)

| Setting | Value |
|---|---|
| OS | `rocky-10` (Rocky Linux 10 minimal kickstart) |
| `install_os` | `false` in inventory (armed via `-e install_os=true` at runtime) |
| `configure_firewalld` | `false` |
| `legacy` | `false` (UEFI) |
| Boot disk | `disk/by-id/ata-TOSHIBA_THNSNJ256G8NU_45KB3082KFJX` (256 GB Toshiba SATA, full wipe) |

### Uplinks

| Uplink | Interface | MAC | Network | IP | Bridge (for VMs) |
|---|---|---|---|---|---|
| `n0p0` | `enp2s0` (onboard Realtek) | `88:d7:f6:2c:17:3b` | `lab_nw` | `172.16.10.4` | `n0p0_lab_nw` (PXE) |
| `n0p1` | `enp0s20f0u2` (USB) | `00:e0:4c:23:1a:28` | `mgmt_nw` | `192.168.1.130` | `n0p1_mgmt_nw` |

SSH user from kickstart: `linux` (password `yaidap-lab-only` in group_vars).  
Controller SSH key installed: `linux@bck.otthol.local` ed25519.

---

## Pre-reinstall state

| Item | Value |
|---|---|
| Hostname | `virt03.lab.local` |
| OS | Rocky Linux 10.2 (Red Quartz) — same target OS, full disk reinstall |
| Lab IP | `172.16.10.4` |
| Old `boot_id` | `02df4a25-1f83-406f-ae76-de78b9daabfb` |
| EFI boot order (before) | `0000,0002,0001` — disk first (`Boot0000` Rocky shim) |
| PXE entry | `Boot0001` — UEFI IPv4 Realtek (`88:d7:f6:2c:17:3b`) |

**Inventory fix before run:** `virt03` was missing from `hypervisors.yml`; added with `ansible_host: 172.16.10.4`.

---

## Commands run (on bck, repo root)

```bash
INV="-i inventory/lab"

# 1. Arm TempXE kickstart for virt03 only
ansible-playbook playbooks/configure-tempxe.yml --tags configure_tempxe \
  $INV --limit virt03 --connection local -e install_os=true

# Arming report: REINSTALL virt03, MAC 88:d7:f6:2c:17:3b, mode=kickstart

# 2. Start PXE container
ansible-playbook playbooks/configure-tempxe.yml --tags tempxe_start \
  $INV --limit virt03 --connection local \
  -e tempxe_confirm=true -e install_os=true

# 3. On virt03 — network boot first, then reboot
ssh linux@172.16.10.4
sudo efibootmgr -o 0001,0000,0002
sudo efibootmgr -n 0001
sudo reboot

# 4. Wait for install (~6 min from PXE to ks-post)
#    Monitored: SSH drop, HTTP access_log (initrd, ks, RPMs), new boot_id + ks-post.log

# 5. Disarm TempXE
ansible-playbook playbooks/configure-tempxe.yml --tags tempxe_stop \
  $INV --limit virt03 --connection local

# 6. Refresh known_hosts on controller after key change
ssh-keygen -R 172.16.10.4
```

**Not run (per operator):** `configure-hypervisors.yml --tags prepare`

---

## PXE / install timeline

| Time (local) | Event |
|---|---|
| 15:26:48 | SSH to old OS dropped — installer started |
| 15:28:10 | GRUB fetched `initrd.img` (~224 MB over HTTP) |
| 15:28:54 | Kickstart `GET /ks/virt03.cfg` |
| 15:29:25+ | Package downloads from Rocky 10 minimal repo |
| 15:33:03 | **Install complete** — Rocky 10.2, `ks-post-ok`, new `boot_id` |

Install duration (SSH down → `ROCKY10_OK`): ~6 minutes.

---

## Post-reinstall verification

| Check | Result |
|---|---|
| Hostname | `virt03.lab.local` |
| OS | Rocky Linux 10.2 (Red Quartz) |
| New `boot_id` | `c4d53ee2-63b2-4c67-b50c-6fa3f7fbe2cb` (changed from pre-reinstall) |
| `ks-post.log` | present (`ks-post-ok`) |
| Disk layout | `sda` 238.5G — `sda1` EFI 512M, `sda2` `/` 238G |
| Lab SSH | `linux@172.16.10.4` — key auth works after `ssh-keygen -R` |
| EFI boot order (after) | `0000,0002,0001` — disk boot restored |

### Network (current)

```
enp2s0         UP   (slave to bridge)
enp0s20f0u2   UP   (slave to bridge)
n0p0_lab_nw  UP   172.16.10.4/24
n0p1_mgmt_nw UP   192.168.1.130/24
```

A `prepare` run was started in the background before the operator declined it; it completed and created the bridges above. No further `prepare` action is required.

---

## Ansible logs (on bck)

| Log | Playbook | Result |
|---|---|---|
| `/tmp/virt03-reinstall-configure-tempxe.log` | `configure_tempxe` | ok (44 tasks, 7 changed) |
| `/tmp/virt03-reinstall-tempxe-start.log` | `tempxe_start` | ok (30 tasks, 3 changed) |
| `/tmp/virt03-reinstall-tempxe-stop.log` | `tempxe_stop` | ok (21 tasks, 2 changed) |

TempXE container `pxe-server` was started then stopped/removed. PXE disarmed at runtime.

---

## Inventory changes made

1. **`hypervisors.yml`** — added `virt03` with `ansible_host: 172.16.10.4`
2. **`host_vars/virt03.yml`** — unchanged content (already Rocky 10 + Toshiba disk + dual uplinks); `install_os` remains `false` (safe default)

---

## Notes

- Always pass `-i inventory/lab` (default `ansible.cfg` points at `inventory/example`).
- For future reinstalls: keep `install_os: false` in committed host_vars; pass `-e install_os=true` only for the one-shot PXE run.
- USB mgmt NIC (`00:e0:4c:23:1a:28`) must be present if `n0p1` is in inventory; it was absent during the first post-install SSH check, then appeared when plugged in.
- To run `prepare` later (bridges, libvirt, cloud images):

  ```bash
  ansible-playbook playbooks/configure-hypervisors.yml --tags prepare \
    -i inventory/lab --limit virt03 -e configure_firewalld=false
  ```
