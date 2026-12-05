# Cisco SG300-28 (L2 access switch)

Physical L1 for the homelab: one managed switch, two L2 broadcast domains.

| L3 (`networks[]`) | VLAN | Encoding | TempXE |
|---|---|---|---|
| `mgmt_nw` `192.168.1.0/24` (provider) | 1 | untagged / native | no |
| `lab_nw` `172.16.10.0/24` (internal) | 10 | untagged on access ports, tagged on trunks | yes |

YAIDAP does **not** configure switches. This document is the switch-side contract the
inventory depends on: keep VLAN 1 = provider and VLAN 10 = internal, and every
`tag: ""` uplink in `inventory/homelab/` keeps working.

The switch stays in **L2 mode**. It tags/untags per port and does no routing;
`172.16.10.1` (OpenWrt VM on bck) stays the only inter-network router.

## Topology

```text
ISP router ──(gi25, untagged VLAN 1)──┐
provider PCs / notebook ──────────────┤
bck provider NIC (enp3s0, gi23) ──────┤      SG300-28 (L2)
                                      ├──► VLAN 1  untagged
bck lab NIC (enp0s20f0u2, gi18) ──────┤
virt03 / virt04 / nas01 ──────────────┤      VLAN 10 untagged
virt01 (gi13) ────────────────────────┤      trunk: VLAN 1 untagged + VLAN 10 tagged
virt02 (gi14) ────────────────────────┘      trunk: VLAN 1 untagged + VLAN 10 tagged
```

OpenWrt runs as a VM on bck and keeps one leg per domain — `n0p1_lab_nw` (USB,
`172.16.10.1`) and `n0p0_mgmt_nw` (onboard). Segmentation is done by bck's two
NICs, not by the switch. `tempxe_bind_interface: n0p1_lab_nw` stays unchanged.

## Addressing

Every host uses the **same last octet** on both networks (except bck, kept at
`.40`, and the provider-only guests):

| Host | Provider `192.168.1.x` | Lab `172.16.10.x` |
|---|---|---|
| openwrt01 (gateway) | — (PPPoE) | `.1` |
| virt01 | `.2` | `.2` |
| virt02 | `.3` | `.3` |
| virt03 | `.4` | `.4` |
| bck (controller) | `.40` | `.5` |
| virt04 | `.6` | `.6` |
| nas01 | `.7` | `.7` |
| dual-homed-0 | `.77` | `.77` |
| thin-single-0 | `.151` (old, keep stopped) | — |
| umkim-thin-prod | `.151` (active on nas01) | — |
| thin-ha-0/1/2 | — | `.104/.105/.106` |
| sg300 | `.254` | — |

`.2`–`.7` sit **below** the ISP router's DHCP pool (`.200`–`.240`), so there is no
lease collision. `.9` is a fixed NanoKVM and `.11` the operator notebook — both
must stay clear when adding hosts.

## Port map

| Ports | Mode | VLAN | Use |
|---|---|---|---|
| gi1 | access | 10 | PXE staging port (install / discovery boots) |
| gi2–gi6 | access | 10 | virt03, virt04, nas01, lab spares |
| gi7–gi11 | access | 1 | provider PCs / APs |
| gi12 | access | 1 | provider spare (temporary lab bridge during migration) |
| gi13–gi14 | **trunk** | 1U + 10T | virt01, virt02 — one cable each |
| gi15–gi17 | access | 10 | lab spares |
| **gi18** | access | 10 | **bck lab NIC** `enp0s20f0u2` — `172.16.10.5`, TempXE bind |
| gi19–gi22 | access | 1 | provider spares |
| **gi23** | access | 1 | **bck provider NIC** `enp3s0` — `192.168.1.40` |
| **gi24** | access | 1 | management / notebook |
| **gi25** | access | 1 | **ISP router — never touch** |
| gi26 | access | 1 | spare dedicated uplink |
| gi27–gi28 | — | — | combo RJ-45/SFP, free (future fiber trunk) |

gi25–gi28 are the 4 special-purpose ports (2 dedicated uplinks + 2 combo). All 28
ports are functionally identical; the separation above is a safety convention, so
range commands never reach the ISP or notebook port.

## Switch configuration

