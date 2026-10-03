# Prepare and firewalld safety

`prepare` rewrites host networking from inventory. On Rocky/libvirt that is
NetworkManager (bridges, VLANs, bonds). On Proxmox (`os: proxmox-*`) it rewrites
`/etc/network/interfaces` (`vmbr*`) and can `ifreload -a`. Either path can drop
SSH if inventory does not match how you actually reach the host.

Nested VMs and spare lab NICs are the safe learning path. Bare-metal `prepare`
has passed in lab (single-NIC, isolated bridge) but multi-NIC bond + bridge
rewires have stranded SSH. Demo virt01 (PVE 9, including USB `vmbr1`) and
virt03 (Rocky 9) already ran `prepare`; soak a nested PVE VM first only when
the layout is new.

## What `prepare` changes

| Layer | Role | Effect |
|---|---|---|
| Packages / NTP | `configure-common` | Installs host packages on RPM hosts; optional NTP. Skips `dnf` on Proxmox. |
| firewalld | `configure-common` | Zones, interface bindings, `DROP` targets, opened ports — only when `configure_firewalld: true` (keep **false** on Proxmox) |
| Bonds | `configure-hypervisor` | libvirt: NM bond connections. Proxmox: not implemented (prepare fails if `type: bond`) |
| Bridges | `configure-hypervisor` | libvirt: per-`vm_network` NM bridges. Proxmox: `vmbr*` in ifupdown from the same schema |
| Extra disks / NFS | `configure-hypervisor` | `storages[]` (`dir`/`local`, `nfs`, `unused`; Proxmox also `lvmthin` / `lvm` / `zfspool` / `extend_local_lvm`). Extra disks stay unused until `storages[].type` says otherwise. |

`configure_firewalld` defaults to **`false`** in the role. Example inventory
leaves it false; discovery drafts also set it false. Enable it only after
bridges work.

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
   zone tied to your SSH path locks you out. When `firewalld_cluster_profile`
   is true (the default, still only if `configure_firewalld` is true), zone
   `trusted` also gets the UMKIM overlay, Calico pod pool, and k3s service
   CIDR, plus any `wg-umkim` / `wg0` interface that exists. Inventory zones
   additionally open ingress TCP 80, 443, 30080, 30443, and 30081 (hub gateway
   and spoke Traefik NodePorts). API 6443 stays off the DROP zones; overlay and
   pod sources in `trusted` can reach it. Set `firewalld_cluster_profile: false`
   to skip that profile.

4. **Mid-run connectivity** — NM `connection up` during bridge creation can
   briefly reset the path Ansible uses. Dual-NIC bond experiments on bare metal
   dropped SSH before the bridge had a stable IP.

## Recommended order

```bash
# 1) Schema only (no remote changes)
ansible-playbook playbooks/validate-all.yml --tags validate -i inventory/example

# 2) Bridges/packages first; skip firewalld on first iron soak
ansible-playbook playbooks/configure-hypervisors.yml --tags prepare \
  -i inventory/example --limit hv01 \
  -e configure_firewalld=false

# 3) Verify SSH, bridges, and nmcli; then firewalld alone
ansible-playbook playbooks/configure-hypervisors.yml --tags configure_firewalld \
  -i inventory/example --limit hv01
```

Use `--limit` on one host. Prefer a nested HV or spare box before production
iron.

## Bare-metal soak status

| Pattern | Lab result |
|---|---|
| Nested HV `prepare` + bond failover | PASS |
| BM single-NIC bridge + GPU PT (`lab-gpu01`) | PASS — Rocky 10 libvirt and Proxmox 9; [gpu-passthrough.md](gpu-passthrough.md) |
| Bond uplink + `vm_network` bridge | Fixed in bridge scripts (re-test on iron) |
| BM dual-NIC bond mid-prepare | FAIL (SSH lost) — use mgmt NIC not in bond/bridge path |
| BM bulk prepare on daily SSH NIC | Skipped by policy until layout is safe |

## Related

- [discovery-to-create.md](discovery-to-create.md) — full workflow
- [testing-strategy.md](testing-strategy.md) — lab VLAN / PXE safety
- [gpu-passthrough.md](gpu-passthrough.md) — lab-gpu01 Rocky 10 then PVE 9
