# configure-common

Shared host preparation for YAIDAP.

## Responsibilities

- Normalize `uplinks` into `interfaces` / `interfaces_dynamic`
- Resolve kernel ifnames from live MAC (inventory `interface:` is a hint only)
- Validate inventory network mappings
- Optional host prep: packages, hosts file, NTP, lid-switch handling
  (`configure_ignore_lid_switch`, default true; systemd including Proxmox)
- Optional firewalld configuration driven by uplink zones and port lists
- Optional `check_host_details` hardware discovery export (`notes` + inventory draft)

## Main tags

| Tag | Purpose |
|---|---|
| `prepare` | Host preparation path |
| `configure_firewalld` | Firewalld only (still needs interface normalization tags) |
| `check_host_details` | Export discovered NIC/disk notes |
| `validate` | Role input validation |

Enable firewalld with `configure_firewalld: true`.

## Cluster firewall profile

`configure_firewalld` defaults to **false**. When it is true, `firewalld_cluster_profile`
(default **true**) also:

- puts `10.10.0.0/16` (UMKIM WireGuard), `192.168.0.0/16` (Calico pool), and
  `10.43.0.0/16` (k3s service CIDR) in zone `trusted`
- puts `wg-umkim` and `wg0` in `trusted` when those interfaces exist
- opens TCP 80, 443, 30080, 30443, and 30081 on each inventory zone

Those are the networks and ingress ports UMKIM already uses. UMKIM still adds
live node pod CIDRs at runtime. Kube API 6443 is not opened on the DROP zones.

