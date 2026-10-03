# Security

## Reporting issues

If you find a security bug in YAIDAP (unsafe defaults, credential leakage, or a
playbook path that can strand or destroy hosts unexpectedly), report it
**privately**:

1. Open a GitHub **private security advisory** on this repository (preferred).
2. If you cannot use advisories, contact the copyright holder named in
   [NOTICE](NOTICE) without putting secrets in the subject line.

Do not open public issues for undisclosed credential leaks until a fix is ready.

## Secrets in git

Never commit:

- `.vault-pw` or other vault password files
- `group_vars/**/vault.yml` (use `vault.yml.example` instead)
- Real SSH private keys, ISP PPPoE passwords, or production inventory
- Live discovery dumps (`inventory/*/generated/`) or ansible `-vv` logs

`.gitignore` covers common cases; review `git diff` before pushing.

Do not place a symlink named `vault.yml` inside this clone (even if ignored).
Keep the live vault outside the public tree.

## Ansible defaults

The committed `ansible.cfg` sets `host_key_checking = True`. Lab-only
relaxations belong in `ansible-lab.cfg.example` (copy and set `ANSIBLE_CONFIG`),
not in the shared defaults.

`cloudinit_password` and installer root passwords have **no** role default.
Rocky kickstart and cloud-init guests fail if the password is unset.

## Operational risk

YAIDAP can rewrite networking, reinstall OS via PXE, and destroy VMs. Read
[docs/prepare-safety.md](docs/prepare-safety.md) before bare-metal `prepare`.
Use `--limit` and tag gates deliberately. Untagged playbooks do not SSH
(connection waits use `never` plus the operational tags).

## Git history

If secrets were ever committed, rotating credentials is not enough — rewrite
history (`git filter-repo`) **before** making the repository public. Do not
flip visibility on a repo that still contains old blobs.
