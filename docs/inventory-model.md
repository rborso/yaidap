# Inventory model

YAIDAP is inventory-driven. Most behavior comes from shared objects in
`inventory/*/group_vars` and per-host overrides in `host_vars`.

## Shared objects

### `networks`

Canonical L2/L3 networks referenced by name from host `uplinks`.

| Field | Meaning |
|---|---|
| `network_name` | Unique name referenced by uplinks |
| `cidr` | Network CIDR |
| `gw` | Gateway address |
| `dns` | DNS server |
| `domain` | DNS suffix |
| `tag` | VLAN tag; empty string means untagged |
| `physical_network` | Logical fabric / trunk name |
| `default_route` | Whether this network should own the default route |

### `storages`

Backends used when creating VM disks (`local` path pools today).

### `disks`

Boot/data disks for bare metal or VMs (`size`, `format`, `storage`, …).

### `uplinks`

The multi-NIC / bridge model. Each uplink is a physical (or bond) attachment
that can carry one or more networks:

```yaml
uplinks:
  - name: n0p0
    physical_network: default_l2
    mac_address: "00:11:22:33:44:55"
    networks:
      - zone: external
        network_name: mgmt_nw
        vm_network: true
        ip: "{{ ansible_host }}"
        tcp_open: [22]
        udp_open: [53]
        services_open: []
      - zone: lab
        network_name: lab_nw
        vm_network: true
        ip: "172.16.10.2"
        tcp_open: [22]
```

Important fields:

| Field | Meaning |
|---|---|
| `uplinks[].name` | Uplink id; default bridge names derive from it |
| `mac_address` / `ifname` | How the physical NIC is selected |
| `networks[].network_name` | Must exist in `networks` |
| `networks[].vm_network` | Hypervisor creates a libvirt/bridge for guests |
| `networks[].bridge_name` | Optional explicit bridge name |
| `networks[].zone` | firewalld zone when `configure_firewalld` is true |
| `tcp_open` / `udp_open` / `services_open` | firewalld openings for that interface |

`configure-common` normalizes `uplinks` into `interfaces` / `interfaces_dynamic`
before hypervisor, firewalld, and provisioning logic runs.

## VM placement

Guests set `vm_location` to the inventory hostname of the hypervisor that should
own the VM. `provisioning_provider` defaults to `libvirt` (`proxmox` also exists).

## Discovery notes

`playbooks/discover-hosts.yml` (tag `check_host_details`) and tempxe
`tempxe_discovery` collect hardware into a generated host_vars draft.

Generated `uplinks` / `notes.nics` include **physical NICs only** (sysfs
`/sys/class/net/<if>` not under `devices/virtual`). Bridges, bonds, VLANs,
dummy, and vnet taps are omitted so the draft describes the host, not the
current runtime network stack.

Inventory-shaped fields stay under `disks` / `uplinks`. Extra detail that is
**not** consumed by prepare/create roles is stored under `notes`:

| `notes` key | Contents |
|---|---|
| `system` / `motherboard` / `bios` | DMI product and board identity |
| `cpu` | Vendor, model, topology, hypervisor |
| `memory` | Total KiB + DIMM manufacturer/part/serial |
| `disks` | Vendor, model, serial, WWN, transport (beyond inventory `disks[].disk`) |
| `gpus` | PCI address, vendor name/id, device id, driver |
| `nics` | ifname + MAC (informational) |

A JSON twin is written next to the YAML as `*.notes.json`.
