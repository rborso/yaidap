# Demo deployment run logs

Full `ansible-playbook -vv` output from live runs. The 2026-08-12 index is
[docs/demo-deployment-run.md](../../../docs/demo-deployment-run.md)
(historical topology). Current procedure:
[docs/demo-deployment.md](../../../docs/demo-deployment.md).
GPU PT soak (2026-08-18): [docs/gpu-passthrough.md](../../../docs/gpu-passthrough.md).

| File | Step | Command |
|---|---|---|
| `01-validate.log` | Step 3 validate | `validate-all.yml --tags validate` |
| `02-configure-tempxe-discovery.log` | Step 5 build | `configure-tempxe.yml --tags configure_tempxe` |
| `03-tempxe-status.log` | Step 5 status | `configure-tempxe.yml --tags tempxe_status` |
| `03b-tempxe-start.log` | Step 5 start | `configure-tempxe.yml --tags tempxe_start` |
| `10-tempxe-stop-pxe-discovery.log` | Step 5 disarm (PXE attempt) | `configure-tempxe.yml --tags tempxe_stop` |
| `11-wait-hosts-recovery.log` | Host recovery poll | manual script output |
| `04-discover-hosts-virt02.log` | Step 6 SSH discovery | `discover-hosts.yml --limit virt02` |
| `04-discover-hosts-virt03.log` | Step 6 SSH discovery | `discover-hosts.yml --limit virt03` (failed — host offline) |
| `04-discover-hosts-virt03-retry.log` | Step 6 SSH discovery retry | `discover-hosts.yml --limit virt03` (**PASS**) |
| `05-prepare-virt02.log` | Step 9 prepare | `configure-hypervisors.yml --limit virt02` |
| `06-create-demo-vm-rocky.log` | Step 10 create | `provision-vms.yml --limit demo-vm-rocky` |
| `80`–`88` | GPU PT Rocky 10 | TempXE / prepare / create `gpu-pt-vm01` / destroy |
| `90`–`94` | GPU PT PVE 9 | TempXE / prepare / create `gpu-pt-pve01` |
