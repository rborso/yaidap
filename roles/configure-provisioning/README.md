# configure-provisioning

Inventory-driven VM create/destroy (libvirt by default, Proxmox optional)
plus cloud-init. Network boot / kickstart is TempXE
(`playbooks/configure-tempxe.yml`), not this role.

## Tags

| Tag | Purpose |
|---|---|
| `create` | Create VM on `vm_location` (after placement resolve when schedulable) |
| `destroy` | Destroy VM |
| `validate` | Role input validation |
| `plan` | Dry-run VM placement (`plan-vm-placement.yml` only) |

## VM placement (Rocky libvirt)

Set `vm_location: least-utilized` (or omit when group default applies) for
automatic placement by planned memory across `groups['hypervisors']`. Pin with a
concrete hostname. GPU passthrough guests must pin.

```bash
# Dry-run capacity
ansible-playbook playbooks/plan-vm-placement.yml --tags plan -i inventory/example

# Create (resolve + parallel create)
ansible-playbook playbooks/provision-vms.yml --tags create -i inventory/example \
  -e cloudinit_password='CHANGE_ME'

ansible-playbook playbooks/provision-vms.yml --tags destroy -i inventory/example --limit vm01
```

## Example

```bash
ansible-playbook playbooks/provision-vms.yml --tags create --limit vm01
ansible-playbook playbooks/provision-vms.yml --tags destroy --limit vm01
```

Guests need a concrete `vm_location` before create tasks run. Use
`plan-vm-placement.yml` or `provision-vms.yml --tags create` (resolve play) for
`least-utilized` guests.
