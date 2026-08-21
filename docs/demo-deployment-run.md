# Demo deployment run log — 2026-08-12 (historical)

**This log is not the current walkthrough.** Do not copy its playbook limits,
PXE L2, or host roles. Topology at the time: virt01 was the Ansible/TempXE
controller; virt02 Rocky; virt03 targeted as Proxmox; USB wiring differed;
PXE was attempted on provider `mgmt_nw`. Follow
[demo-deployment.md](demo-deployment.md) for the current empty-inventory →
discovery → install → prepare → guests procedure (controller **bck**,
PXE on untagged `lab_nw`). See [lab-provisioning.md](lab-provisioning.md).

Live execution on **virt01** (then the controller). Verbose Ansible `*.log`
files under [`inventory/demo/logs/`](../inventory/demo/logs/) are local-only
(gitignored). The failed PXE-discovery notes are
[11-pxe-discovery-attempt.md](../inventory/demo/logs/11-pxe-discovery-attempt.md).

---

## Session summary

| Item | Result |
|---|---|
| Controller | `virt01.otthol.local` @ `192.168.1.225` |
| Inventory | `inventory/demo/` |
| Step 3 validate | **PASS** |
| Step 5 TempXE discovery build | **PASS** — armed virt02 + virt03 MACs |
| Step 5 TempXE start | **PASS** — container ran, then **stopped** (disarmed) |
| Step 6 PXE discovery | **ATTEMPTED** — no tarballs; hosts unreachable after reboot — [details](../inventory/demo/logs/11-pxe-discovery-attempt.md) |
| Step 6 SSH discovery virt02 | **PASS** — notes + draft host_vars written |
| Step 6 SSH discovery virt03 | **PASS** (retry) — notes + draft host_vars written |
| Step 9 prepare virt02 | **PASS** (`ok=65 changed=4`) |
| Step 10 demo-vm-rocky | **PASS** — already running @ `172.16.10.170` |
| Step 8–10 virt03 / demo-vm-pve | **BLOCKED** — Proxmox not installed; virt03 may need console recovery after PXE attempt |

---

## Automated commands (with log files)

All run from `/home/linux/yaidap` on virt01.

### Step 3 — Validate

```bash
ansible-playbook -vv playbooks/validate-all.yml --tags validate -i inventory/demo
```

| | |
|---|---|
| Log | [01-validate.log](../inventory/demo/logs/01-validate.log) (178 lines) |
| Result | `ok=12 failed=0` |

### Step 4 — Discovery host_vars applied

```bash
cp inventory/demo/examples/01-discovery/host_vars/virt02.yml inventory/demo/host_vars/virt02.yml
cp inventory/demo/examples/01-discovery/host_vars/virt03.yml inventory/demo/host_vars/virt03.yml
```

### Step 5 — Build TempXE (discovery mode)

```bash
ansible-playbook -vv playbooks/configure-tempxe.yml \
  --tags configure_tempxe -i inventory/demo --limit virt02,virt03
```

| | |
|---|---|
| Log | [02-configure-tempxe-discovery.log](../inventory/demo/logs/02-configure-tempxe-discovery.log) (546 lines) |
| Result | `virt02 ok=39 changed=8`, `virt03 ok=10 changed=3` |
| Arming | `DISCOVERY PXE: virt02, virt03` — MACs `80:e8:2c:9d:ab:99`, `88:d7:f6:2c:17:3b` |

### Step 5 — TempXE status

```bash
ansible-playbook -vv playbooks/configure-tempxe.yml \
  --tags tempxe_status -i inventory/demo --limit virt02,virt03
```

| | |
|---|---|
| Log | [03-tempxe-status.log](../inventory/demo/logs/03-tempxe-status.log) (148 lines) |
| Result | Container was `absent` before start |

### Step 5 — TempXE start (then later stop)

```bash
ansible-playbook -vv playbooks/configure-tempxe.yml \
  --tags tempxe_start -i inventory/demo --limit virt02,virt03 -e tempxe_confirm=true
```

