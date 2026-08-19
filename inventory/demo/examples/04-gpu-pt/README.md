# GPU passthrough phase YAML (lab-gpu01)

Copy into `inventory/demo/` as [docs/gpu-passthrough.md](../../../docs/gpu-passthrough.md)
says. Rocky 10 first, then Proxmox 9. One GPU guest at a time.

| File | When |
|---|---|
| `host_vars/lab-gpu01-rocky10.yml` | TempXE + prepare on Rocky 10 (libvirt) |
| `host_vars/gpu-pt-vm01.yml` | Guest on Rocky HV @ `.178` |
| `host_vars/lab-gpu01-proxmox9.yml` | Reinstall + prepare on PVE 9 |
| `host_vars/gpu-pt-pve01.yml` | Guest on PVE HV @ `.179` VMID 100 |
| `guests.yml` | Merge into `inventory/demo/guests.yml` |
