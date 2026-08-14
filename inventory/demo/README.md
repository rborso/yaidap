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
  guests.yml                 # demo-vm-rocky, demo-vm-pve (Step 10)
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
| 6–7 | Notes → install host_vars | `generated/notes/*.json`, `examples/02-install/` |
| 8 | PXE install Rocky + Proxmox | `host_vars/virt02.yml`, `virt03.yml` |
| 9 | `prepare` hypervisors | playbooks |
| 10 | Create guests | `guests.yml`, `demo-vm-*.yml` |

## Current lab state (operator notes)

| Host | As of last run | Notes |
|---|---|---|
| virt02 | Rocky 10, libvirt prepared | `demo-vm-rocky` @ `.170` **running** |
| virt03 | Rocky 9, discovery done | Proxmox install optional (see `examples/02-install/`) |

Update this table as you progress through the walkthrough.
