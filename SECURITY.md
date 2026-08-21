# Security

## Reporting issues

If you find a security bug in YAIDAP (unsafe defaults, credential leakage, or a
playbook path that can strand or destroy hosts unexpectedly), please report it
privately:

- Open a **private** security advisory on GitHub if you have access, or
- Email the maintainer listed in [NOTICE](NOTICE) / git history.

Do not open public issues for undisclosed credential leaks until a fix is ready.

## Secrets in git

Never commit:

- `.vault-pw` or other vault password files
- `inventory/*/group_vars/routers/vault.yml` (use `vault.yml.example` instead)
- Real SSH private keys, ISP PPPoE passwords, or production inventory

`.gitignore` covers common cases; review `git diff` before pushing.

## Ansible defaults

The committed `ansible.cfg` sets `host_key_checking = True`. Lab-only relaxations
belong in `ansible-lab.cfg.example` (copy and set `ANSIBLE_CONFIG`), not in the
shared defaults.

## Operational risk

YAIDAP can rewrite networking, reinstall OS via PXE, and destroy VMs. Read
[docs/prepare-safety.md](docs/prepare-safety.md) before bare-metal `prepare`.
Use `--limit` and tag gates deliberately.

## Git history

If secrets were ever committed, rotating credentials is not enough — rewrite
history (`git filter-repo`) before making the repository public.
