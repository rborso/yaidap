# configure-provisioning

Inventory-driven VM create/destroy (libvirt by default, Proxmox optional)
plus cloud-init. Network boot / kickstart is TempXE
(`playbooks/configure-tempxe.yml`), not this role.

## Tags

| Tag | Purpose |
|---|---|
| `create` | Create VM on `vm_location` |
| `destroy` | Destroy VM |
| `validate` | Role input validation |

## Example

```bash
ansible-playbook playbooks/provision-vms.yml --tags create --limit vm01
ansible-playbook playbooks/provision-vms.yml --tags destroy --limit vm01
```

Guests must set `vm_location` to the hypervisor inventory name.
