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
| `default_route` | Catalog default for whether this L3 owns the host default route |

`tag` and `physical_network` on `networks[]` are **defaults**. An uplink attachment may
override them (see below) so the same L3 object can be presented with different L1
encoding on different NICs.

### `storages`

Catalog of backends (like `networks`). Guest `disks[].storage` and hypervisor
`prepare` both use this list. Scope an entry with `os:` (family prefix) and/or
`hosts:` so Rocky/libvirt and Proxmox can share one catalog.

```yaml
storages:
  - name: local
    type: local          # alias of dir; libvirt file pool
    path: /opt/local
    os: [rocky]
  - name: local-lvm
    type: lvmthin
    builtin: true        # installer-created; prepare does not touch it
    os: [proxmox]
  - name: toshiba
    type: unused         # extra disk; change type when you want prepare to use it
    disk: disk1          # disks[].name on that host
    hosts: [virt03]
  - name: nfs-iso
    type: nfs
    server: 172.16.10.2
    export: /export/iso
    path: /mnt/nfs-iso
    content: iso,vztmpl,backup
    shared: true
```

| Field | Meaning |
|---|---|
| `name` | Id referenced by guest `disks[].storage`; Proxmox `pvesm` id |
| `type` | Backend kind (see below). `local` is an alias of `dir` |
| `path` | Directory or mountpoint (`dir` / `nfs` / libvirt disk files) |
| `disk` | Extra local disk: `disks[].name` or a device path |
| `server` / `export` | NFS server and export path (`type: nfs`) |
| `content` | Proxmox `pvesm` content (optional) |
| `builtin` | Already exists (PVE installer `local-lvm`); prepare skips create |
| `os` | List of `os` families or exact values (`rocky`, `proxmox`, `proxmox-9`) |
| `hosts` | List of inventory hostnames this entry applies to |
| `shared` | Hint that more than one HV may use it (NFS) |

`--tags validate` and `prepare` refuse a type that is not valid for the
hypervisor `os`:

| `os` family | Allowed `type` |
|---|---|
| `rocky*` | `dir` (`local`), `nfs`, `unused` |
| `proxmox*` | `dir`, `nfs`, `lvmthin`, `lvm`, `zfspool`, `unused`, `extend_local_lvm` |

Guest `disks[].storage` must exist in the catalog **and** apply to
`vm_location` (same `os` / `hosts` filters). Dual-role hosts (nested PVE as a
libvirt guest) keep `disks[].storage: local` for the qcow2 on the parent HV;
the extra disk backend is a separate `storages[]` row with `disk: disk1`.

### Extra local disks (`storages[].disk`)

The installer uses `disks[].bootdisk: true`. Any other disk is left alone until
a `storages[]` entry points at it. Default extra-disk type is **`unused`**.

| `type` | What prepare does | Typical Proxmox content |
|---|---|---|
| `unused` | Nothing | — |
| `lvmthin` | New VG + thin pool, `pvesm add lvmthin` | `images,rootdir` |
| `lvm` | New VG, `pvesm add lvm` (thick) | `images,rootdir` |
| `dir` | `ext4` + fstab if `disk` is set; `mkdir` / `pvesm add dir` | `iso,vztmpl,backup,snippets` |
| `zfspool` | `zpool create`, `pvesm add zfspool` | `images,rootdir` |
| `extend_local_lvm` | `pvcreate` + `vgextend pve` + grow thin pool `data` | existing `local-lvm` |
| `nfs` | Rocky: fstab + mount. Proxmox: `pvesm add nfs` | `iso,vztmpl,backup` |

Optional keys: `path` (dir/nfs mount, default `/mnt/<name>`), `vg_name`,
`thinpool`, `extend_vg` (default `pve`), `extend_thinpool` (default `data`),
`options` (NFS mount/`pvesm --options`).

Changing `type` on a disk that already has a filesystem of a different kind is
refused.

### `nfs_exports` (NFS server side)

