# YAIDAP lab test results (historical)

**Not the current walkthrough.** Nested VM-first session notes from 2026-08-07
onward (`inventory/lab/`). Topology at the time: virt01 was the Ansible/TempXE
controller; lab-gpu01 was Rocky 9 @ `192.168.1.50`. Do not copy host roles,
PXE bind, or GPU IPs from this file.

Current procedure: [lab-provisioning.md](lab-provisioning.md) (controller **bck**,
`inventory/demo/`). GPU PT: [gpu-passthrough.md](gpu-passthrough.md).
2026-08-12 demo log (also old topology):
[demo-deployment-run.md](demo-deployment-run.md).

The rest of this file is the original lab notebook.

---

# Original notes (2026-08-07)

Living notes for the VM-first lab on existing bare metal. **Reload this file after context compression.**

## Policy (operator decisions)

| Rule | Detail |
|---|---|
| BM prepare | **Caution** — see [prepare-safety.md](prepare-safety.md); single-NIC soak PASS, dual-NIC bond mid-prepare FAIL; skip firewalld on first iron run |
| Primary host | Prefer `192.168.1.210` (`virt02`) for ad-hoc libvirt VMs |
| PXE network | **Only** `172.16.10.0/24` (VLAN 10 / lab). Never provider LAN for DHCP/PXE |
| Path | Ad-hoc libvirt VMs → nested HV YAIDAP tests → later BM soak |
| Physical BM PXE | Deferred to operator (manual) |
| Docs | This file is intended to be committed |

---

## Lab topology (physical)

| Host | Hostname | Provider IP | Lab IP | Role this run |
|---|---|---|---|---|
| BM A | `virt02.otthol.local` | `192.168.1.210` | `172.16.10.3` | Primary libvirt host for test VMs |
| BM B | `virt01.otthol.local` | `192.168.1.225` | `172.16.10.2` | Ansible controller (this machine) |

| L3 | CIDR | L2 | Gateway | Notes |
|---|---|---|---|---|
| Provider / mgmt | `192.168.1.0/24` | untagged | `192.168.1.1` | ISP / day-to-day SSH |
| Lab / internal | `172.16.10.0/24` | **VLAN 10** | `172.16.10.1` | OpenWrt PPPoE PT LAN; **PXE only here** |

### `virt02` (`192.168.1.210`) — leave BM bridges alone

| Interface | Role | MAC | Address |
|---|---|---|---|
| `enp0s31f6` | Physical; slave of mgmt bridge | `80:e8:2c:9d:ab:99` | (bridged) |
| `enp0s31f6.10` | VLAN 10; slave of lab bridge | same | (bridged) |
| `n0p0_mgmt_nw` | Bridge (provider) | same | `192.168.1.210/24` |
| `n0p0_homelab_nw` | Bridge (lab) | same | `172.16.10.3/24` |

- Default route on virt02: via `172.16.10.1` (metric 100); mgmt on-link metric 500.
- Nested virt enabled; 8 CPU / 30 GiB RAM; libvirt + qemu-kvm present.
- User `linux`: passwordless sudo + SSH key from controller.
- Storage: pools `boot`, `images`, `local` (`/opt/local`). Cloud image: `/var/lib/libvirt/images/Rocky-9-GenericCloud-Base.qcow2`.

### `virt01` (`192.168.1.225`) controller

Same YAIDAP-style bridges (`n0p0_mgmt_nw` / `n0p0_homelab_nw`). Wi‑Fi `wlp3s0` down.

Controller SSH pubkey (also injected into guests):

```text
ssh-rsa AAAAB3NzaC1yc2EAAAADAQABAAABgQDDjpYJ+UqKhJ/3+p7jEbbv00K6bSrHWSMkm9yQmiKDE57JWmTnIcO7s74PxXc+slGtNqhJpBrg1/2+p7mnZyhECHU3LYSoV+L/XKL93XD+EmbHa7ZnpB7pt+4FLkhtlc+ixqL41Uro5LNpk5WHs++PzkbC8bpRhtpnlUFg0tJ+/NfraarpTm5j4whbvNnU0GN56NnFRNHnuTr7WgRw8ZxlywP8JuCFdhRM3GKxuA1aWGdSz01idV9prH4WY4xjNuFMAjw5uc9wpQ1Hr9gS3KcQbMki8KqNc0/JqN2uxQ4K5cG8fLUAichHTjC1NY773VtF/arvebhU8zjud+cHJDXbSuQ91WQJD7Uwr9O8uNr0TGf1rrqnIZnV2r1anKb4eI5Oxfm9nIFd+s9sY7VhCr7iYlruT+4FbLeaupbeZS7TL5hCg+/KAPnnSvY3FeIT0yONaK73OygsE+2u0DCBkKmovgZNBKjVuuSKIXVJiVbUKBhJ8KZk9nrD+xasEx/eAFs= linux@virt01.otthol.local
```

