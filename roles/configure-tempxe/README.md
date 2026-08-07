# configure-tempxe

Builds a temporary containerized PXE / discovery / ZTP workflow from inventory.

Generated runtime files land under `roles/configure-tempxe/container/` (gitignored).

## Tags

| Tag | Purpose |
|---|---|
| `configure_tempxe` | Build and run the tempxe workflow |
| `tempxe_mode_summary` | Print effective mode summary |
| `validate` | Role input validation |

## Example

```bash
ansible-playbook playbooks/configure-tempxe.yml --tags configure_tempxe
```