Exporting a share *from* a hypervisor is a host-level key, separate from guest
`storages[]`. `prepare` installs `nfs-utils`, renders
`/etc/exports.d/yaidap.exports`, applies it, and opens the `nfs` / `rpc-bind` /
`mountd` firewalld services when firewalld is running (and
`configure_firewalld` is false).

```yaml
nfs_exports:
  - path: /mnt/nas01_hdd2/umkim-thin   # directory to export (make it 0777 for shared media)
    clients:
      - 192.168.1.151                  # client address, CIDR, or hostname
      - 10.244.0.0/16                  # pod CIDR, WG subnet, ...
    options: rw,sync,no_subtree_check,no_root_squash
    mode: "0777"                       # optional directory mode (default 0755)
    firewalld_zone: external           # optional: zone fronting the client net
```

| Field | Meaning |
|---|---|
| `path` | Directory exported (`mode` controls its permissions) |
| `clients` | List of NFS clients (bare IP → `/32`); CIDR entries pass through |
| `options` | Export options (default `rw,sync,no_subtree_check,no_root_squash`) |
| `firewalld_zone` | Optional zone to open `nfs`/`rpc-bind`/`mountd` in. When omitted, the role picks the zone of the host interface whose subnet contains each single-IP client, and falls back to the default zone |
| `mode` | Directory mode, e.g. `0777` for world-writable shared media |

Do not export a path that is itself a shipped `storages[]` mount unless that
storage exists first; back the export with a `dir`/`nfs` storage or an existing
directory. Set `skip_firewalld_nfs_ports: true` to manage the ports yourself.

### `disks`

Boot/data disks for bare metal or VMs (`size`, `format`, `storage`, …).

| Field | Meaning |
|---|---|
| `name` | Inventory label (`bootdisk`, `disk1`, …). `storages[].disk` can point here |
| `disk` | Block device selector (see below) |
| `bootdisk` | Whether this disk is the OS install target |
| `size` | Size in GiB (planning / VM create) |
| `storage` | `storages[].name` (VM guests; parent HV pool) |
| `format` | VM disk format (`qcow2`, `raw`) |
| `cache` | libvirt QEMU cache mode for VM disks (`writeback`, `none`, `unsafe`, `directsync`). Defaults to **`none`** (`vm_default_disk_cache`) so writes are really on disk. Override per disk, or set `vm_default_disk_cache: ''` to fall back to QEMU's buffered default |
| `mountpoint` | Optional post-install mount (bare metal) |

**`cache` on VM disks.** YAIDAP renders `cache='none'` by default
(`vm_default_disk_cache: none` in `roles/configure-provisioning/defaults`), so
guest writes really reach the disk: QEMU opens the image with O_DIRECT and
honours flushes. Measured on this stack (Rocky 10 / libvirt 12.5 / QEMU 10.1,
XFS on a consumer SATA SSD, qcow2), from QMP `query-block`:

| disk `cache:` | QEMU cache object | meaning |
|---|---|---|
| `none` **(default)** | `direct=true, no-flush=false` | O_DIRECT, flushes honoured |
| `directsync` | `direct=true`, flushes honoured | same family |
| `writeback` | `direct=false, no-flush=false` | buffered in host page cache |
| *(omitted via `vm_default_disk_cache: ''`)* | `direct=false, no-flush=false` | QEMU's buffered default |
| `unsafe` | `no-flush=true` | flushes dropped — not power-off safe |

The durability choice is `none` vs `writeback`: with `writeback`, writes the
guest has not flushed live in the host page cache and are lost on a power cut
(consistent-but-stale); with `none` they are on disk. Cost measured on the same
image:

| mode | sequential write | 4k write+flush |
|---|---|---|
| `none` | **151 MB/s** | 26.9 ops/s |
| `writeback` | 230 MB/s | 28.6 ops/s |

~34% less sequential throughput for durability. Use
`disks[].cache: writeback` on throwaway guests, or
`vm_default_disk_cache: ''` to restore the old buffered default globally.

