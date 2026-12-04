# configure-switch

Drives an L2 switch (Cisco SG300 CLI) over SSH. **Not** a host role: targets only
`switches`, never runs facts/packages/bridges. Contract and port map:
[docs/switch-sg300.md](../../docs/switch-sg300.md).

| Tag | Effect |
|---|---|
| `declare` / `read_config` / `verify` | read-only: version, vlans, switchport, running-config |
| `apply` | paste `docs/switch-sg300.cfg`, verify, `copy running-config startup-config` |

```bash
ansible-playbook playbooks/configure-switches.yml --tags read_config -i inventory/homelab
ansible-playbook playbooks/configure-switches.yml --tags apply       -i inventory/homelab
```

Credentials: `vault_switch_username` / `vault_switch_password` in
`group_vars/all/vault.yml`. The CLI is driven by `files/switch_cli.py` (pexpect,
one session, real PTY) because the firmware's per-boot CLI and legacy SSH
algorithms do not fit `ansible.netcommon.network_cli`.

`apply` stops at the first `% Unrecognized command` and reports the line, so a
wrong dialect never half-applies silently. Every line in the config file has been
checked against firmware 1.4.11.5.
