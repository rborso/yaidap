# Demo deployment run logs

Local `ansible-playbook -vv` output from live runs. `*.log` and wait `*.sh`
files here are gitignored — keep them on the controller if you want a trail.

Current procedure: [docs/lab-provisioning.md](../../../docs/lab-provisioning.md).
GPU PT soak: [docs/gpu-passthrough.md](../../../docs/gpu-passthrough.md).
Historical 2026-08-12 topology (virt01 was the controller):
[docs/demo-deployment-run.md](../../../docs/demo-deployment-run.md).

PXE reinstall troubleshooting (PXE → BIOS, `efibootmgr`, `--limit` one host):
[docs/lab-provisioning.md#appendix--pxe-troubleshooting](../../../docs/lab-provisioning.md#appendix--pxe-troubleshooting).

## Wait scripts (`wait-*-from-pve.sh`)

Optional controller-side loops while TempXE installs an HV OS over PXE. They are
not invoked by playbooks — run manually after `tempxe_start` and a PXE reboot.

Pattern:

1. Poll until **root SSH on the old OS** stops (install started).
2. Poll ping + `pxe-server` `access_log` for HTTP from the target lab IP.
3. Succeed when **linux SSH** returns the target OS, `/root/ks-post.log` exists,
   and `/proc/sys/kernel/random/boot_id` differs from the pre-reinstall value
   stored in the script (`OLD_BOOT`).

Scripts use `StrictHostKeyChecking=no` because reinstall rotates SSH host keys.
For Ansible after install, run `ssh-keygen -R <ansible_host>` on the controller.

| Script | Target | Success marker |
|---|---|---|
| `wait-virt02-rocky10-from-pve.sh` | virt02 `.3` | `ROCKY10_OK` |
| `wait-virt03-rocky9-from-pve.sh` | virt03 `.4` | `ROCKY9_OK` |
| `wait-lab-gpu01-rocky10-from-pve.sh` | lab-gpu01 `.7` | Rocky 10 + ks-post |

Example:

```bash
inventory/demo/logs/wait-virt03-rocky9-from-pve.sh 2>&1 | tee inventory/demo/logs/wait-virt03-rocky9.log
```