---

## Host tweaks required for ad-hoc libvirt (not YAIDAP prepare)

On **virt02**, QEMU bridge helper initially only allowed `virbr0`. Added:

```text
# /etc/qemu-kvm/bridge.conf and /etc/qemu/bridge.conf
allow n0p0_mgmt_nw
allow n0p0_homelab_nw
allow virbr0
```

Lab artifacts on virt02: `/opt/local/yaidap-lab/` (disks, cloud-init ISOs). Nested HV disk later moved to `/var/lib/libvirt/images/yaidap-hv01.qcow2` (more reliable than `/opt/local` overlay for that guest).

---

## Ad-hoc VMs on virt02

| VM | Purpose | NICs | IPs observed | Notes |
|---|---|---|---|---|
| `yaidap-smoke01` | Ad-hoc cloud-init smoke | mgmt + lab | `192.168.1.218`, `172.16.10.206` | **PASS** SSH as `linux` |
| `yaidap-hv01` | Nested HV under YAIDAP test | mgmt + 2× lab | `192.168.1.215` (eth0), lab via bond/bridge | **PASS** nested `/dev/kvm` + VMX |
| `yaidap-pxe01` | Fake BM Rocky PXE | **lab only** | (PXE until install) | MAC `52:54:00:7b:ca:6f`, boot network,hd |
| `yaidap-pve01` | Fake BM Proxmox PXE AI | **lab only** | `172.16.10.106` after install | MAC `52:54:00:a1:b2:c3`, PVE 8.4.0, nested `/dev/kvm` |

Nested HV NIC map (after cloud-init):

| Guest NIC | Parent bridge | MAC | Role |
|---|---|---|---|
| eth0 | `n0p0_mgmt_nw` | `52:54:00:3c:12:6e` | SSH / mgmt (do not rewire) |
| eth1 | `n0p0_homelab_nw` | `52:54:00:41:98:94` | Bond member |
| eth2 | `n0p0_homelab_nw` | `52:54:00:e2:21:a6` | Bond member |

**Lesson:** first `yaidap-hv01` overlay under `/opt/local/yaidap-lab` stayed ~393 KiB and never DHCP’d; recreate under `/var/lib/libvirt/images` worked. STP forward delay (~15s) also delays first DHCP.

---

## Inventory used for YAIDAP nested tests

Path: `inventory/lab/` (committed lab inventory; DHCP guest IPs may drift — pin if needed).

- Hypervisor: `nested-hv01` → `192.168.1.215`
- Guest: `nested-vm01` → `172.16.10.150` on `n0p1_lab_nw`
- Fake BM: `pxe-test01` → MAC of `yaidap-pxe01`, `install_os: true`
- Nested networks use **empty VLAN tags** (parent already split VLANs into bridges)
- Bond uplink `n0p1` mode `active-backup`, members `n0p1m0`/`n0p1m1` → eth1/eth2
- `allow_management_nic_rewire: false`
- `tempxe_dhcp_mode: proxy`, `tempxe_server_ip: 172.16.10.2` (controller lab IP)
- Required extra var: `cloudinit_password` (template has no role default)

Commands:

```bash
ansible-galaxy collection install -r requirements.yml
ansible-playbook -i inventory/lab playbooks/validate-all.yml --tags validate
ansible-playbook -i inventory/lab playbooks/configure-hypervisors.yml --tags prepare --limit nested-hv01
ansible-playbook -i inventory/lab playbooks/provision-vms.yml --tags create --limit nested-vm01
ansible-playbook -i inventory/lab playbooks/provision-vms.yml --tags destroy --limit nested-vm01
ansible-playbook -i inventory/lab playbooks/configure-tempxe.yml --tags configure_tempxe --limit pxe-test01
```

---

## Test matrix status

| # | Case | Status | Result / notes |
|---|---|---|---|
| 0 | Discovery BM bridges / libvirt | **PASS** | Topology above |
| 1 | Ad-hoc `yaidap-smoke01` + SSH | **PASS** | Retest 2026-08-07 afternoon |
| 2 | Ad-hoc nested `yaidap-hv01` + SSH + nested KVM | **PASS** | Still up; prepare retest OK |
| 3 | Ad-hoc `yaidap-pxe01` PXE-first lab NIC | **PASS** | Used for tempxe retest |
| 4 | `validate-all --tags validate` | **PASS** | Retest |
| 5 | Nested HV YAIDAP `prepare` | **PASS** | Retest: `failed=0`; bridge `n0p1`→`n0p1_lab_nw` healthy |
| 6 | Nested NIC bonding + failover | **PASS** | eth1 down → eth2 active; lab GW OK |
| 7 | YAIDAP guest `create` / `destroy` | **PASS** | create→SSH→destroy→recreate |
| 8 | tempxe + fake-BM PXE on lab | **PASS** | SELinux Enforcing, `container_t`; kickstart + discovery |
| 9 | BM `prepare` | **CAUTION** | See [prepare-safety.md](prepare-safety.md); nested PASS; BM single-NIC PASS; dual-NIC bond FAIL |
| 10 | Physical BM PXE | **DEFERRED** | Operator |

