# configure-hypervisor

Prepares hypervisors from the YAIDAP uplink schema.

- **libvirt / Rocky:** NetworkManager bonds + bridges, libvirt packages, `storages[]` dirs and NFS mounts.
- **Proxmox (`os: proxmox-*`):** ifupdown `/etc/network/interfaces` (`vmbr*`) and `pvesm` from `storages[]` (`unused` / `builtin` skipped). Does not install libvirt or run `nmcli`.

Soak Proxmox prepare on a nested PVE VM first. Do not `prepare` the Ansible controller. Do not `prepare` a live PVE node until that soak passes.

## Tags

| Tag | Purpose |
|---|---|
| `prepare` | Platform-specific hypervisor network + storage |
| `prepare_gpu_passthrough` | Optional host GPU passthrough prep |
| `validate` | Role input validation |

## Example

```bash
ansible-playbook playbooks/configure-hypervisors.yml --tags prepare --limit hv01
# GPU: --tags prepare,prepare_gpu_passthrough  (see docs/gpu-passthrough.md)
```

Runs after `configure-common` in `configure-hypervisors.yml` so `interfaces_dynamic` is available.
Physical bridge ports and bond members are matched by `mac_address` on the live host
(Rocky `enp…` vs Debian/Proxmox `enx…` USB names). Do not pin installer ifnames.