| | |
|---|---|
| Log | [03b-tempxe-start.log](../inventory/demo/logs/03b-tempxe-start.log) (210 lines) |
| Result | `podman run … tempxe:rocky9` — container **running** |
| ISO bind | `-v /var/lib/yaidap-tempxe/rocky-9:/var/pxe/rocky-9:ro,Z` |

**Disarm (run after session — accidental PXE protection):**

```bash
ansible-playbook -vv playbooks/configure-tempxe.yml \
  --tags tempxe_stop -i inventory/demo
```

| | |
|---|---|
| Log | [07-tempxe-stop.log](../inventory/demo/logs/07-tempxe-stop.log) (133 lines) |
| Result | Container removed; PXE disarmed |

### Step 6 — SSH discovery (virt02)

Because both targets **already have an OS**, SSH discovery was used instead of
PXE for virt02 hardware notes.

```bash
ansible-playbook -vv playbooks/discover-hosts.yml --tags check_host_details \
  -i inventory/demo --limit virt02 \
  -e check_host_details_output_dir=/home/linux/yaidap/inventory/demo/generated
```

| | |
|---|---|
| Log | [04-discover-hosts-virt02.log](../inventory/demo/logs/04-discover-hosts-virt02.log) (486 lines) |
| Result | `ok=46 changed=6` |
| Output | `inventory/demo/generated/host_vars/virt02.yml` |
| Notes | `inventory/demo/generated/host_vars/virt02.notes.json` |
| Hardware | HP ProBook 640 G4, i5-8350U, disk `disk/by-id/ata-WDC_WDS500G2B0A-00SM50_20360F802744` |

**Path note:** relative `-e check_host_details_output_dir=inventory/demo/generated`
resolves under `playbooks/` and wrote to
`playbooks/inventory/demo/generated/` — use an **absolute path** (as above).

### Step 6 — SSH discovery (virt03) — failed

```bash
ansible-playbook -vv playbooks/discover-hosts.yml --tags check_host_details \
  -i inventory/demo --limit virt03 \
  -e check_host_details_output_dir=/home/linux/yaidap/inventory/demo/generated
```

| | |
|---|---|
| Log | [04-discover-hosts-virt03.log](../inventory/demo/logs/04-discover-hosts-virt03.log) (322 lines, **incomplete**) |
| Result | Hung; killed after timeout |
| Cause | `ssh: connect to host 192.168.1.203: Connection timed out`; ping failed |

### Step 6 — SSH discovery (virt03) — retry PASS

After virt03 was powered on:

```bash
ansible-playbook -vv playbooks/discover-hosts.yml --tags check_host_details \
  -i inventory/demo --limit virt03 \
  -e check_host_details_output_dir=/home/linux/yaidap/inventory/demo/generated
```

| | |
|---|---|
| Log | [04-discover-hosts-virt03-retry.log](../inventory/demo/logs/04-discover-hosts-virt03-retry.log) (507 lines) |
| Result | `ok=46 changed=4 failed=0` |
| Output | `inventory/demo/generated/host_vars/virt03.yml` |
| Notes | `inventory/demo/generated/host_vars/virt03.notes.json` |
| Hardware | ASUS GL753VE, i7-7700HQ, 16 GiB RAM |
| Boot disk | `disk/by-id/ata-TOSHIBA_THNSNJ256G8NU_45KB3082KFJX` (256 G) |
| Data disk | `disk/by-id/ata-KINGSTON_SA400S37120G_50026B767904465B` (120 G) |
| GPU | GTX 1050 Ti Mobile `10de:1c8c` on **vfio-pci** |
| NIC | `enp2s0` @ `88:d7:f6:2c:17:3b` |

`host_vars/virt03.yml` updated from notes (Rocky 9 current state). Proxmox install
template filled at `examples/02-install/host_vars/virt03.yml` for Step 8.

---

Updated `inventory/demo/host_vars/virt02.yml` with:

- `disk/by-id/ata-WDC_WDS500G2B0A-00SM50_20360F802744` from notes
- `install_os: false`, `tempxe_discovery.enabled: false` (already installed)
- Trunk uplinks mgmt + lab VLAN 10

### Step 9 — Prepare virt02

```bash
ansible-playbook -vv playbooks/configure-hypervisors.yml \
  --tags prepare -i inventory/demo --limit virt02
```

