# Known limitations

Short list of things YAIDAP does not fully automate, or that bite in the lab.

## Proxmox PXE (`embed_iso_in_initrd: false`)

Stock Proxmox installer initrd has **storage/USB modules only**. NIC drivers live on the ISO. Fetching the ISO over HTTP therefore needs NICs **before** the ISO exists.

TempXE copies all `drivers/net/ethernet` + `drivers/net/usb` plus common NIC firmware (`rtl_nic`, Intel `ice`, Broadcom `bnx2`/`bnx2x`, Mellanox, Chelsio, …) from `pve-installer.squashfs`. That is **not** every chipset. Wireless is out of scope for PXE.

`discover-hosts.yml --tags check_host_details` compares each physical NIC’s PCI/USB ID against `roles/configure-common/files/http-iso-nic-support.json` and records `http_iso_nic_check` in `notes.json`. Unsupported chipsets will PXE-boot with `ip a` showing only `lo` (or no address) until you embed the ISO (`embed_iso_in_initrd: true`, needs plenty of RAM) or extend that catalog.

The installer also configures **one** network (the PXE NIC). Extra NICs (USB mgmt, etc.)
are left unconfigured. YAIDAP `prepare` on `os: proxmox-*` writes the rest of
`/etc/network/interfaces` (`vmbr1`, …) from `vm_network` uplinks. Extra disks
stay unused until a `storages[]` entry sets `type` (`lvmthin`, `lvm`, `dir`,
`zfspool`, or `extend_local_lvm`) with `disk:` pointing at that inventory disk.
Soak extra-disk / extra-NIC `prepare` on a nested PVE VM before the first live
node if the layout is new to you. Demo virt01 (PVE 9) and virt03 (Rocky 9)
already passed that path.

## Other

- **16 GiB hosts:** do not embed the ~1.7 GiB ISO in initrd (`ramdisk_size=16G` OOMs). Use HTTP ISO fetch.
- **`prepare` + firewalld** on the live SSH NIC can strand you — see [docs/prepare-safety.md](docs/prepare-safety.md).
- **OpenWrt LAN DHCP** must stay off while TempXE is the DHCP server on `lab_nw`.
- **OpenWrt ACME:** production Let's Encrypt HTTP-01 needs a public A record and WAN :80. The demo uses Pebble on the controller (`openwrt_lab_acme`) and overlays `ottholhu.ddns.net` / `*.homelab.otthol.hu` on that lab DNS. Wildcard certificates need DNS-01 (not in this role).
- **USB NIC names after Proxmox:** Rocky discovery often reports `enp0s20f0u1`; Debian/PVE uses `enx` + MAC. Inventory must key the NIC by `mac_address`. `prepare` resolves the live ifname; do not copy discovery `interface:` as if it were stable.
- **Laptop lid:** `prepare` (and kickstart/%post, PVE first-boot) set systemd-logind to ignore lid close, including Proxmox. The installer live environment can still suspend; WOL or a physical wake may be required until the OS is installed.
- **Rocky cloud GPU guests:** GenericCloud images often lack `kernel-modules` (only `kernel-modules-core`). Nouveau will not bind until you install that package and reboot. That is the GPU PT pass bar used in [docs/gpu-passthrough.md](docs/gpu-passthrough.md); `nvidia-smi` is optional.
- **Proxmox cloud-init SSH keys:** `create` writes `qm --sshkeys` from `ssh_pubkey` only. Extra keys in `ssh_pubkeys` are used for kickstart/%post and PVE `answer.toml`, not for PVE cloud-init guests. Add keys with `qm set --sshkeys` + `qm cloudinit update` (instance-id changes) or inject them another way.
- **One GPU guest:** VFIO bind is exclusive. Destroy the libvirt GPU VM before reinstalling the HV as Proxmox or creating a second `hostpci` guest.