### Full retest log (2026-08-07 ~15:00–15:30 CEST)

| Step | Result |
|---|---|
| validate-all | PASS |
| smoke SSH `.218` | PASS |
| prepare `nested-hv01` | PASS (`ok=63 failed=0`) |
| bond failover | PASS |
| destroy / create / destroy / recreate `nested-vm01` | PASS (SSH `172.16.10.150`) |
| tempxe build (system storage) | PASS |
| tempxe start (Enforcing, `:Z` content dir) | PASS (`container_t`) |
| tempxe kickstart | PASS (`172.16.10.151`) |
| tempxe discovery | PASS (`20260807T132617Z__pxe-test01__5254007bca6f.tgz`) |

---

## Bugs / gaps found

### 1. Rocky cloud image URL 404 (blocking `prepare` end)

`roles/configure-hypervisor/defaults/main.yml` pointed at `/pub/rocky/9.3/images/...` → HTTP 404.

**Fix applied:** use `/pub/rocky/9/images/x86_64/Rocky-9-GenericCloud.latest.x86_64.qcow2`.

Workaround used in lab: copied parent’s GenericCloud qcow2 to nested `/opt/local/rocky-9.qcow2`.

### 2. Bond uplink not correctly enslaved to bridge by prepare

**Fixed (2026-08-12):** bridge scripts now attach bond uplinks correctly (bond
connection as bridge port for untagged; VLAN on bond for tagged). Previously
`nmcli_create_bridge.sh.j2` created an ethernet `bridge-slave` profile for
`ifname=n0p1` while a separate **bond** connection already owned `n0p1`. Result
after prepare:

- Bond `n0p1` UP with IP
- Bridge `n0p1_lab_nw` DOWN / NO-CARRIER
- `slave-n0p1-to-n0p1_lab_nw` inactive

**Manual fix that worked:** set bond connection `n0p1` itself as `connection.master=n0p1_lab_nw` / `slave-type=bridge`, `ipv4.method=disabled`, put addressing on the bridge only.

### 3. `cloudinit_password` undefined

`configure-provisioning/templates/user-data.j2` requires `cloudinit_password` but role defaults only set `cloudinit_user`. Create failed until set in lab inventory.

### 4. tempxe `include_vars` path broken inside role

`include_vars: ./roles/configure-tempxe/defaults/isos.yaml` fails (searched under role path).

**Fix applied:** `{{ role_path }}/defaults/isos.yaml` (two places).

### 5. tempxe does not auto-start container

Role **builds** `tempxe:rocky9` and **prints** `podman run ...`; operator must start it. Use **proxy** mode when OpenWrt already serves DHCP on lab.

### 6. firewalld zone pollution (observed)

After prepare, `firewall-cmd --get-active-zones` showed `lab` containing `eth0 eth1 eth2 n0p1 n0p1_lab_nw` — broader than intended. Worth tightening later.

### 7. tempxe writes under `playbooks/roles/...` (wrong tree)

Tasks use `./roles/configure-tempxe/container/...`. With playbooks under `playbooks/`, Ansible CWD resolves that to **`playbooks/roles/configure-tempxe/container/`** (duplicate tree), not `roles/configure-tempxe/container/`. Added `playbooks/roles/` to `.gitignore`.

### 8. Podman / SELinux for tempxe

**Build failure under `$HOME` storage:** custom `--root ~/.podman-tempxe-root` labels layers `user_home_t` → `cannot apply additional memory protection` on libc. **Fix:** use Podman **system** storage (empty `tempxe_podman_root` / default `/var/lib/containers`). No `label=disable`.

**ISO bind mount:** loop-mounted ISO is `iso9660_t` (read-only); `:Z` cannot relabel it and httpd in `container_t` gets **403**. **Fix:** copy ISO tree to a writable dir (lab: `/var/lib/yaidap-tempxe/rocky-9`), `semanage fcontext -t container_file_t`, `restorecon`, mount with `:ro,Z`. Container runs as `container_t` with SELinux **Enforcing**.

### 9. Controller (virt01) Calico / multi-homed ProxyDHCP

