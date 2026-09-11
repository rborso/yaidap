# Hub integration examples (optional)

These commands exercise the opt-in `YAIDAP_RESULT` contract from
[docs/integrations/umkim.md](../../../../docs/integrations/umkim.md).
Standalone YAIDAP workflows are unchanged unless you pass the extra vars below.

Copy phase YAML from earlier steps into `inventory/demo/` first (see
[lab-provisioning.md](../../../../docs/lab-provisioning.md)).

```bash
INV="-i inventory/demo"

# Structured validate (no remote changes)
ansible-playbook playbooks/validate-integration.yml \
  --tags validate_integration $INV

# Plan with JSON placement result (dry-run)
ansible-playbook playbooks/plan-vm-placement.yml \
  --tags plan --limit demo-vm-rocky $INV -e yaidap_emit_result=true

# Create with handoff + optional SSH wait
ansible-playbook playbooks/provision-vms.yml \
  --tags create --limit demo-vm-rocky $INV \
  -e yaidap_emit_result=true -e yaidap_wait_for_ssh=true \
  -e cloudinit_password='change-me'

# PXE discovery composite (after discovery stubs are in host_vars)
ansible-playbook playbooks/discover-pxe.yml \
  --tags discover_pxe --limit virt01 $INV --connection local

# Bare-metal install composite (destructive; lab only)
ansible-playbook playbooks/install-bare-metal.yml \
  --tags install_bm --limit virt02 $INV \
  -e tempxe_confirm=true -e install_os=true
```

Grep playbook output for a single `YAIDAP_RESULT=` line per integration run.
