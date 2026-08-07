# configure-hypervisor

Prepares libvirt hypervisors and guest network bridges from the YAIDAP uplink schema.

## Tags

| Tag | Purpose |
|---|---|
| `prepare` | Install/configure hypervisor packages and create bridges |
| `prepare_gpu_passthrough` | Optional host GPU passthrough prep |
| `validate` | Role input validation |

## Example

```bash
ansible-playbook playbooks/configure-hypervisors.yml --tags prepare --limit hv01
```

Runs after `configure-common` in `configure-hypervisors.yml` so `interfaces_dynamic` is available.
