# Demo inventory (`inventory/demo/`)

Runnable lab copy. Walkthrough:
[docs/demo-deployment.md](../../docs/demo-deployment.md)
(empty inventory → discovery → virt01 Proxmox 9 / virt02 Rocky 10 / virt03
Rocky 9 → four guests → destroy). Controller is **bck**. Never `prepare` bck.

**Historical run log (2026-08-12, old topology):**
[docs/demo-deployment-run.md](../../docs/demo-deployment-run.md)

## Layout

```text
inventory/demo/
  group_vars/all/all.yml
  controllers.yml            # bck, local connection
  hypervisors.yml            # virt01, virt02, virt03
  guests.yml
  host_vars/                 # live host + guest vars (not reset by the walkthrough text)
  examples/
    01-discovery/host_vars/  # PXE discovery stubs
    02-install/host_vars/    # OS install (PVE 9 / Rocky 10 / Rocky 9)
    03-guests/               # four demo VMs + guests.yml snippet
```

Copy from `examples/` into `host_vars/` / `guests.yml` as the walkthrough says.
Do not treat live `host_vars/` as the phase snippets.
