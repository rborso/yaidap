# Prepare and firewalld safety

`prepare` rewrites NetworkManager (bridges, VLANs, bonds) and, when enabled,
firewalld zones. That can drop SSH or block ports if inventory does not match
how you actually reach the host.

Nested VMs and spare lab NICs are the safe learning path. Bare-metal `prepare`
has passed in lab (single-NIC, isolated bridge) but multi-NIC bond + bridge
rewires have stranded SSH.

## What `prepare` changes

| Layer | Role | Effect |
|---|---|---|
| Packages / NTP | `configure-common` | Installs host packages; optional NTP |
| firewalld | `configure-common` | Zones, interface bindings, `DROP` targets, opened ports — only when `configure_firewalld: true` |
| Bonds | `configure-hypervisor` | Creates NM bond connections and member slaves |
| Bridges | `configure-hypervisor` | Creates per-`vm_network` bridges (untagged or VLAN subinterface → bridge) |

`configure_firewalld` defaults to **`false`** in the role. The example inventory
sets it to `true`; discovery drafts set it to `false`.

## Built-in SSH guard

Before bridging a `vm_network` uplink, prepare refuses to attach the NIC that
currently carries Ansible's default IPv4 route unless you opt in:

```text
allow_management_nic_rewire: false   # hypervisor role default
```

Set `allow_management_nic_rewire: true` only when you have console or another
SSH path.

**Practical rule:** keep day-to-day SSH on a NIC you are **not** bridging in
this run (second NIC, USB adapter, or nested HV mgmt virtio).

## Known gaps (why lab was cautious)

1. **Bond + bridge** — Fixed: untagged `vm_network` on `type: bond` attaches the bond
   NM connection as the bridge port; tagged networks use a VLAN subinterface on the
   bond as the bridge port. Stale `slave-<bond>-to-<bridge>` profiles are removed on
   re-run.

2. **firewalld zone bleed** — Observed after prepare: more interfaces than
   intended in one zone (e.g. `eth0 eth1 eth2` plus bridges in `lab`). Review
   with `firewall-cmd --get-active-zones` after first apply. Run
   `configure_firewalld` alone while tuning inventory before coupling with
   bridge creation if unsure.

3. **Zone target is DROP** — Every inventory zone gets `target: DROP`; only
   `tcp_open` / `udp_open` / `services_open` are opened. Missing `22` on the
   zone tied to your SSH path locks you out.

4. **Mid-run connectivity** — NM `connection up` during bridge creation can
   briefly reset the path Ansible uses. Dual-NIC bond experiments on bare metal
   dropped SSH before the bridge had a stable IP.

## Recommended order

```bash
# 1) Schema only (no remote changes)
ansible-playbook playbooks/validate-all.yml --tags validate -i inventory/mine

# 2) Bridges/packages first; skip firewalld on first iron soak
ansible-playbook playbooks/configure-hypervisors.yml --tags prepare \
  -i inventory/mine --limit hv01 \
  -e configure_firewalld=false

# 3) Verify SSH, bridges, and nmcli; then firewalld alone
ansible-playbook playbooks/configure-hypervisors.yml --tags configure_firewalld \
  -i inventory/mine --limit hv01
```

Use `--limit` on one host. Prefer a nested HV or spare box before production
iron.

## Bare-metal soak status

| Pattern | Lab result |
|---|---|
| Nested HV `prepare` + bond failover | PASS |
| BM single-NIC bridge + GPU PT (`lab-gpu01`) | PASS |
| Bond uplink + `vm_network` bridge | Fixed in bridge scripts (re-test on iron) |
| BM dual-NIC bond mid-prepare | FAIL (SSH lost) — use mgmt NIC not in bond/bridge path |
| BM bulk prepare on daily SSH NIC | Skipped by policy until layout is safe |

## Related

- [discovery-to-create.md](discovery-to-create.md) — full workflow
- [testing-strategy.md](testing-strategy.md) — lab VLAN / PXE safety
- [lab-test-results.md](lab-test-results.md) — detailed regression log