Earlier: tempxe `--net=host` on virt01 appeared to ignore lab DHCP Discovers. Root cause was **not Calico DROP rules** (host endpoint chains empty for DHCP) but **dnsmasq listening on all interfaces without a usable ProxyDHCP `pxe-service`**.

**Fix (in role):** `tempxe_bind_interface` → `interface=` + `bind-interfaces` in `dnsmasq.conf.j2`, plus `pxe-service` for BIOS/UEFI. Lab sets `tempxe_bind_interface: n0p0_homelab_nw`.

**Retest:** tempxe container on virt01 binds DHCP as `0.0.0.0%n0p0_homelab_nw:67`; fake-BM PXE install + discovery both succeeded against `172.16.10.2`.

### 10. tempxe dnsmasq proxy template (fixed)

Stock generated `dnsmasq.conf` previously lacked interface bind + `pxe-service`. Now emits both when `tempxe_bind_interface` is set. Also generates MAC-based `pxelinux.cfg/01-…` and `default` for BIOS clients.

### 11. Rocky PXE stage2 needs large ramdisk / guest RAM

With ~3 GiB guest RAM, Anaconda/dracut failed fetching `install.img` (~1.2 G): serial `No space left on device`. Discovery/install append already uses `ramdisk_size=16777216`; fake-BM guests still need enough RAM (lab used **8 GiB**). Install path in `default.j2` does not always pass `ramdisk_size` (discovery does).

### 12. Large initrd over TFTP often fails

Prefer iPXE chain to HTTP for kernel/initrd (lab: `boot.ipxe`).

---

## TempXE / fake-BM result (lab VLAN only)

| Step | Result |
|---|---|
| ISO download + mount | PASS (`rocky-9.iso` ~2.6G) |
| `podman build tempxe:rocky9` | **PASS** on system storage, SELinux Enforcing (no `label=disable`) |
| ProxyDHCP on virt01 (Calico) | **PASS** after bind-iface + `pxe-service` (`0.0.0.0%n0p0_homelab_nw:67`) |
| TFTP + HTTP (tempxe httpd) | **PASS** — content from `/var/lib/yaidap-tempxe/rocky-9:ro,Z` |
| Anaconda start | **PASS** — serial installer via tempxe pxelinux |
| Full kickstart (tempxe) | **PASS** — Rocky 9.8; SSH `linux@172.16.10.151`; SELinux Enforcing |
| Discovery PXE (tempxe) | **PASS** — `20260807T132617Z__pxe-test01__5254007bca6f.tgz` in container |
| Provider LAN DHCP | No PXE client traffic on `n0p0_mgmt_nw` for this MAC |

Fake BM: domain `yaidap-pxe01`, MAC `52:54:00:7b:ca:6f`, bridge `n0p0_homelab_nw` only. Lab host uses `legacy: true` (SeaBIOS/pxelinux).

### Kickstart / discovery notes

- Guest needs **≥8 GiB** + `ramdisk_size=16777216` for Rocky `install.img`.
- After ks `reboot`, network-first boot loops; stock ks posts webhook to disable pxelinux cfg (API). Lab also stopped container dnsmasq / switched boot to `hd`.
- Discovery = same Anaconda + `discovery.ks.j2` `%pre` POST to `:18080/discovery`.
- Artifact path fixed to `{{ role_path }}/container` (was CWD-relative `./roles/...`, which created empty `playbooks/roles/configure-tempxe` shadow role).

Runtime used for SELinux-enforcing tempxe proof (virt01):

```text
# one-time: copy ISO tree off the loop mount and label for containers
sudo rsync -a roles/configure-tempxe/container/rocky-9/ /var/lib/yaidap-tempxe/rocky-9/
sudo semanage fcontext -a -t container_file_t '/var/lib/yaidap-tempxe(/.*)?'
sudo restorecon -Rv /var/lib/yaidap-tempxe

sudo podman run -d --replace --name pxe-server --net=host \
  --cap-add=NET_ADMIN --cap-add=NET_RAW \
  -v /var/lib/yaidap-tempxe/rocky-9:/var/pxe/rocky-9:ro,Z \
  tempxe:rocky9
# ProcessLabel=...:container_t:...  (Enforcing)
```


---

## Nested HV desired steady state (after manual bond→bridge fix)

```text
eth0          192.168.1.215/24   # SSH / mgmt DHCP
eth1, eth2    slaves of bond n0p1 (active-backup)
n0p1          master of bridge n0p1_lab_nw (no IPv4)
n0p1_lab_nw   172.16.10.105/24   # lab / VM bridge
libvirtd      active
```

Bond failover check: `ip link set eth1 down` → active slave becomes eth2; ping `172.16.10.1` OK.

---

## Session log (abbreviated)

