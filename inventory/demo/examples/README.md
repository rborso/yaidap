# Demo walkthrough phase YAML

Copy these into `inventory/demo/` as
[docs/lab-provisioning.md](../../../docs/lab-provisioning.md) says.
Do not treat live `host_vars/` as the snippets — that tree is the running lab.

| Directory | When | What |
|---|---|---|
| `01-discovery/host_vars/` | Steps 3 / 9 | PXE discovery stubs (virt01–03 + lab-gpu01) |
| `02-install/host_vars/` | Steps 5–6 | virt01 Proxmox 9, virt02 Rocky 10, virt03 Rocky 9 |
| `03-guests/` | Step 8 | Four demo guests + `guests.yml` (none on virt03) |
| `04-gpu-pt/` | Steps 9–10 | lab-gpu01 GPU PT (Rocky 10 and PVE 9) |
| `05-integration/` | Optional | Hub `YAIDAP_RESULT` examples (`yaidap_emit_result`, composite playbooks) |