```yaml
disks:
  - name: bootdisk
    disk: vda
    bootdisk: true
    format: qcow2
    storage: local
    size: 40
    cache: writeback       # optional; see KNOWN_LIMITATIONS.md (single-node k3s)
```

**`disk` accepts three forms:**

| Form | Example | Use |
|---|---|---|
| Kernel name | `sda`, `nvme0n1` | VMs and simple lab hosts |
| Kickstart id | `disk/by-id/ata-TOSHIBA_THNSNJ256G8NU_E000000000000005` | Bare metal (stable across reboots) |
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
    disk: disk/by-id/ata-KINGSTON_SA400S37120G_E000000000000004
    bootdisk: true
    size: 112
    use_full_disk: true
  - name: disk1
    disk: disk/by-id/ata-TOSHIBA_THNSNJ256G8NU_E000000000000005
    bootdisk: false
    size: 239
    use_full_disk: true

storages:
  - name: toshiba
    type: unused
    disk: disk1
    hosts: [virt03]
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
    switch: sg300              # optional: which switch this NIC is patched to
    switch_port: gi25          # optional: vendor port id on that switch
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

`switch` / `switch_port` are **physical L1 wiring** (which port is this cable in).
They are optional, never touched by `prepare`, and not used for addressing — no
role derives an IP, bridge, or VLAN from them. What they buy:

- `tempxe_start` names the exact port to flip for a PXE boot instead of telling you
  to go find it;
- the switch operator has the port map in the inventory, next to the MAC that the
  switch's MAC table will show;
- a port conflict (two hosts claiming one port) is visible in review.

Validate refuses `switch_port` without `switch`, and refuses a `switch` that is not
in the `switches` group.

Important fields:

| Field | Meaning |
|---|---|
| `uplinks[].name` | Uplink id; default bridge names derive from it |
| `uplinks[].physical_network` | Fabric name for this NIC (used when attachment omits override) |
| `uplinks[].switch` | Optional: inventory hostname of the L2 switch this NIC is patched to (group `switches`) |
| `uplinks[].switch_port` | Optional: vendor port id on that switch (`gi13`, `Te1/1`) |
| `mac_address` | Required on physical HV uplinks (and bond members). Kernel ifname is resolved from this MAC on the live host. |
| `ifname` / `interface` | Optional discovery-time hint only. `prepare` / firewalld / bonds ignore it when a MAC is set. |
| `networks[].network_name` | Must exist in `networks` |
| `networks[].tag` | Optional override of `networks[].tag` for this attachment only (`""` = untagged) |
| `networks[].default_route` | Optional override of `networks[].default_route` for this attachment only |
| `networks[].physical_network` | Optional override of fabric name for this attachment |
| `networks[].vm_network` | Hypervisor creates a guest bridge (`n0p0_lab_nw` on libvirt / `vmbr*` on Proxmox) |
| `networks[].bridge_name` | Optional explicit bridge name |
| `networks[].zone` | firewalld zone when `configure_firewalld` is true |
| `tcp_open` / `udp_open` / `services_open` | firewalld openings for that interface |

Effective L1 after normalize:

```text
effective_tag = attachment.tag if defined else networks[name].tag
effective_default_route = attachment.default_route
  if defined else networks[name].default_route
effective_physical_network = attachment.physical_network
  if defined else uplink.physical_network
```

`configure-common` normalizes `uplinks` into `interfaces` / `interfaces_dynamic`
before hypervisor, firewalld, and provisioning logic runs. Physical NIC
operations (`prepare` bridges/bonds, firewalld zone assignment) look up the
live kernel ifname from `mac_address` via sysfs. Inventory `interface:` is not
used for those operations when a MAC is present (Rocky vs Debian USB names). The same
`network_name` may appear on multiple uplinks (same L3, different L1); each
`(uplink, network_name)` pair must be unique, and non-empty host IPs must be
unique per `network_name`. At most one attachment per host should have
`default_route: true` (Proxmox `prepare` refuses more than one).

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

