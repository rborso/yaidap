# Known limitations

Short list of things YAIDAP does not fully automate, or that bite in the lab.

## Proxmox PXE (`embed_iso_in_initrd: false`)

Stock Proxmox installer initrd has **storage/USB modules only**. NIC drivers live on the ISO. Fetching the ISO over HTTP therefore needs NICs **before** the ISO exists.

TempXE copies all `drivers/net/ethernet` + `drivers/net/usb` plus common NIC firmware (`rtl_nic`, Intel `ice`, Broadcom `bnx2`/`bnx2x`, Mellanox, Chelsio, …) from `pve-installer.squashfs`. That is **not** every chipset. Wireless is out of scope for PXE.

`discover-hosts.yml --tags check_host_details` compares each physical NIC’s PCI/USB ID against `roles/configure-common/files/http-iso-nic-support.json` and records `http_iso_nic_check` in `notes.json`. Unsupported chipsets will PXE-boot with `ip a` showing only `lo` (or no address) until you embed the ISO (`embed_iso_in_initrd: true`, needs plenty of RAM) or extend that catalog.

The installer also configures **one** network (the PXE NIC). Extra NICs (USB mgmt, etc.) need `/etc/network/interfaces` / `vmbr1` after install. YAIDAP `prepare` does not create Proxmox bridges.

## Other

- **16 GiB hosts:** do not embed the ~1.7 GiB ISO in initrd (`ramdisk_size=16G` OOMs). Use HTTP ISO fetch.
- **`prepare` + firewalld** on the live SSH NIC can strand you — see [docs/prepare-safety.md](docs/prepare-safety.md).
- **OpenWrt LAN DHCP** must stay off while TempXE is the DHCP server on `lab_nw`.
- Example/demo inventory is the schema contract; personal hosts, vault, and Kubernetes are out of scope.