| | |
|---|---|
| Log | [05-prepare-virt02.log](../inventory/demo/logs/05-prepare-virt02.log) (1100 lines) |
| Result | `ok=65 changed=4 failed=0` |

### Step 10 — Create demo-vm-rocky

```bash
ansible-playbook -vv playbooks/provision-vms.yml \
  --tags create -i inventory/demo --limit demo-vm-rocky
```

| | |
|---|---|
| Log | [06-create-demo-vm-rocky.log](../inventory/demo/logs/06-create-demo-vm-rocky.log) (654 lines) |
| Result | `ok=29 changed=0` (VM already existed) |
| Verify | `ssh linux@172.16.10.170` → `demo-vm-rocky` |

---

## Manual: PXE discovery

**You are needed** if you want true blank-disk PXE discovery (Steps 5–6 in
[demo-deployment.md](demo-deployment.md)):

1. **Power off** or disable disk boot on the target (or use a machine with blank disks).
2. Re-apply discovery host_vars (`examples/01-discovery/`).
3. Start TempXE:
   ```bash
   ansible-playbook playbooks/configure-tempxe.yml --tags tempxe_start \
     -i inventory/demo --limit virt02,virt03 -e tempxe_confirm=true
   ```
4. **Network-boot each host once** on mgmt (`192.168.1.0/24`).
5. Collect archives:
   ```bash
   sudo podman exec pxe-server ls -la /var/www/html/discovery-data/
   sudo podman cp pxe-server:/var/www/html/discovery-data/<archive>.tgz /tmp/
   ```
6. Stop TempXE: `--tags tempxe_stop`

**Why skipped this run:** virt02 and virt03 already run Rocky; PXE discovery
would still network-boot Anaconda (non-destructive but disruptive). SSH
discovery was used for virt02 instead.

---

## Manual: virt03

**You are needed:**

| Action | Why |
|---|---|
| **Power on virt03** | No ping/SSH on `192.168.1.203` or `172.16.10.4` during this session |
| SSH discovery | Re-run `discover-hosts.yml --limit virt03` once online |
| **Proxmox install** | Destructive — wipes disks; set `examples/02-install/host_vars/virt03.yml` |
| PXE boot virt03 | After `configure_tempxe` + `tempxe_start` with install host_vars |
| `demo-vm-pve` create | After PVE is up: `provision-vms.yml --limit demo-vm-pve` |

---

## Current inventory state

| File | State |
|---|---|
| `host_vars/virt02.yml` | Install-phase Rocky 10 HV (disk by-id from discovery) |
| `host_vars/virt03.yml` | Rocky 9 HV from discovery (by-id disks, GPU PT) |
| `examples/02-install/host_vars/virt03.yml` | Proxmox install template (ready for Step 8) |
| `generated/host_vars/virt03.yml` | SSH discovery draft |
| `generated/notes/virt03.notes.json` | Hardware notes |
| `host_vars/demo-vm-rocky.yml` | Guest on virt02 |
| `host_vars/demo-vm-pve.yml` | Guest on virt03 (waiting on PVE) |
| `generated/host_vars/virt02.yml` | SSH discovery draft (CHANGE_ME fields) |
| `generated/notes/virt02.notes.json` | Hardware notes copy |

---

## Next steps (operator checklist)

- [ ] ~~Power on **virt03**~~ — done; SSH discovery complete
- [ ] Decide: Proxmox wipe on virt03 or keep Rocky and defer PVE demo
- [ ] If Proxmox: copy `examples/02-install/host_vars/virt03.yml`, fill disk by-id from notes, `install_os: true`, tempxe install + PXE boot
- [ ] `ansible-playbook … --tags create --limit demo-vm-pve`
- [ ] Optional: PXE discovery exercise on spare/blank hardware per manual section above

---

## Related

- [demo-deployment.md](demo-deployment.md) — current walkthrough (this file is a 2026-08-12 log)
- [inventory/demo/logs/README.md](../inventory/demo/logs/README.md) — log index
- [inventory/demo/generated/session-status.json](../inventory/demo/generated/session-status.json) — machine-readable status
