# YAIDAP agent context

Yet Another Inventory-Driven Ansible Provisioner (Apache-2.0).

## Product scope (v1)

Inventory-driven **host provisioning** with multi-NIC/VLAN bridges, optional bonding,
firewalld from uplink schema, **tempxe**, and **VM create/destroy** (libvirt-first).

In scope roles: `configure-common`, `configure-hypervisor`, `configure-provisioning`,
`configure-tempxe`, `configure-router` (OpenWrt DynDNS, nginx reverse proxy, ACME).

Out of scope for this repo: Kubernetes, addons, Authelia, WireGuard, live personal inventory/vault.

## Public inventory rules

- `inventory/example/` — sanitized schema contract (commit changes here).
- `inventory/demo/` — fictional reference lab (`example.test` / `example.lab`).
- `inventory/lab/` — historical nested-lab placeholders only.
- Do not commit secrets, `.vault-pw`, encrypted `vault.yml`, or personal host keys.
- See [CONTRIBUTING.md](CONTRIBUTING.md) and [SECURITY.md](SECURITY.md).

## Read first

- `README.md`
- `docs/lab-provisioning.md` — **master** example lab: empty inventory → discovery → virt01 PVE 9 / virt02 Rocky 10 / virt03 Rocky 9 → demo guests → lab-gpu01 GPU soak → cleanup (controller **bck**; never `prepare` bck). PXE troubleshooting: [Appendix — PXE troubleshooting](docs/lab-provisioning.md#appendix--pxe-troubleshooting)
- `docs/demo-deployment.md` — virt01–03 reference (see lab-provisioning.md)
- `docs/gpu-passthrough.md` — lab-gpu01 GPU soak summary (see lab-provisioning.md Steps 9–10)
- `inventory/demo/examples/` — phase YAML the walkthrough copies (`01-discovery`, `02-install`, `03-guests`, `04-gpu-pt`)
- `docs/discovery-to-create.md` — discover → prepare → create workflow
- `docs/prepare-safety.md` — when `prepare` / firewalld can strand SSH
- `docs/inventory-model.md` — `networks` / `uplinks` / `storages` / `disks`
- `KNOWN_LIMITATIONS.md`
- `docs/ansible-task-flow.md` — role task order and tags

Historical (old topology; virt01 was the controller): `docs/demo-deployment-run.md`, `docs/lab-test-results.md`, `inventory/lab/`.

## Conventions

- Tag-gated roles (`never` + explicit tags). Do not remove that safety model lightly.
- Prefer extending inventory schema + roles over one-off playbooks.
- `playbooks/validate-all.yml` must import only `tasks_from: validate.yml` (never attach
  role-level `tags: [validate]` to the whole role — that can run prepare on localhost).