1. Discovery of virt01/virt02 bridges; confirmed SSH + nested virt on virt02.
2. Allowed QEMU bridges; created smoke / hv / pxe ad-hoc VMs.
3. Installed collections; `validate-all` PASS.
4. Built `inventory/lab`; ran prepare on `nested-hv01` → fail on image 404; bond created; bridge not carrying.
5. Fixed bond→bridge manually; failover PASS.
6. Fixed image URL default; copied image; create/destroy `nested-vm01` PASS.
7. Tempxe build + ProxyDHCP workarounds; fake BM reached Anaconda over lab VLAN.
8. Retest with lab stand-ins: iPXE+HTTP, 8 GiB RAM → full kickstart + discovery PASS.
9. Fixed tempxe ProxyDHCP bind/`pxe-service`, artifact paths; SELinux via system storage + labeled content dir; **full matrix retest PASS** (prepare, bond, create/destroy, tempxe install+discovery).
10. **Proxmox PXE AI + `provisioning_provider: proxmox` create/destroy PASS** (2026-08-09) — see below.
11. **Discovery notes + generic Linux playbook PASS** (2026-08-09) — `discover-hosts.yml` on Rocky `nested-hv01` and Debian/Proxmox `pxe-pve01`; `notes` includes motherboard/CPU/disk vendor/GPU ids.
12. **Bare-metal GPU passthrough PASS** (2026-08-09) — `lab-gpu01` prepare + create `gpu-pt-vm01` with GTX 1650 hostdevs.
13. **TempXE lifecycle safety** (2026-08-10) — `tempxe_status` / `tempxe_start` (confirm) / `tempxe_stop` arming report + container disarm; full lifecycle test PASS on `pxe-test01`.
14. **Rocky 10 TempXE + Rocky 9 regression** (2026-08-11) — dual fake-BM on virt02 (`192.168.1.210`) PASS; see below.
15. **Proxmox 9 TempXE + Proxmox 8 regression** (2026-08-11) — dual fake-BM on virt02 PASS; see below.
16. **Proxmox 8/9 guest create/destroy + empty-NIC manual** (2026-08-11) — PASS; see below.

---

## Rocky 10 TempXE + Rocky 9 regression (2026-08-11)

Hypervisor for fake BM: **virt02** `192.168.1.210` (domains `yaidap-pxe01`, `yaidap-pxe-r10` on `n0p0_homelab_nw`). TempXE on virt01 lab IP `172.16.10.2`.

| Host | Domain | MAC | IP | Result |
|---|---|---|---|---|
| `pxe-test01` | `yaidap-pxe01` | `52:54:00:7b:ca:6f` | `172.16.10.151` | **PASS** Rocky 9.8, user `linux` + SSH key |
| `pxe-test-r10` | `yaidap-pxe-r10` | `52:54:00:7b:ca:70` | `172.16.10.155` | **PASS** Rocky 10.2, user `linux` + SSH key, CPU host-passthrough |

### Fixes landed

- Catalog: `rocky-10` minimal ISO in `roles/configure-tempxe/defaults/isos.yaml`; GenericCloud URL for prepare.
- Multi-OS `configure_tempxe`: collect required ISO names in one Jinja pass (loop+`hostvars` mid-task kept only the last OS).
- Kickstart: `rootpw --allow-ssh` only on EL10+; **do not** put `--allow-ssh` on `sshpw` (Anaconda aborts).
- Kickstart `%post`: webhook **both** IP-hex and `01-<mac>` pxelinux files (MAC is preferred by clients; IP-only disarm caused reinstall loops).
- Headless PXE: `default linux` / `prompt 0` + `console=ttyS0` (vesamenu needs VGA).
- Lab fake-BM NICs: **e1000 + `pxe-e1000.rom`** on virt02 — virtio without an explicit PXE ROM did not DHCP/PXE under SeaBIOS.

```bash
ansible-playbook -i inventory/lab playbooks/configure-tempxe.yml \
  --tags configure_tempxe --limit 'pxe-test01,pxe-test-r10' -e cloudinit_password=yaidap-lab-only
ansible-playbook -i inventory/lab playbooks/configure-tempxe.yml \
  --tags tempxe_start --limit 'pxe-test01,pxe-test-r10' -e tempxe_confirm=true
# boot yaidap-pxe01 + yaidap-pxe-r10 on 192.168.1.210, then:
ansible-playbook -i inventory/lab playbooks/configure-tempxe.yml --tags tempxe_stop
```

---

## Proxmox 8 + Proxmox 9 TempXE (2026-08-11)

Hypervisor for fake BM: **virt02** `192.168.1.210`. TempXE on `172.16.10.2`.

