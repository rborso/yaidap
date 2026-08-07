# Getting started

## Requirements

- Ansible 2.14+ recommended
- Collections from `requirements.yml`
- Python `netaddr` (see `python_requirements.txt`) for IP helpers
- Target hosts reachable over SSH as `remote_user` (default `linux`)

```bash
ansible-galaxy collection install -r requirements.yml
pip install -r python_requirements.txt
```

## Example inventory

Copy and edit `inventory/example/`:

1. Set real IPs in `hypervisors.yml` / `guests.yml`
2. Set `ssh_pubkey` and domains in `group_vars/all/all.yml`
3. Set hypervisor NIC `mac_address` (or `ifname`) in `host_vars/hv01.yml`

## Typical flow

Roles are tag-gated (`never` + explicit tags). Nothing runs unless you pass tags.

```bash
# 1) Prepare hypervisor bridges / packages / firewalld
ansible-playbook playbooks/configure-hypervisors.yml --tags prepare

# 2) Optional: temporary PXE / ZTP container workflow
ansible-playbook playbooks/configure-tempxe.yml --tags configure_tempxe

# 3) Create a guest VM from inventory
ansible-playbook playbooks/provision-vms.yml --tags create --limit vm01

# 4) Destroy that guest
ansible-playbook playbooks/provision-vms.yml --tags destroy --limit vm01
```

Useful tags:

| Tag | Purpose |
|---|---|
| `prepare` | Host prep (common + hypervisor bridges, firewalld when enabled) |
| `configure_firewalld` | Firewalld-only path inside common |
| `create` / `destroy` | VM lifecycle |
| `configure_tempxe` | Build/run tempxe |
| `check_host_details` | Hardware discovery export |
| `validate` | Role input validation |

## firewalld

Set `configure_firewalld: true` (enabled in the example inventory). Zones and
ports come from each uplink network's `zone`, `tcp_open`, `udp_open`, and
`services_open`.
