# Contributing to YAIDAP

Thank you for improving YAIDAP. This project is inventory-driven Ansible:
extend schema and roles rather than adding one-off playbooks.

## Before you open a PR

1. Read [AGENTS.md](AGENTS.md) and [docs/inventory-model.md](docs/inventory-model.md).
2. Run validation on the example inventory (no remote changes):

   ```bash
   ansible-galaxy collection install -r requirements.yml
   pip install -r python_requirements.txt
   ansible-playbook playbooks/validate-all.yml --tags validate -i inventory/example
   ```

3. If you touch `inventory/demo/`, run the same validate against that tree.
   GPU PT guests belong in `inventory/demo/examples/04-gpu-pt/` until merged for
   a soak step — do not leave Rocky `local` storage guests on a Proxmox HV in
   the live `guests.yml`.
4. Do **not** commit secrets, real MACs/serials, personal domains, `.vault-pw`,
   or encrypted `vault.yml` files. Use `vault.yml.example` and fictional
   `example.test` / `example.lab` names in tracked inventory.

## Conventions

- Roles use `never` + explicit tags. Do not attach `tags: [validate]` at the
  role level on playbooks that could run `prepare`.
- `playbooks/validate-all.yml` must import only `tasks_from: validate.yml`.
- Prefer extending `inventory/example/` as the schema contract.
- `inventory/demo/` is a **fictional** reference lab (MACs, disk IDs, and
  domains are placeholders). `inventory/lab/` is historical nested-lab notes.

## Local lab overrides

For homelab use you may copy [ansible-lab.cfg.example](ansible-lab.cfg.example)
and set `ANSIBLE_CONFIG` to disable host key checking or point at a vault
password file. Those settings are intentionally **not** in the committed
`ansible.cfg`.

## Commit messages

Use complete sentences. Prefix with the area when helpful (`docs:`, `roles/tempxe:`,
`inventory:`).