| Host | Domain | MAC | IP | Result |
|---|---|---|---|---|
| `pxe-pve01` | `yaidap-pve01` | `52:54:00:a1:b2:c3` | `172.16.10.106` | **PASS** PVE **8.4.0** (Debian 12), root SSH key |
| `pxe-pve9` | `yaidap-pve9` | `52:54:00:a1:b2:c4` | `172.16.10.107` | **PASS** PVE **9.2.x** (Debian 13), root SSH key |

### Notes / fixes

- Catalog: `proxmox-9` → `proxmox-ve_9.2-1.iso`; keep `proxmox-8` `8.4-1`.
- Embedded initrd rebuild: `zstd -f` / `rm -f` so force-rebuild works when the AI image already exists.
- Lab NICs: e1000 + `pxe-e1000.rom` (SeaBIOS PXE).
- Pin `proxmox_ai.network_source: from-answer` for stable `.106` / `.107`.
- Installer may write `bridge-ports ens1` while the installed OS names the NIC `enp16s1` (q35 PCI path). First-boot mgmt script rewrites `bridge-ports` by MAC (`fix_mgmt_bridge`, default on). This lab run fixed interfaces offline once; reinstalls should self-heal via first-boot.
- After AI webhook, prefer HD-first boot on the domain (network-first + `sanboot`-only iPXE can strand virt guests).

```bash
ansible-playbook -i inventory/lab playbooks/configure-tempxe.yml \
  --tags configure_tempxe --limit 'pxe-pve01,pxe-pve9' \
  -e cloudinit_password=yaidap-lab-only -e tempxe_proxmox_rebuild_initrd=true
ansible-playbook -i inventory/lab playbooks/configure-tempxe.yml \
  --tags tempxe_start --limit 'pxe-pve01,pxe-pve9' -e tempxe_confirm=true
# boot yaidap-pve01 + yaidap-pve9 on 192.168.1.210, then:
ansible-playbook -i inventory/lab playbooks/configure-tempxe.yml --tags tempxe_stop
```

---

## Proxmox 8/9 guest create/destroy + manual NIC (2026-08-11)

Hypervisors: `pxe-pve01` (PVE 8.4.0 @ `172.16.10.106`), `pxe-pve9` (PVE 9.2.2 @ `172.16.10.107`).

| Guest | HV | IP | Result |
|---|---|---|---|
| `pve-guest01` | `pxe-pve01` | `172.16.10.153` | **PASS** create → SSH → destroy |
| `pve-guest09` | `pxe-pve9` | `172.16.10.154` | **PASS** create → SSH → destroy |

Both guests use two virtio NICs on `vmbr0`: primary static inventory IP; secondary `ip: ""`.

### NIC without IP → manual/empty (not DHCP)

- Proxmox cloud-init defaults missing `ipconfigN` to DHCP. YAIDAP now sets `ipconfigN=ip=manual` for empty IPs and publishes a **cicustom** nocloud network snippet (`subnets: []`) because stock PVE generators break on `ip=manual` (`not a CIDR`).
- Verified in guests: `eth0` `ipv4.method=manual` with static address; `eth1` `ipv4.method=disabled` / no IPv4 (no DHCP lease).
- Libvirt `network-config.j2` updated the same way (empty subnets unless static/`infra_dhcp`).
- Also fixed default non-GPU machine type: `pc` (not `i440fx`, rejected by current qm).

```bash
ansible-playbook -i inventory/lab playbooks/provision-vms.yml --tags create --limit 'pve-guest01,pve-guest09'
ansible-playbook -i inventory/lab playbooks/provision-vms.yml --tags destroy --limit 'pve-guest01,pve-guest09'
```

---

## Proxmox PXE + provider (2026-08-09)

### What was tested

| Step | Result |
|---|---|
| Tempxe build for `os: proxmox-8` / `proxmox_ai` | **PASS** — embedded `initrd.withiso.ai.img` (~1.5 GiB) |
| ProxyDHCP → host iPXE script (not pxelinux) | **PASS** — `boot-pxe-pve01.ipxe` |
| Kernel via TFTP + initrd via HTTP | **PASS** |
| Automated install to fake BM `yaidap-pve01` | **PASS** — PVE 8.4.0, `vmbr0` @ `172.16.10.106` |
| Post-install webhook strips install from iPXE | **PASS** — local `sanboot` only |
| `provisioning_provider: proxmox` create `pve-guest01` | **PASS** — VMID 100, `local-lvm`, virtio NIC on `vmbr0` |
| Destroy same guest | **PASS** |

Inventory model unchanged: same `uplinks` / `disks` / `networks`; provider selected with `provisioning_provider: libvirt|proxmox` + `proxmox_bridge_map` on the HV.

### Lab artifacts

