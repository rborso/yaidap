# configure-tempxe

Builds a temporary containerized PXE / discovery / ZTP workflow from inventory.

Generated runtime files land under `roles/configure-tempxe/container/` (gitignored).

## Tags

| Tag | Purpose |
|---|---|
| `configure_tempxe` | Build/render tempxe image + boot files (does **not** start the container) |
| `tempxe_status` | Arming report (hosts/MACs), generated boot-file state, container status |
| `tempxe_start` | Print arming report, then start `pxe-server` (requires `-e tempxe_confirm=true` when reinstall-armed) |
| `tempxe_stop` | Stop/remove the PXE container (disarm runtime) |
| `tempxe_mode_summary` | Generated boot-file summary only |
| `validate` | Role input validation |

## Safe lifecycle

```bash
# 1) Build for a limited host set
ansible-playbook -i inventory/lab playbooks/configure-tempxe.yml \
  --tags configure_tempxe --limit pxe-test01

# 2) Review what would PXE / reinstall
ansible-playbook -i inventory/lab playbooks/configure-tempxe.yml \
  --tags tempxe_status --limit pxe-test01

# 3) Arm PXE on the wire (confirm required if install_os hosts are present)
ansible-playbook -i inventory/lab playbooks/configure-tempxe.yml \
  --tags tempxe_start --limit pxe-test01 -e tempxe_confirm=true

# 4) After install / when done — always disarm
ansible-playbook -i inventory/lab playbooks/configure-tempxe.yml \
  --tags tempxe_stop
```

Post-install webhook still flips per-host boot files to local boot; **`tempxe_stop`** is the primary accidental-reinstall control while the container is up.

ISO content binds prefer `tempxe_content_root/<os>` (default `/var/lib/yaidap-tempxe`) when present so SELinux `:Z` works; iso9660 trees under `role_path/container/` fall back to `:ro` without relabel.