Joining those L1s into one broadcast domain is **OpenWrt VM ZTP**: set
`tempxe_openwrt_ztp.wan.lab_vlan` to the lab VID and
`tempxe_openwrt_ztp.lan.dhcp: false` when TempXE already serves DHCP.
Create uses `provision-vms.yml --tags create` (libvirt image + offline
disk inject, or SSH apply when LAN is already reachable). DynDNS, nginx
reverse proxy, and ACME are `playbooks/configure-routers.yml` (`configure-router`).

Concrete inventory copies live under `inventory/example/` (`hv-dual-l1`,
`vm-lab-trunk`, `vm-lab-access`; also classic trunk `hv01` and bond `hv-bond`).

When the trunk is a managed switch port instead of a second NIC, the untagged
(native) VLAN carries provider/`mgmt_nw` and the tagged VLAN carries `lab_nw` —
see [switch-sg300.md](switch-sg300.md) for the port map and migration order.

## VM placement

Guests set `vm_location` to the inventory hostname of the hypervisor that should
own the VM, or use **`least-utilized`** (or `auto`) to schedule on a Rocky libvirt
hypervisor from `groups['hypervisors']` by planned memory.

| Field | Meaning |
|---|---|
| `vm_location` | Concrete hypervisor hostname (pin), or `least-utilized` / `auto` |
| `vm_location_schedule` | Per-guest opt-out (`false` requires an explicit hostname) |
| `vm_scheduling_pool` | Per-hypervisor opt-out (`false` excludes host from the pool) |
| `hypervisor_memory_reserve_mib` | Host OS + libvirt headroom subtracted before guest sums |

Scheduling uses **planned memory** (sum of guest `memory` MiB, no ballooning).
CPU and disk are not balanced in v1. GPU passthrough guests must pin
`vm_location`. Proxmox guests are unchanged.

```bash
# Dry-run: can N schedulable guests fit?
ansible-playbook playbooks/plan-vm-placement.yml -i inventory/lab --tags plan

# Create: resolve placement on localhost (serial), then parallel create
ansible-playbook playbooks/provision-vms.yml -i inventory/lab --tags create \
  -e cloudinit_password='...'
```

`provision-vms.yml` runs three plays on create: gather hypervisor memory (parallel),
resolve placement (localhost, serial per guest), create VMs (parallel). Resolved
`vm_location` is written into `host_vars/<guest>.yml` for destroy/idempotency.

`provisioning_provider` defaults to `libvirt` (`proxmox` also exists).

When the hypervisor exposes the same `network_name` on more than one uplink,
guests must set `hypervisor_uplink` (on the guest attachment) to pick the bridge
path. Without it, create fails if more than one candidate matches the guest's
effective `physical_network`.

## OpenWrt VM (`tempxe_openwrt_ztp`)

Virtualized mode (`virtualized_qcow` / `virtualized_qcow_cloudinit`) downloads
the combined ext4 image, imports it as the guest disk, and bootstraps LAN/WAN
from inventory. Put LAN first in `uplinks` (eth0) and WAN second (eth1).

| Field | Meaning |
|---|---|
| `tempxe_openwrt_ztp.lan.*` | Static LAN address on `br-lan` |
| `tempxe_openwrt_ztp.lan.dhcp` | `false` disables dnsmasq/odhcpd on LAN (required while TempXE is DHCP) |
| `tempxe_openwrt_ztp.wan.proto` | `dhcp` / `static` / `pppoe` |
| `tempxe_openwrt_ztp.wan.pppoe_username` / `pppoe_password` | PPPoE credentials (demo: `vault_openwrt_pppoe_*` from the inventory vault) |
| `tempxe_openwrt_ztp.wan.pppoe_vlan` | Optional 802.1Q VID for the PPPoE session |
| `tempxe_openwrt_ztp.wan.lab_vlan` | Optional 802.1Q VID on the WAN NIC, bridged onto `br-lan` |
| `openwrt_root_password` | Root password written at first bootstrap |
| `openwrt_managed` | Skip Python fact gathering in `configure-common` |

## OpenWrt router services (`configure-router`)