| Item | Detail |
|---|---|
| Domain | `yaidap-pve01` on virt02 (`n0p0_homelab_nw`, MAC `52:54:00:a1:b2:c3`) |
| Inventory | `inventory/lab/host_vars/pxe-pve01.yml`, `pve-guest01.yml` |
| HV IP after AI | DHCP `172.16.10.106` (OpenWrt); SSH `root` via `ssh_pubkey` |
| Storage note | Directory `local` does **not** support VM images on this install; use `local-lvm` in guest `disks[].storage` |

### Fixes landed this session

- dnsmasq: `proxmoxai` tag + per-host `pxe-service`/`dhcp-boot` → `boot-<host>.ipxe`; exclude Proxmox from generic pxelinux service
- `proxmox-boot.ipxe.j2`: TFTP kernel + HTTP embedded initrd (ISO path `/vmlinuz` does not exist on HTTP Alias)
- ISO download: `curl -k` (Proxmox CDN cert/hostname mismatch under wget)
- Embedded initrd build: `become: true` (cpio device nodes) + correct `init` patch whitespace; faster `zstd -10`
- Unmount ISO before recreating mountpoint (RO remount idempotency)
- Uplink normalize: prefer `networks[].model` over uplink default (`virtio`)

### Operator run notes

```bash
ansible-playbook -i inventory/lab playbooks/configure-tempxe.yml --tags configure_tempxe --limit pxe-pve01
# Proxmox kernel/initrd are baked into the image; no ISO :Z bind needed:
sudo podman run -d --replace --name pxe-server --net=host \
  --cap-add=NET_ADMIN --cap-add=NET_RAW tempxe:rocky9
# Start fake BM (network boot), wait for install + webhook, then:
ansible-playbook -i inventory/lab playbooks/provision-vms.yml --tags create --limit pve-guest01
ansible-playbook -i inventory/lab playbooks/provision-vms.yml --tags destroy --limit pve-guest01
```

---

## Discovery notes + generic Linux (2026-08-09)

| Case | Result |
|---|---|
| Shared collector `yaidap_discover.sh` | **PASS** — writes `notes.json` (system/board/BIOS/CPU/memory/disks/gpus/nics) |
| `playbooks/discover-hosts.yml --tags check_host_details` on Rocky 9 (`nested-hv01`) | **PASS** |
| Same on Debian 12 / PVE (`pxe-pve01`) | **PASS** |
| Generated `notes` (YAML + `*.notes.json`) | Motherboard/CPU/disk vendor (`0x1af4`)/GPU ids outside inventory schema |
| Tempxe discovery KS | Embeds/fetches same collector; publishes under `/discovery-helper/` |

```bash
ansible-playbook -i inventory/lab playbooks/discover-hosts.yml \
  --tags check_host_details --limit nested-hv01,pxe-pve01
# Output: inventory/lab/generated/host_vars/<host>.yml (+ .notes.json)
```

---

## Multi-disk / multi-NIC / bond — nested-hv01 (2026-08-10)

Regression guest `nested-md-vm01` (`172.16.10.152` / secondary NIC `172.16.10.154`) on `nested-hv01`.

| Step | Result |
|---|---|
| Host bond `n0p1` (eth1+eth2 active-backup) already prepared | **PASS** — both slaves up |
| Bond failover (bring down active slave eth2 → eth1) | **PASS** — guests `.150`/`.152` stayed reachable |
| Idempotent `prepare` on `nested-hv01` | **PASS** (`failed=0`) |
| `create` multi-disk (`vda` 15G boot + `vdb` 8G data) | **PASS** |
| `create` multi-NIC (2× virtio → `n0p1_lab_nw`, cloud-init static) | **PASS** — eth0=.152, eth1=.154 |
| Format/mount data disk XFS in guest | **PASS** |
| `destroy` + `create` recreate | **PASS** — both disks + both NICs restored |

```bash
ansible-playbook -i inventory/lab playbooks/provision-vms.yml \
  --tags create --limit nested-md-vm01
# SSH: linux@172.16.10.152
```

Caveat: cloud-init emits a default gateway on **each** cloud-init NIC (dual defaults, metrics 100/101). Fine for same-L3 dual-homing tests; prefer one cloud-init NIC for production guests.

---

## Bare-metal Rocky libvirt GPU PT — lab-gpu01 (2026-08-10)

Host reinstalled Rocky 9.8 via TempXE; libvirt prepare + VFIO; guest `gpu-pt-vm01` @ `192.168.1.180`.

| Step | Result |
|---|---|
| TempXE Rocky BM install (legacy PXE) | **PASS** (after KS/cmdline fixes) |
| `prepare` + `prepare_gpu_passthrough` (single-NIC bridge) | **PASS** — GPU on `vfio-pci` |
| Libvirt create + `nvidia-smi` (driver 580.159.04, GTX 1650) | **PASS** |
| Dual-NIC bond mid-prepare on BM | **FAIL** — SSH dropped before bridge IP; deferred to single-NIC |

