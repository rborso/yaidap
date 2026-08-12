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
| `tag` | Default VLAN tag; empty string means untagged |
| `physical_network` | Default logical fabric / trunk name |
| `default_route` | Whether this network should own the default route |

`tag` and `physical_network` on `networks[]` are **defaults**. An uplink attachment may
override them (see below) so the same L3 object can be presented with different L1
encoding on different NICs.

### `storages`

Backends used when creating VM disks (`local` path pools today).

### `disks`

Boot/data disks for bare metal or VMs (`size`, `format`, `storage`, …).

| Field | Meaning |
|---|---|
| `name` | Inventory label (`bootdisk`, `datadisk`, …) |
| `disk` | Block device selector (see below) |
| `bootdisk` | Whether this disk is the OS install target |
| `size` | Size in GiB (planning / VM create) |
| `storage` | libvirt storage pool name (VM guests) |
| `format` | VM disk format (`qcow2`, `raw`) |
| `mountpoint` | Optional post-install mount (bare metal) |

**`disk` accepts three forms:**

| Form | Example | Use |
|---|---|---|
| Kernel name | `sda`, `nvme0n1` | VMs and simple lab hosts |
| Kickstart id | `disk/by-id/ata-TOSHIBA_THNSNJ256G8NU_45KB3082KFJX` | Bare metal (stable across reboots) |
| Full path | `/dev/disk/by-id/ata-…` | Same as kickstart id; used by shell tasks |

Prefer **`disk/by-id/…`** on bare metal. Kernel names like `sda`/`sdb` can swap after
reboot or firmware changes (SATA port order, USB adapters, etc.).

`check_host_details` / discovery now emit `disk/by-id/…` in generated host vars when
`/dev/disk/by-id` symlinks are available. Kickstart templates (`configure-tempxe`,
`configure-provisioning`) normalize all three forms automatically.

Example (virt03-style bare metal):

```yaml
disks:
  - name: bootdisk
    disk: disk/by-id/ata-TOSHIBA_THNSNJ256G8NU_45KB3082KFJX
    bootdisk: true
    size: 256
    use_full_disk: true
  - name: datadisk
    disk: disk/by-id/ata-KINGSTON_SA400S37120G_50026B767904465B
    bootdisk: false
    size: 120
    use_full_disk: true
```

Find ids on a live host: `ls -l /dev/disk/by-id` (skip `*-part*` entries).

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
| `uplinks[].physical_network` | Fabric name for this NIC (used when attachment omits override) |
| `mac_address` / `ifname` | How the physical NIC is selected |
| `networks[].network_name` | Must exist in `networks` |
| `networks[].tag` | Optional override of `networks[].tag` for this attachment only (`""` = untagged) |
| `networks[].physical_network` | Optional override of fabric name for this attachment |
| `networks[].vm_network` | Hypervisor creates a libvirt/bridge for guests |
| `networks[].bridge_name` | Optional explicit bridge name |
| `networks[].zone` | firewalld zone when `configure_firewalld` is true |
| `tcp_open` / `udp_open` / `services_open` | firewalld openings for that interface |

Effective L1 after normalize:

```text
effective_tag = attachment.tag if defined else networks[name].tag
effective_physical_network = attachment.physical_network
  if defined else uplink.physical_network
```

`configure-common` normalizes `uplinks` into `interfaces` / `interfaces_dynamic`
before hypervisor, firewalld, and provisioning logic runs. The same
`network_name` may appear on multiple uplinks (same L3, different L1); each
`(uplink, network_name)` pair must be unique, and non-empty host IPs must be
unique per `network_name`.

### Same L3, different L1

Example: trunk NIC carries `lab_nw` tagged; access NIC carries the same
`lab_nw` untagged toward a dumb switch.

```yaml
uplinks:
  - name: n0p0
    physical_network: default_l2
    mac_address: "aa:bb:cc:dd:ee:01"
    networks:
      - network_name: lab_nw          # inherits networks[].tag (e.g. "10")
        vm_network: true
        bridge_name: n0p0_lab_nw
        ip: "172.16.10.2"
  - name: n0p1
    physical_network: lab_access_l1
    mac_address: "aa:bb:cc:dd:ee:02"
    networks:
      - network_name: lab_nw          # same L3 object
        tag: ""                       # override: untagged on this NIC
        vm_network: true
        bridge_name: n0p1_lab_nw
```

Joining those L1s into one broadcast domain (e.g. OpenWrt as a VLAN converter)
is outside YAIDAP scope.

Concrete inventory copies live under `inventory/example/` (`hv-dual-l1`,
`vm-lab-trunk`, `vm-lab-access`; also classic trunk `hv01` and bond `hv-bond`).

## VM placement

Guests set `vm_location` to the inventory hostname of the hypervisor that should
own the VM. `provisioning_provider` defaults to `libvirt` (`proxmox` also exists).

When the hypervisor exposes the same `network_name` on more than one uplink,
guests must set `hypervisor_uplink` (on the guest attachment) to pick the bridge
path. Without it, create fails if more than one candidate matches the guest's
effective `physical_network`.

## Discovery

`playbooks/discover-hosts.yml` (`check_host_details`) writes a draft
`host_vars/<host>.yml` with `CHANGE_ME` placeholders plus `notes` (hardware
detail not consumed by prepare/create). Physical NICs only — no bridges, bonds,
or taps. Full workflow: [discovery-to-create.md](discovery-to-create.md).

## Related

- [discovery-to-create.md](discovery-to-create.md)
- [prepare-safety.md](prepare-safety.md)
- [getting-started.md](getting-started.md)