| Field | Meaning |
|---|---|
| `openwrt_ddns_enabled` | Render `/etc/config/ddns` and restart `ddns` |
| `openwrt_dyndns_domain` | Hostname the updater publishes (`demo-ddns.example.test` in the demo) |
| `openwrt_public_dns_domain` | Apex whose A record and `*.apex` should land on this OpenWrt (`homelab.example.test` in the demo) |
| `openwrt_public_dns_domain_enabled` | When true, lab DynDNS answers the wildcard, OpenWrt dnsmasq overrides the zone, and nginx `:80` catch-all redirects to the first reverse-proxy host |
| `openwrt_ddns_redirect_target` | Optional HTTPS target for the DynDNS hostname; default is the first reverse proxy `host` |
| `openwrt_ddns_update_url` | Generic HTTP updater (`[DOMAIN]`, `[IP]`); empty uses `openwrt_ddns_service_name` (no-ip.com) |
| `openwrt_ddns_bind_network` | Network wget binds to; empty uses WAN. Lab ACME defaults this to `lan` so the updater on `172.16.10.2` is reachable |
| `openwrt_reverse_proxy_routes` | List of `{host, backend_host, backend_port, backend_scheme, acme}` (explicit names only; HTTP-01 cannot issue `*.` certs) |
| `openwrt_acme_server` | ACME directory URL; empty = Let's Encrypt (or staging if `openwrt_acme_staging`) |
| `openwrt_lab_acme` | Start Pebble + HTTP DynDNS on the controller (lab HTTP-01 without a public IP) |

Production Let's Encrypt needs a public A record and WAN :80 from the internet.
The demo inventory uses Pebble on virt01 because OpenWrt WAN is RFC1918.

NICs must use `cloudinit: false` (stock combined images ignore nocloud). If the
guest already answers on `ansible_host`, create applies UCI over SSH and does
**not** `virsh destroy` / nbd-mount the disk (do not take down a live lab
gateway).

## Discovery

`playbooks/discover-hosts.yml` (`check_host_details`) writes a draft
`host_vars/<host>.yml` with `CHANGE_ME` placeholders plus `notes` (hardware
detail not consumed by prepare/create). PXE discovery tarballs are collected
into the same `generated/host_vars/` tree with
`configure-tempxe.yml --tags collect_discovery` (also runs on `tempxe_stop`).
Physical NICs only — no bridges, bonds, or taps. Full workflow:
[discovery-to-create.md](discovery-to-create.md).

## GPU passthrough

Host prep is `gpu_passthrough_host` on the hypervisor (`prepare_gpu_passthrough`).
Guest attach is `gpu_passthrough` on the VM (`create`). Pin PCI addresses from
`notes.gpus[].pci`. One guest at a time — the GPU cannot be bound in two VMs.

| Field | Where | Meaning |
|---|---|---|
| `gpu_passthrough_host.enabled` | HV | Bind listed PCI funcs to `vfio-pci`, IOMMU kernel args, blacklist host nvidia/nouveau |
| `gpu_passthrough_host.pci_devices` | HV | Sysfs addresses (`0000:01:00.0`) |
| `gpu_passthrough_host.vfio_device_ids` | HV | Optional `vendor:device` ids for `vfio-pci` (`10de:1f82`) |
| `gpu_passthrough_host.kernel_args` | HV | Default `intel_iommu=on iommu=pt` (Intel). Reboot when args change |
| `gpu_passthrough.enabled` | guest | Attach those devices (`hostdev` / Proxmox `hostpci`) |
| `gpu_passthrough.pci_devices` | guest | Same addresses as the HV list (or `auto_detect`) |
| `gpu_passthrough.include_audio_function` | both | Include HDMI audio (`01:00.1`) |

Lab soak (Rocky 10 libvirt, then Proxmox 9): [gpu-passthrough.md](gpu-passthrough.md).

## Related

- [discovery-to-create.md](discovery-to-create.md)
- [gpu-passthrough.md](gpu-passthrough.md)
- [prepare-safety.md](prepare-safety.md)
- [getting-started.md](getting-started.md)