```text
configure terminal
hostname lab-sg300

vlan 10
 name lab-internal
 exit

! lab region (untagged VLAN 10)
interface range gi1-6,gi13-18
 description LAB-L2
 switchport mode access
 switchport access vlan 10
 no shutdown
 exit

! the two one-cable hypervisors: native VLAN 1, tagged VLAN 10
interface range gi13-14
 description TRUNK-HV
 switchport mode trunk
 switchport trunk native vlan 1
 switchport trunk allowed vlan add 10
 exit

! provider region + management + ISP (default VLAN 1)
interface range gi7-12,gi19-25
 description PROVIDER-L2
 switchport mode access
 no shutdown
 exit

interface gi25
 description ISP-UPLINK-DO-NOT-CHANGE
 exit

interface vlan 1
 ip address 192.168.1.254 255.255.255.0
 no shutdown
 exit
ip default-gateway 192.168.1.1
spanning-tree mode rstp
end
copy running-config startup-config
```

Notes:

- `gi13-14` appear in both ranges — the later trunk block wins.
- Management stays on VLAN 1 at `192.168.1.254`, reachable from every untagged
  port. Never change the notebook/ISP ports while you depend on that path.
- Keep `switchport trunk native vlan 1` identical on every trunk. A trunk with
  native 10 would leak internal frames onto the provider segment untagged.
- Do not switch the unit to L3 mode: it reboots and erases the startup config,
  and routing belongs to the OpenWrt VM.

## One cable per hypervisor

A host that needs both networks has exactly one cable, landing on a trunk port:

| Layer | Provider (`mgmt_nw`) | Internal (`lab_nw`) |
|---|---|---|
| Switch port | untagged (native VLAN 1) | tagged VLAN 10 |
| Host NIC | `bridge-n0p0_mgmt_nw` on `n0p0` | `bridge-n0p0_lab_nw` on `n0p0.10` |
| Inventory | `tag: ""` | inherits `networks[].tag: "10"` |

The host NIC learns from `tag`: `nmcli_create_bridge.sh.j2` bridges the physical
interface for `tag: ""`, `nmcli_create_bridge_vlan.sh.j2` creates the `n0p0.10`
subinterface and bridges that for `tag: "10"`.

Lab-only hosts (virt03, virt04, nas01) keep `tag: ""` on their single uplink and
are simply plugged into an access-VLAN-10 port. No inventory change.

## Migration runbook

The old internal switch is the bridge, not the obstacle: bridge it to the SG300
with one access-VLAN-10 port and move cables one at a time with no outage.
`192.168.1.254` (VLAN 1) is never touched by any step.

### 0 — Backup and identify

```text
show running-config
show interfaces status
show interfaces switchport
show vlan
show mac address-table
```

Save the `show running-config` output; it is the rollback file. Match MACs to
devices (`show mac address-table`) and confirm which port is the notebook cable.

### 1 — Base config (additive, breaks nothing)

VLAN 10 created but unattached, notebook + ISP ports described, management IP
unchanged. Run the `vlan 10` and `interface gi24/gi25` parts of the config above.

Checkpoint: `show vlan` shows VLAN 10 with no ports; `.254` answers; lab still works.

### 2 — Temporarily bridge the old internal switch

```text
interface gi12
 description LAB-BRIDGE-OLD-SW
 switchport mode access
 switchport access vlan 10
 no shutdown
 exit
```

Plug gi12 into the old switch. Untagged-to-untagged: the existing lab L2 now
spans both switches, so `172.16.10.1`, TempXE and every lab host stay reachable
while cables move.

### 3 — Move lab-only devices

Enable `gi1-6,gi15-18`, then move bck's lab NIC (gi18) first, then virt03,
virt04, nas01. Each move is the same L2, so it is a few seconds of link flap.
`ping 172.16.10.1`, `.4`, `.7` from bck after each.

### 4 — Trunk hypervisors, one at a time

Port state is flipped around `prepare` so the host is never stranded:

| Step | Switch port | Inventory / action |
|---|---|---|
| A | `switchport mode trunk` + `switchport trunk native vlan 10` | — |
| B | — | remove the `n0p1` uplink, keep the `lab_nw` attachment, `prepare --limit virt01` |
| C | `switchport trunk native vlan 1` + `switchport trunk allowed vlan add 10` | verify lab IP still answers |
| D | — | add the `mgmt_nw` attachment (`tag: ""`), `prepare` again |
| E | — | unplug the USB provider dongle |

