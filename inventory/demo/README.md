# Demo inventory (`inventory/demo/`)

Step-by-step lab deployment on **virt01** (controller + TempXE), **virt02**
(Rocky libvirt), **virt03** (Proxmox).

**Live run (2026-08-12):** [docs/demo-deployment-run.md](../../docs/demo-deployment-run.md)  
**Full `-vv` logs:** [logs/](logs/)

## Layout

```text
inventory/demo/
  group_vars/all/all.yml     # shared networks, tempxe, ssh key
  hypervisors.yml            # virt02, virt03
  guests.yml                 # openwrt01, demo-vm-*, nested-pve9 (libvirt create)
  host_vars/                 # current phase host + guest vars
  examples/
    01-discovery/host_vars/  # Phase 4 — PXE discovery only
    02-install/host_vars/  # Phase 7–8 — OS install
```

## Phases (quick index)

| Phase | What | Key files |
|---|---|---|
| 1 | `cp -a inventory/example inventory/demo` | whole tree |
| 2 | Shared lab network + tempxe on virt01 | `group_vars/all/all.yml` |
| 3 | Register targets | `hypervisors.yml` |
| 4–5 | PXE discovery | `examples/01-discovery/host_vars/*.yml` |
| 6–7 | Notes → install host_vars | `generated/host_vars/*.yml` (`collect_discovery`) |
| 8 | PXE install Rocky + Proxmox | `host_vars/virt02.yml`, `virt03.yml` |
| 9 | `prepare` hypervisors | virt02 libvirt; nested-pve9 PVE soak; not virt03 until soak |
| 10 | Create guests | `guests.yml` (`openwrt01` on virt01 first), `demo-vm-*.yml` |

## Current lab state (operator notes)

| Host | As of last run | Notes |
|---|---|---|
| virt02 | Rocky 10, libvirt prepared | `demo-vm-rocky` @ `.170` **running**; nested-pve9 soak target |
| virt03 | Proxmox VE 9 installed | SSH `root@172.16.10.4`; **do not prepare** until nested-pve9 soaks |

Update this table as you progress through the walkthrough.
