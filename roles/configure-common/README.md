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