Order matters: during B the host only knows untagged lab, so native must be 10;
during D it is tagged-lab + untagged-mgmt, so native must be 1.

Final `host_vars/virt01.yml` uplink (same shape for virt02 with its own MAC/IP):

```yaml
uplinks:
  - name: n0p0
    physical_network: default_l2
    interface: enp0s31f6
    mac_address: "e8:6a:64:56:e3:93"
    networks:
      - zone: lab                        # tagged 10 via networks[].tag
        model: e1000
        cloudinit: false
        pxe: true
        vm_network: true
        network_name: lab_nw
        bridge_name: n0p0_lab_nw
        ip: "172.16.10.2"
        default_route: true
        tcp_open: [22, 5900-5999]
        udp_open: []
        services_open: [nfs, rpc-bind, mountd]
      - zone: external                   # untagged native VLAN 1
        model: e1000
        cloudinit: false
        pxe: false
        vm_network: true
        network_name: mgmt_nw
        tag: ""
        bridge_name: n0p0_mgmt_nw
        ip: "192.168.1.110"
        default_route: false
        tcp_open: [22]
        udp_open: []
        services_open: []
```

Guests that pinned the removed dongle bridges move to the surviving uplink
(`create_vm.yml` fails the bridge check otherwise):

| File | Change |
|---|---|
| `host_vars/dual-homed-0.yml` | both attachments → `hypervisor_uplink: n0p0`, `bridge_name: n0p0_mgmt_nw` |
| `host_vars/thin-single-0.yml` | `hypervisor_uplink: n0p0`, `bridge_name: n0p0_mgmt_nw` |

### 5 — Retire the old switch

Disconnect gi12, remove the bridge port config, move leftovers, save.

### 6 — TempXE safety vars

`inventory/homelab/group_vars/all/all.yml` currently sets none of them:

```yaml
tempxe_dhcp_mode: server
tempxe_bind_interface: n0p1_lab_nw
tempxe_dhcp_deny_unknown_clients: true
```

Without the bind, a multi-homed bck can answer DHCP on the provider NIC — the
failure [testing-strategy.md](testing-strategy.md) warns about.

## PXE / reinstall

Firmware only sees the untagged VLAN, so an install boots from the staging port
gi1 (permanent access VLAN 10) or from a trunk port temporarily set to access:

```text
interface gi13
 switchport mode access
 switchport access vlan 10
 exit
! ... boot, TempXE answers on 172.16.10.x, install ...
interface gi13
 switchport mode trunk
 switchport trunk native vlan 1
 switchport trunk allowed vlan add 10
 exit
```

Run `prepare` after the OS boots (runbook step 4 B–D for a trunked host).

## Applying the configuration

`docs/switch-sg300.cfg` is the complete, auditable config (comments included).
YAIDAP does **not** push switch firmware config as part of `prepare`/`configure`;
it is a deliberate, separate step:

```bash
# 1. credentials come from the vault, not the environment
cp inventory/example/group_vars/all/vault.yml.example \
   inventory/homelab/group_vars/all/vault.yml
$EDITOR inventory/homelab/group_vars/all/vault.yml    # vault_switch_username/_password
ansible-vault encrypt inventory/homelab/group_vars/all/vault.yml
export ANSIBLE_VAULT_PASSWORD_FILE=.vault-pw          # keep outside the tree in real use

# 2. read-only: version, vlan, switchport, running-config (also backs up the
#    pre-change config under inventory/<inv>/generated/switch-backups/)
ansible-playbook playbooks/configure-switches.yml --tags read_config -i inventory/homelab

# 3. apply + `copy running-config startup-config`, aborts on the first rejected line
ansible-playbook playbooks/configure-switches.yml --tags apply -i inventory/homelab
```

Idempotent: re-running `--tags apply` on an already-configured unit is a no-op
(46 lines applied, no rejects).

A managed switch is not a provisionable host: it lives in the `switches` group,
every `hosts: all` playbook excludes it, and the host roles refuse it outright
([switch-integration.md](switch-integration.md)).