---

## Bare-metal GPU passthrough — lab-gpu01 (2026-08-09)

Host: Rocky 9.8 ASRock H310CM-HDV / i5-8400 / GTX 1650 (`10de:1f82` + audio `10de:10fa`). SSH on `192.168.1.50` (`enp2s0`); do **not** bridge the management NIC.

| Step | Result |
|---|---|
| Discovery → `inventory/lab/generated/host_vars/lab-gpu01.yml` | **PASS** |
| `configure-hypervisors --tags prepare_gpu_passthrough` | **PASS** — `intel_iommu=on iommu=pt`; both funcs on `vfio-pci`; nouveau blacklisted |
| `configure-hypervisors --tags prepare` | **PASS** — libvirt + isolated `yaidapbr0` @ `172.16.10.50` on `yaidap-dummy0` |
| `provision-vms --tags create --limit gpu-pt-vm01` | **PASS** — domain running |
| QEMU `info pci` shows `10de:1f82` / `10de:10fa` as `hostdev0`/`hostdev1` | **PASS** |
| In-guest: sysfs `0000:00:06.0`=`10de:1f82` bound to `nouveau`; audio `10de:10fa` to `snd_hda_intel` | **PASS** (after bridge reachability) |
| In-guest proprietary: `nvidia-smi` shows **GTX 1650** (driver 610.57.04, 4096 MiB) | **PASS** (CUDA repo + DKMS; rebuilt for running kernel) |

### Fixes / inventory notes

- Grubby kernel-arg apply must keep `--args=...` quoted (`shell`, not split `command`).
- Blacklist **nouveau** as well as nvidia on hosts that use the open driver.
- Interface IP validation allows empty IP (VM-only bridges without a host address).
- Create resolves guest `bridge_name` from the selected hypervisor uplink when unset.
- Guest stays on isolated `yaidapbr0` (no lab L3 reachability from the controller by design).

```bash
ansible-playbook -i inventory/lab playbooks/configure-hypervisors.yml \
  --tags prepare_gpu_passthrough,prepare --limit lab-gpu01
ansible-playbook -i inventory/lab playbooks/provision-vms.yml \
  --tags create --limit gpu-pt-vm01
# Verify (become):
ansible lab-gpu01 -i inventory/lab -b -m shell \
  -a 'virsh list --all; virsh qemu-monitor-command gpu-pt-vm01 --hmp "info pci"'
```

---

## Demo lab GPU PT — lab-gpu01 Rocky 10 then PVE 9 (2026-08-18)

Controller **bck**, inventory `inventory/demo/`, host `172.16.10.7`. Procedure:
[gpu-passthrough.md](gpu-passthrough.md). Logs `inventory/demo/logs/80-*` … `94-*`.

| Step | Result |
|---|---|
| Rocky 10 TempXE (`legacy: true`) | **PASS** (first PXE needed physical F12) |
| `prepare` + `prepare_gpu_passthrough` | **PASS** — `vfio-pci` on `10de:1f82` / `10de:10fa` |
| Create `gpu-pt-vm01` @ `.178` | **PASS** |
| In-guest nouveau + snd_hda_intel | **PASS** after `kernel-modules` |
| Destroy libvirt GPU guest | **PASS** |
| PVE 9 TempXE HTTP ISO | **PASS** — 9.2.2 |
| PVE prepare + VFIO | **PASS** |
| Create `gpu-pt-pve01` VMID 100 @ `.179` | **PASS** |
| In-guest nouveau + snd_hda_intel | **PASS** after `kernel-modules` + extra sshkeys |

---

## Next actions (historical list — do not treat as current backlog)

The demo walkthrough and GPU PT soak on `inventory/demo/` superseded most of
these. Remaining product gaps live in [README.md](../README.md) (partly tested /
not there) and [KNOWN_LIMITATIONS.md](../KNOWN_LIMITATIONS.md).

1. Optionally teach `configure-tempxe` to stage ISO content under a `container_file_t` path (instead of documenting the rsync by hand).
2. Optionally auto-start tempxe container from the role (today it only prints `podman run`).

---

## Related

- [gpu-passthrough.md](gpu-passthrough.md)
- [discovery-to-create.md](discovery-to-create.md)
- [prepare-safety.md](prepare-safety.md)
- [testing-strategy.md](testing-strategy.md)
- [inventory-model.md](inventory-model.md)
- [getting-started.md](getting-started.md)
- Current lab inventory: `inventory/demo/`
- Historical nested inventory: `inventory/lab/`
