# Demo walkthrough phase YAML

Copy these into `inventory/demo/` as
[docs/demo-deployment.md](../../../docs/demo-deployment.md) says.
Do not treat live `host_vars/` as the snippets — that tree is the running lab.

| Directory | When | What |
|---|---|---|
| `01-discovery/host_vars/` | Step 3 | PXE discovery stubs (onboard MAC + `pxe: true`; USB `CHANGE_ME`) |
| `02-install/host_vars/` | Step 5–6 | virt01 Proxmox 9, virt02 Rocky 10, virt03 Rocky 9 |
| `03-guests/` | Step 8 | Four guests + `guests.yml` (none on virt03) |
| `04-gpu-pt/` | Optional | lab-gpu01 GPU PT (Rocky 10 then PVE 9) |
