---
# Interplay between an L2 switch and YAIDAP's host automation.
#
# The switch is not a provisionable host. It is inventoried (group `switches`)
# only so playbooks can exclude it, and it is managed with [switch-sg300.md](switch-sg300.md).
# Nothing here runs ansible against the switch.

## Why it must not be an `all` host

These playbooks target `hosts: all` and run Linux-side tasks (facts, packages,
bridges, TempXE arming):

| Playbook | Would do to a switch |
|---|---|
| `configure-hosts.yml` | packages, bridges, host entries |
| `configure-tempxe.yml` | PXE artifacts, dnsmasq, arming |
| `discover-hosts.yml` | `setup` + NIC/disk discovery |
| `discover-pxe.yml` | PXE discovery lifecycle |
| `install-bare-metal.yml` | kickstart / PXE install |

Every one of them now carries `!switches` (default `switches`), so an
L2 device in a separate group is invisible to them even when it shares the
inventory. Nothing changes for inventories without a `switches` group.

If a switch is named explicitly (`--limit sg300`) or placed in `hypervisors`, the
host roles refuse instead of guessing:

```text
Refusing to treat 192.168.1.254 as a Linux host: it is in group 'switches'.
```

## Where a host's switch port is defined

On the uplink, next to its MAC — the only place that ties a cable to a port:

```yaml
uplinks:
  - name: n0p0
    mac_address: "e8:6a:64:56:e3:93"
    switch: sg300            # inventory hostname in group `switches`
    switch_port: gi13        # vendor port id
```

Physical L1 facts only: `prepare` never reads them, no IP/bridge/VLAN is derived
from them, and they are not synced to the device. They exist so the runbook and
`tempxe_start` can name the exact port. Validate rejects `switch_port` without
`switch`, and a `switch` outside the `switches` group.

## What the switch contract is

The inventory treats the switch as a set of L1 guarantees:

| Port mode | `networks[]` | uplink attachment |
|---|---|---|
| `access` VLAN 1 (untagged) | `mgmt_nw` | `tag: ""` |
| `access` VLAN 10 (untagged) | `lab_nw` | `tag: ""` + `physical_network: lab_access_l1` |
| `trunk` native 1, tagged 10 | both on one NIC | `lab_nw` inherits `tag: "10"`, `mgmt_nw` `tag: ""` |

A host on a trunk must not use `tag: ""` for `lab_nw` — untagged frames land in
provider. See [switch-sg300.md](switch-sg300.md) for the port map.

## Port switching for provisioning

An install/discovery boot needs **untagged VLAN 10**, because firmware only
sends untagged frames:

1. `configure_tempxe` builds the artifacts (no switch change).
2. `tempxe_start` arms hosts and prints, per PXE host, whether its port is trunk
   or access (`switch_port_plan`). Flip any trunk port to `switchport access vlan 10`
   (or move the cable to the staging port `gi1`).
3. Boot → install → `tempxe_stop`.
4. Flip the port back to trunk and run `prepare`.

A host whose inventory record is on a trunk is *not* reachable by PXE until that
flip; the plan is emitted so it is visible before the window, not during it.

## Adding a new switch

1. Create `switches.yml` with a `switches` group (copy `inventory/example/switches.yml`).
2. Leave the host out of `hypervisors` / `guests` / `controllers`.
3. Record the port plan in `host_vars/<switch>.yml` as a comment.
4. Apply the vendor config by hand. YAIDAP does not manage switch firmware.