### Dialect notes (firmware 1.4.11.5, verified on the live unit)

| Gotcha | Correct form |
|---|---|
| VLAN creation | `vlan database` → `vlan 10` → `exit`. There is no `interface vlan`-style VLAN block; ` name ...` is rejected |
| System mode | `set system mode switch` (not `l2`). Already persisted; changing it **erases the startup config** |
| Management IP | must be `Static` before `ip default-gateway` is accepted ("Change the interface to Static first"), and setting it raises an interactive `[Y/N]` |
| Config echo | `switchport mode trunk`, `switchport trunk native vlan` and `switchport mode access` do **not** appear in `show running-config`; verify with `show vlan` / `show interfaces switchport <port>` |
| Verify command | `show interfaces switchport` needs a port (`show interface switchport gi13`) |
| `no ip telnet server` | valid on some builds, rejected here (telnet already off); kept out of the payload |

### What the config deliberately does not do

- **No `set system mode`.** EXEC-level, already L2, and a mode change erases the
  startup config.
- **No management-IP block in the payload.** It is one-time (already applied) and
  its `[Y/N]` confirmation makes it non-idempotent; it is documented in
  `switch-sg300.cfg` as comments instead.
- Every line is checked against the live CLI: the driver aborts on
  `% Unrecognized command`, so a wrong dialect never half-applies silently.


### Fresh-unit warning

A factory-default SG300 has **every port untagged in VLAN 1** and no management
VLAN separation. Before applying:

```text
show interfaces status      ! which port is the notebook really on?
show mac address-table      ! confirm your own MAC's port
```

`docs/switch-sg300.cfg` keeps `gi1` on VLAN 1 for exactly this reason (it is the
notebook's port on the homelab unit) and designates `gi24` for management once the
cable is moved. Never make the port you are connected through an access-VLAN-10
port mid-apply.

### SSH quirk

SG300 firmware only offers legacy algorithms (`ssh-rsa`, `ssh-dss`,
`diffie-hellman-group-exchange-sha1/group1-sha1`, `aes128-cbc`). Modern OpenSSH
refuses those, so the script opts back in **for the switch session only**. Keep
that scope: don't put `+ssh-rsa` in `~/.ssh/config` globally.

## Verification

```text
show vlan
! gi1-6,15-18 in VLAN 10 · gi7-12,19-25 in VLAN 1 · gi13-14 = 1U,10T

show interfaces switchport gi13
! Ingress UnTagged VLAN (NATIVE): 1   Port is member in: 1 (Untagged), 10 (Tagged)

show spanning-tree
show running-config
```

On a trunked host after `prepare`: `ip -br addr` shows `n0p0_lab_nw`
`172.16.10.x` and `n0p0_mgmt_nw` `192.168.1.x`; `ping 172.16.10.1` and
`ping 192.168.1.1` both answer.

## Rollback

Before step 5 the old switch still carries every lab path, so abandoning the
SG300 is enough. Per trunk port: `switchport trunk native vlan 10` restores the
untagged lab state; `no switchport mode` returns the port to default VLAN 1.
Do not `no vlan 10` while ports are members.

## Hardening appendix — provider on VLAN 100

VLAN 1 is the default/management VLAN, so any unconfigured port lands in
provider. To make that impossible, move provider data to VLAN 100 and leave
VLAN 1 with no ports:

```text
vlan 100
 name provider
 exit
interface range gi7-12,gi19-25
 switchport access vlan 100
 exit
interface range gi13-14
 switchport trunk native vlan 100
 exit
interface vlan 1
 no ip address
 exit
interface vlan 100
 ip address 192.168.1.254 255.255.255.0
 exit
```

Inventory, OpenWrt and the TempXE bind are unchanged — only the VID differs.
Do this as a separate phase after the cutover has run clean, and only from a port
that is already VLAN 100 (or console), since management moves with it.

## Related

- [inventory-model.md](inventory-model.md) — `networks` / `uplinks`, `tag` overrides
- [lab-provisioning.md](lab-provisioning.md) — controller **bck**, TempXE flows
- [prepare-safety.md](prepare-safety.md) — rewiring NICs and the SSH guard
- [testing-strategy.md](testing-strategy.md) — lab VLAN / PXE safety
